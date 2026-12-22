"""Explicitly started TLS mouse receiver for a Linux portal session."""
import hmac
import ipaddress
import json
import queue
import socket
import struct
import threading
from pathlib import Path
import mouse_protocol
import mouse_session
import layout_config
import clipboard_sync
from server_identity import ensure_identity, server_context

REQUEST = b"ScreenWeave.Mouse.v1............"
DISPLAYS_REQUEST = b"ScreenWeave.Displays.v1........."
LAYOUT_PUT = b"ScreenWeave.LayoutPut.v1........"
CAPTURE_REQUEST = b"ScreenWeave.Capture.v2.........."
CLIPBOARD_PUT = clipboard_sync.CLIPBOARD_PUT_REQUEST


def read_exact(stream, count):
    data = bytearray()
    while len(data) < count:
        part = stream.read(count - len(data))
        if not part:
            raise EOFError("Eşleştirme isteği eksik")
        data.extend(part)
    return bytes(data)


def _flush(stream):
    flush = getattr(stream, "flush", None)
    if callable(flush):
        flush()


def serve_peer(stream, secret, make_sink, get_displays=None, save_layout=None, capture_source=None, set_clipboard=None):
    """Authenticate and process one already TLS-wrapped stream."""
    supplied = read_exact(stream, 32)
    if not hmac.compare_digest(supplied, secret):
        return "invalid-token"
    request = read_exact(stream, 32)
    if request == CAPTURE_REQUEST:
        if capture_source is None:
            stream.write(b"\x00");_flush(stream)
            return "capture-disabled"
        size, = struct.unpack(">I", read_exact(stream, 4))
        if not 0 < size <= 65536:
            raise ValueError("Windows ekran listesi boyutu geçersiz")
        screens = json.loads(read_exact(stream, size))
        capture_source(stream, screens)
        return "capture-ended"
    if request == CLIPBOARD_PUT:
        try:
            size, = struct.unpack(">I", read_exact(stream, 4))
            if not 0 < size <= clipboard_sync.MAX_BYTES:
                raise ValueError("Pano metni boyutu geçersiz")
            text = clipboard_sync.decode_payload(read_exact(stream, size))
            clipboard_sync.SHARED_STATE.remember(text)
            if set_clipboard is not None:
                set_clipboard(text)
            else:
                clipboard_sync.set_local_clipboard(text)
        except (ValueError, OSError, EOFError):
            stream.write(b"\x00");_flush(stream)
            return "clipboard-rejected"
        stream.write(clipboard_sync.ACK_BYTE);_flush(stream)
        return "clipboard-received"
    if request == LAYOUT_PUT:
        try:
            if save_layout is None:
                raise ValueError("Düzen kaydı kullanılamıyor")
            size, = struct.unpack(">I", read_exact(stream, 4))
            if not 0 < size <= 65536:
                raise ValueError("Düzen boyutu geçersiz")
            document = json.loads(read_exact(stream, size))
            if not isinstance(document, dict) or type(document.get("version")) is not int or document["version"] != 1:
                raise ValueError("Düzen sürümü geçersiz")
            save_layout(layout_config.validate(document.get("displays")))
        except (ValueError, OSError, EOFError):
            stream.write(b"\x00");_flush(stream)
            return "layout-rejected"
        stream.write(b"\x05");_flush(stream)
        return "layout-saved"
    if request == DISPLAYS_REQUEST and get_displays is not None:
        data = json.dumps(get_displays(), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(data) > 65536:
            raise ValueError("Ekran listesi çok büyük")
        stream.write(b"\x03" + struct.pack(">I", len(data)) + data)
        _flush(stream)
        return "displays-sent"
    if request != REQUEST:
        return "invalid-request"
    sink = make_sink()
    try:
        stream.write(b"\x06" if getattr(sink, "absolute_supported", False) is True else b"\x02")
        _flush(stream)
    except Exception:
        sink.close()
        raise
    mouse_session.receive(stream, sink)
    return "ended"


class PortalQueue:
    """Move incoming events from the network worker onto the GLib thread."""
    def __init__(self, pointer, idle_add, on_error, absolute_supported=False):
        self.pointer, self.idle_add, self.on_error = pointer, idle_add, on_error
        self.items = queue.Queue(maxsize=512)
        self.lock = threading.Lock()
        self.scheduled = False
        self.ending = False
        self.finished = False
        self.drained = threading.Event()
        self.absolute_supported = absolute_supported

    def _schedule(self):
        with self.lock:
            if not self.scheduled:
                self.scheduled = True
                self.idle_add(self._drain)

    def apply(self, event):
        if event[0] == mouse_protocol.HEARTBEAT:
            return
        if event[0] == mouse_protocol.LOGICAL_ABSOLUTE and not self.absolute_supported:
            raise ValueError("Monitör konumu için portal izni yok")
        if event[0] not in (mouse_protocol.RELATIVE, mouse_protocol.BUTTON,
                            mouse_protocol.WHEEL, mouse_protocol.RELEASE_ALL,
                            mouse_protocol.LOGICAL_ABSOLUTE, mouse_protocol.KEY):
            raise ValueError("Linux portalı bu fare olayını desteklemiyor")
        try:
            self.items.put_nowait(event)
        except queue.Full:
            raise RuntimeError("Fare aktarım kuyruğu doldu")
        self._schedule()

    def close(self):
        with self.lock:
            self.ending = True
        self._schedule()

    def _drain(self):
        if self.finished:
            return False
        try:
            for _ in range(64):
                try:
                    event = self.items.get_nowait()
                except queue.Empty:
                    break
                self.pointer.apply(event)
        except Exception as error:
            self.finished = True
            try:
                self.pointer.release()
            finally:
                self.drained.set()
                self.on_error(str(error))
            return False
        with self.lock:
            self.scheduled = False
            done = self.ending and self.items.empty()
            again = not self.items.empty()
        if done:
            self.finished = True
            try:
                self.pointer.release()
            except Exception as error:
                self.on_error(str(error))
            finally:
                self.drained.set()
        elif again:
            self._schedule()
        return False


class MouseServer:
    def __init__(self, directory, address, peer, pointer, idle_add, status, port=47831, displays=None, capture_source=None):
        self.directory, self.pointer, self.idle_add, self.status = Path(directory), pointer, idle_add, status
        self.address, self.peer = ipaddress.ip_address(address), ipaddress.ip_address(peer)
        if (self.address.version != 4 or self.peer.version != 4 or
                self.address.is_unspecified or self.peer.is_unspecified or not 1 <= int(port) <= 65535):
            raise ValueError("Sunucu ve Windows IPv4 adreslerini kontrol edin")
        self.port = int(port)
        self.stop_event = threading.Event()
        self.lock = threading.Lock()
        self.listener = self.client = None
        self.worker = None
        self.capture_source = capture_source
        self.displays = []
        self.update_displays(displays or [])

    def update_displays(self, displays):
        snapshot = [dict(item) for item in displays]
        if len(snapshot) > 64:
            raise ValueError("Çok fazla ekran")
        with self.lock:
            self.displays = snapshot

    def get_displays(self):
        with self.lock:
            return [dict(item) for item in self.displays]

    def save_layout(self, entries):
        expected = sorted((item["id"], item["x"], item["y"], item["width"], item["height"]) for item in self.get_displays())
        supplied = sorted((item["id"], item["native_x"], item["native_y"], item["width"], item["height"])
                          for item in entries if item["device"] == "linux")
        if not expected or supplied != expected:
            raise ValueError("Linux ekranları değişti; düzeni yeniden hazırlayın")
        layout_config.save(self.directory.parent / "display-layout.json", entries)

    def start(self):
        if self.worker is not None:
            raise RuntimeError("Sunucu zaten kullanılıyor")
        context = server_context(self.directory)
        _, token_file = ensure_identity(self.directory)
        secret = token_file.read_bytes()
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind((str(self.address), self.port))
            listener.listen(2)
            listener.settimeout(1)
        except Exception:
            listener.close()
            raise
        self.listener = listener
        self.worker = threading.Thread(target=self._serve, args=(context, secret), daemon=True)
        self.worker.start()

    def _serve(self, context, secret):
        while not self.stop_event.is_set():
            try:
                client, address = self.listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            if address[0] != str(self.peer):
                client.close()
                continue
            with self.lock:
                self.client = client
            session = None
            try:
                client.settimeout(6)
                with context.wrap_socket(client, server_side=True) as tls:
                    with self.lock:
                        if self.stop_event.is_set():
                            break
                        self.client = tls
                    def make_sink():
                        nonlocal session
                        displays = self.get_displays()
                        streams = getattr(self.pointer, "streams", ())
                        selected = {(x, y, width, height) for _id, x, y, width, height in streams}
                        expected = {(item["x"], item["y"], item["width"], item["height"]) for item in displays}
                        absolute_supported = bool(expected) and expected.issubset(selected)
                        session = PortalQueue(self.pointer, self.idle_add, self._portal_error, absolute_supported)
                        return session
                    serve_peer(tls, secret, make_sink, self.get_displays, self.save_layout, self.capture_source)
            except Exception as error:
                if not self.stop_event.is_set():
                    self.idle_add(self.status, "Bağlantı sona erdi: " + str(error))
            finally:
                if session and not session.drained.wait(6):
                    self.stop_event.set()
                    self.idle_add(self.status, "Fare oturumu kapatılırken zaman aşımına uğradı.")
                with self.lock:
                    self.client = None
                client.close()

    def _portal_error(self, message):
        self.stop()
        self.status("Fare oturumu kapatıldı: " + message)

    def stop(self):
        self.stop_event.set()
        with self.lock:
            for item in (self.client, self.listener):
                if item:
                    try:
                        item.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                    item.close()
