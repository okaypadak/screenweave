import json
import struct
import unittest
from unittest.mock import MagicMock, patch
import layout_sync


class LayoutSyncTests(unittest.TestCase):
    def test_framed_upload_and_rejection(self):
        layout = [{"device": "linux", "id": "panel", "x": 0, "y": 0, "width": 100, "height": 50, "native_x": 0, "native_y": 0},
                  {"device": "windows", "id": "win", "x": 100, "y": 0, "width": 100, "height": 50, "native_x": 0, "native_y": 0}]
        sock = MagicMock()
        sock.__enter__.return_value = sock
        sock.recv.return_value = b"\x05"
        with patch("layout_sync.open_paired", return_value=sock):
            layout_sync.send_to_windows("pair", layout)
            packet = sock.sendall.call_args.args[0]
            self.assertEqual(struct.unpack(">I", packet[:4])[0], len(packet) - 4)
            self.assertEqual(json.loads(packet[4:])["displays"], layout)
            sock.recv.return_value = b"\x00"
            with self.assertRaises(ValueError):
                layout_sync.send_to_windows("pair", layout)


if __name__ == "__main__":
    unittest.main()
