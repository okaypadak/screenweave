"""Receive a Windows pointer stream into an authorized portal session."""
import queue
import json
import socket
import struct
import threading
import mouse_protocol
from mouse_client import open_paired

REQUEST = b"ScreenWeave.Capture.v1.........."
LAYOUT_REQUEST = b"ScreenWeave.Capture.v2.........."


class CaptureReceiver:
    """All pointer operations and finish callbacks run on the GLib thread."""
    def __init__(self, path, pointer, idle_add, finished, layout=None):
        self.path, self.pointer, self.idle_add, self.finished = path, pointer, idle_add, finished
        self.events = queue.Queue(maxsize=512)
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.scheduled = False
        self.sock = None
        self.worker = None
        self.closed = False
        self.layout = layout

    def start(self):
        self.worker = threading.Thread(target=self._receive, daemon=True)
        self.worker.start()

    def _schedule(self):
        with self.lock:
            if not self.scheduled:
                self.scheduled = True
                self.idle_add(self._drain)

    def _receive(self):
        error = None
        try:
            sock = open_paired(self.path, LAYOUT_REQUEST if self.layout is not None else REQUEST)
            if hasattr(sock, "settimeout"):
                sock.settimeout(300)
            with self.lock:
                if self.stop.is_set():
                    sock.close()
                    return
                self.sock = sock
            if self.layout is not None:
                data = json.dumps({"version": 1, "displays": self.layout}, ensure_ascii=False,
                                  separators=(",", ":")).encode("utf-8")
                if not 0 < len(data) <= 65536:
                    raise ValueError("Ekran düzeni boyutu geçersiz")
                sock.sendall(struct.pack(">I", len(data)) + data)
            if sock.recv(1) != b"\x04":
                raise ConnectionError("Windows fare gönderimini kabul etmedi")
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
                error = str(exc)
        finally:
            with self.lock:
                sock = self.sock
                self.sock = None
            if sock:
                sock.close()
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
        except Exception as exc:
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
