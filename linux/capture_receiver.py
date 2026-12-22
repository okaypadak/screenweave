"""Receive a Windows pointer stream into an authorized portal session."""
import queue
import json
import socket
import struct
import threading
import mouse_protocol
import clipboard_sync
from mouse_client import open_paired, send_log

REQUEST = b"ScreenWeave.Capture.v1.........."
LAYOUT_REQUEST = b"ScreenWeave.Capture.v2.........."


class CaptureReceiver:
    """All pointer operations and finish callbacks run on the GLib thread."""
    def __init__(self, path, pointer, idle_add, finished, layout=None,
                 on_status=None, auto_reconnect=False, retry_delay=2.0):
        self.path, self.pointer, self.idle_add, self.finished = path, pointer, idle_add, finished
        self.on_status = on_status
        self.auto_reconnect = auto_reconnect
        self.retry_delay = retry_delay
        self.events = queue.Queue(maxsize=512)
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.scheduled = False
        self.sock = None
        self.worker = None
        self.closed = False
        self.layout = layout
        self.applied_count = 0
        self.first_motion_logged = False

    def start(self):
        self.worker = threading.Thread(target=self._receive, daemon=True)
        self.worker.start()
        self.clip_worker = threading.Thread(target=self._watch_clipboard, daemon=True)
        self.clip_worker.start()

    def _watch_clipboard(self):
        # Seed current clipboard hash so we don't push stale content on connect.
        try:
            initial = clipboard_sync.get_local_clipboard()
            if initial:
                clipboard_sync.SHARED_STATE.remember(initial)
        except Exception:
            return
        while not self.stop.wait(1.0):
            try:
                text = clipboard_sync.get_local_clipboard()
                if text and clipboard_sync.SHARED_STATE.remember_if_new(text):
                    clipboard_sync.send_clipboard(self.path, text)
            except Exception:
                pass

    def _schedule(self):
        with self.lock:
            if not self.scheduled:
                self.scheduled = True
                self.idle_add(self._drain)

    def _report(self, message):
        if self.on_status is not None and not self.stop.is_set():
            self.idle_add(self._deliver_status, message)

    def _deliver_status(self, message):
        if not self.closed and self.on_status is not None:
            self.on_status(message)
        return False

    def _configure_socket(self, sock):
        if hasattr(sock, "settimeout"):
            sock.settimeout(None)
        if hasattr(sock, "setsockopt"):
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                for name, value in (("TCP_KEEPIDLE", 30), ("TCP_KEEPINTVL", 10), ("TCP_KEEPCNT", 3)):
                    option = getattr(socket, name, None)
                    if option is not None:
                        sock.setsockopt(socket.IPPROTO_TCP, option, value)
            except OSError:
                pass

    def _release_on_drop(self):
        try:
            self.events.put_nowait((mouse_protocol.RELEASE_ALL, 0, 0, 0))
            self._schedule()
        except queue.Full:
            pass

    def _receive_once(self):
        sock = open_paired(self.path, LAYOUT_REQUEST if self.layout is not None else REQUEST)
        self._configure_socket(sock)
        with self.lock:
            if self.stop.is_set():
                sock.close()
                return
            self.sock = sock
        try:
            if self.layout is not None:
                data = json.dumps({"version": 1, "displays": self.layout}, ensure_ascii=False,
                                  separators=(",", ":")).encode("utf-8")
                if not 0 < len(data) <= 65536:
                    raise ValueError("Ekran düzeni boyutu geçersiz")
                sock.sendall(struct.pack(">I", len(data)) + data)
            if sock.recv(1) != b"\x04":
                send_log(self.path, "capture-rejected-by-windows")
                raise ConnectionError("Windows fare gönderimini kabul etmedi")
            send_log(self.path, "capture-ack-received layout=" + ("on" if self.layout is not None else "off") +
                     " streams=" + str(getattr(self.pointer, "streams", [])))
            self._report("Karşı fareye bağlı; geçiş bekleniyor.")
            while not self.stop.is_set():
                data = bytearray()
                while len(data) < mouse_protocol.PACKET.size:
                    part = sock.recv(mouse_protocol.PACKET.size - len(data))
                    if not part:
                        raise EOFError("Windows fare oturumu sona erdi")
                    data.extend(part)
                event = mouse_protocol.decode(data)
                if event[0] == mouse_protocol.HEARTBEAT:
                    continue
                try:
                    self.events.put_nowait(event)
                except queue.Full:
                    raise RuntimeError("Fare aktarım kuyruğu doldu")
                self._schedule()
        except Exception as exc:
            if not self.stop.is_set():
                send_log(self.path, "capture-recv-error " + type(exc).__name__ + ": " + str(exc))
            raise
        finally:
            with self.lock:
                if self.sock is sock:
                    self.sock = None
            sock.close()

    def _receive(self):
        error = None
        while not self.stop.is_set():
            try:
                self._receive_once()
            except (EOFError, ConnectionError, OSError, TimeoutError) as exc:
                if self.stop.is_set():
                    break
                reason = str(exc) or exc.__class__.__name__
                if not self.auto_reconnect:
                    error = reason
                    break
                self._release_on_drop()
                self._report(f"Bağlantı koptu ({reason}); yeniden bağlanılıyor…")
                self.stop.wait(self.retry_delay)
                continue
            except Exception as exc:
                if not self.stop.is_set():
                    error = str(exc) or exc.__class__.__name__
                break
            else:
                if not self.auto_reconnect:
                    break
        if not self.stop.is_set():
            self.idle_add(self._finish, error)

    def _drain(self):
        if self.closed:
            return False
        try:
            for _ in range(64):
                try:
                    event = self.events.get_nowait()
                except queue.Empty:
                    break
                self.pointer.apply(event)
                self.applied_count += 1
                if not self.first_motion_logged and event[0] in (mouse_protocol.RELATIVE, mouse_protocol.LOGICAL_ABSOLUTE):
                    self.first_motion_logged = True
                    send_log(self.path, "first-event kind={} x={} y={}".format(event[0], event[1], event[2]))
                elif self.applied_count % 200 == 0:
                    send_log(self.path, "events-applied=" + str(self.applied_count))
        except Exception as exc:
            send_log(self.path, "pointer-apply-error " + type(exc).__name__ + ": " + str(exc))
            self._finish(str(exc))
            return False
        with self.lock:
            self.scheduled = False
            again = not self.events.empty()
        if again:
            self._schedule()
        return False

    def _finish(self, error):
        if not self.closed:
            self.close()
            self.finished(error)
        return False

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.stop.set()
        with self.lock:
            sock = self.sock
        if sock:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            sock.close()
        self.pointer.close()
