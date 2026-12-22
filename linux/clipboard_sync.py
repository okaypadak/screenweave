"""Bidirectional plain-text clipboard sync over the paired TLS endpoint.

Echo loops are avoided by tracking the SHA-256 hash of the last synced text.
"""
import hashlib
import shutil
import struct
import subprocess
import threading

CLIPBOARD_PUT_REQUEST = b"ScreenWeave.ClipboardPut.v1....."
MAX_BYTES = 1048576
ACK_BYTE = b"\x08"


def hash_text(text):
    return hashlib.sha256((text or "").encode("utf-8")).digest()


def encode_payload(text):
    if not isinstance(text, str):
        raise ValueError("Pano içeriği metin olmalıdır")
    data = text.encode("utf-8")
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("Pano metni boyutu geçersiz")
    return data


def decode_payload(data):
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Pano metni boyutu geçersiz")
    return data.decode("utf-8")


class ClipboardState:
    def __init__(self):
        self._lock = threading.Lock()
        self._last_hash = None

    def remember(self, text):
        digest = hash_text(text)
        with self._lock:
            self._last_hash = digest

    def remember_if_new(self, text):
        digest = hash_text(text)
        with self._lock:
            if self._last_hash == digest:
                return False
            self._last_hash = digest
            return True


SHARED_STATE = ClipboardState()


def set_local_clipboard(text):
    """Best-effort write of plain UTF-8 text to the Linux clipboard."""
    if not text:
        return False
    SHARED_STATE.remember(text)
    encoded = text.encode("utf-8")
    if shutil.which("wl-copy"):
        subprocess.run(["wl-copy"], input=encoded, check=True, timeout=3)
        return True
    if shutil.which("xclip"):
        subprocess.run(["xclip", "-selection", "clipboard"], input=encoded, check=True, timeout=3)
        return True
    if shutil.which("xsel"):
        subprocess.run(["xsel", "--clipboard", "--input"], input=encoded, check=True, timeout=3)
        return True
    return False


def get_local_clipboard():
    """Best-effort read of plain UTF-8 text from the Linux clipboard."""
    cmd = None
    if shutil.which("wl-paste"):
        cmd = ["wl-paste", "--no-newline"]
    elif shutil.which("xclip"):
        cmd = ["xclip", "-o", "-selection", "clipboard"]
    elif shutil.which("xsel"):
        cmd = ["xsel", "--clipboard", "--output"]
    if cmd is None:
        return None
    result = subprocess.run(cmd, capture_output=True, timeout=3)
    if result.returncode != 0 or not result.stdout:
        return None
    try:
        return result.stdout.decode("utf-8")
    except UnicodeDecodeError:
        return None


def send_clipboard(pairing_path, text, open_paired_fn=None):
    """Best-effort async push of UTF-8 clipboard text to the paired peer."""
    if not pairing_path or not text:
        return
    try:
        payload = encode_payload(text)
    except ValueError:
        return
    if open_paired_fn is None:
        from mouse_client import open_paired
        open_paired_fn = open_paired

    def worker():
        try:
            sock = open_paired_fn(pairing_path, CLIPBOARD_PUT_REQUEST)
            try:
                sock.sendall(struct.pack(">I", len(payload)) + payload)
                sock.recv(1)
            finally:
                sock.close()
        except Exception:
            pass

    threading.Thread(target=worker, daemon=True).start()
