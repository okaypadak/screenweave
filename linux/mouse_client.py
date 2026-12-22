"""Mouse sender using the existing pinned ScreenWeave wallpaper pairing."""
import base64
import hashlib
import hmac
import socket
import select
import ssl
import struct
import threading
import mouse_protocol

REQUEST = b"ScreenWeave.Mouse.v1............"
LOG_PUSH_REQUEST = b"ScreenWeave.LogPush.v1.........."


def send_log(pairing_path, message):
    """Best-effort async log push to the paired Windows server."""
    if not pairing_path or not message:
        return
    payload = str(message).encode("utf-8", errors="replace")[:65536]
    if not payload:
        return

    def worker():
        try:
            sock = open_paired(pairing_path, LOG_PUSH_REQUEST)
            try:
                sock.sendall(struct.pack(">I", len(payload)) + payload)
                sock.recv(1)
            finally:
                sock.close()
        except Exception:
            pass

    threading.Thread(target=worker, daemon=True).start()


def open_paired(pairing_path, request):
    if len(request) != 32:
        raise ValueError("Geçersiz istek")
    host, port, pin, secret = pairing_path.read_text().splitlines()
    expected = base64.b64decode(pin, validate=True)
    token = base64.b64decode(secret, validate=True)
    if len(expected) != 32 or len(token) != 32:
        raise ValueError("Geçersiz eşleştirme bilgisi")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    raw = socket.create_connection((host, int(port)), timeout=6)
    try:
        sock = context.wrap_socket(raw, server_hostname=host)
    except BaseException:
        raw.close()
        raise
    try:
        digest = hashlib.sha256(sock.getpeercert(True)).digest()
        if not hmac.compare_digest(digest, expected):
            raise ValueError("Sunucu sertifikası eşleşmiyor")
        sock.sendall(token + request)
        return sock
    except BaseException:
        sock.close()
        raise


class MouseClient:
    def __init__(self, sock):
        self.sock = sock
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.error = None
        self.incoming = bytearray()
        self.worker = threading.Thread(target=self._heartbeat, daemon=True)
        self.worker.start()

    @classmethod
    def connect(cls, pairing_path):
        sock = open_paired(pairing_path, REQUEST)
        try:
            if sock.recv(1) not in (b"\x02", b"\x06"):
                raise ConnectionError("Sunucuda fare kontrolü kapalı veya desteklenmiyor")
            return cls(sock)
        except BaseException:
            sock.close()
            raise

    def send(self, event):
        data = mouse_protocol.encode(*event)
        with self.lock:
            if self.stop.is_set():
                raise ConnectionError("Fare bağlantısı kapalı") from self.error
            self.sock.sendall(data)

    def poll_return(self):
        """Read a return notice without waiting for the next pointer event."""
        with self.lock:
            if self.stop.is_set():
                raise ConnectionError("Fare bağlantısı kapalı") from self.error
            if self.sock.pending() or select.select([self.sock], [], [], 0)[0]:
                chunk = self.sock.recv(9 - len(self.incoming))
                if not chunk:
                    raise ConnectionError("Fare bağlantısı kapandı")
                self.incoming.extend(chunk)
            if len(self.incoming) < 9:
                return None
            frame = bytes(self.incoming)
            self.incoming.clear()
            if frame[0:1] != b"R":
                raise ValueError("Bilinmeyen fare yanıtı")
            return struct.unpack(">ii", frame[1:])

    def _heartbeat(self):
        while not self.stop.wait(1):
            try:
                self.send((mouse_protocol.HEARTBEAT, 0, 0, 0))
            except (OSError, ConnectionError) as error:
                self.error = error
                self.stop.set()
                try:
                    self.sock.close()
                except OSError:
                    pass
                return

    def close(self):
        self.stop.set()
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()
        if threading.current_thread() is not self.worker:
            self.worker.join(timeout=2)
