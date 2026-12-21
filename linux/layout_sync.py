"""Send a user-selected display layout to the paired Windows server."""
import json
import struct
import layout_config
from mouse_client import open_paired

REQUEST = b"ScreenWeave.LayoutPut.v1........"


def send_to_windows(pairing_path, displays):
    layout_config.validate(displays)
    payload = json.dumps({"version": 1, "displays": displays}, ensure_ascii=False,
                         separators=(",", ":")).encode("utf-8")
    if not 0 < len(payload) <= 65536:
        raise ValueError("Ekran düzeni çok büyük")
    with open_paired(pairing_path, REQUEST) as sock:
        sock.sendall(struct.pack(">I", len(payload)) + payload)
        if sock.recv(1) != b"\x05":
            raise ValueError("Windows düzeni reddetti; ekran listesini yenileyin")
