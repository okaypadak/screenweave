"""Read paired Windows displays without opening an input-control session."""
import json
import struct
from mouse_client import open_paired

REQUEST = b"ScreenWeave.Displays.v1........."
MAX_BYTES = 65536


def _read_exact(sock, count):
    result = bytearray()
    while len(result) < count:
        chunk = sock.recv(count - len(result))
        if not chunk:
            raise EOFError("Ekran listesi eksik geldi")
        result.extend(chunk)
    return bytes(result)


def read_displays(pairing_path):
    with open_paired(pairing_path, REQUEST) as sock:
        if _read_exact(sock, 1) != b"\x03":
            raise ValueError("Windows sürümü ekran listesini desteklemiyor")
        size, = struct.unpack(">I", _read_exact(sock, 4))
        if not 0 < size <= MAX_BYTES:
            raise ValueError("Ekran listesi boyutu geçersiz")
        displays = json.loads(_read_exact(sock, size))
    if not isinstance(displays, list) or len(displays) > 64:
        raise ValueError("Ekran listesi geçersiz")
    seen = set()
    for item in displays:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not 0 < len(item["id"]) <= 128:
            raise ValueError("Ekran kimliği geçersiz")
        if item["id"] in seen or type(item.get("primary")) is not bool:
            raise ValueError("Ekran bilgisi geçersiz")
        seen.add(item["id"])
        for key in ("x", "y", "width", "height"):
            if type(item.get(key)) is not int or not -100000 <= item[key] <= 100000:
                raise ValueError("Ekran koordinatları geçersiz")
        if item["width"] <= 0 or item["height"] <= 0:
            raise ValueError("Ekran boyutları geçersiz")
    return displays
