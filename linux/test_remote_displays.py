import base64
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import unittest
from unittest.mock import patch
import remote_displays


class Socket(io.BytesIO):
    def recv(self, n):
        return self.read(min(n, 7))


def packet(displays):
    data = json.dumps(displays).encode()
    return b"\x03" + struct.pack(">I", len(data)) + data


class RemoteDisplaysTests(unittest.TestCase):
    def read(self, data):
        with patch.object(remote_displays, "open_paired", return_value=Socket(data)):
            return remote_displays.read_displays(Path("unused"))

    def test_valid_fragmented_packet(self):
        displays = [{"id": "screen", "x": -100, "y": 0, "width": 100, "height": 90, "primary": True}]
        self.assertEqual(self.read(packet(displays)), displays)

    def test_rejects_malformed_packets(self):
        for data in (b"", b"\x00", b"\x03\0\0\0\0", b"\x03\0\x01\x00\x01", packet([{"id": ""}])):
            with self.assertRaises((EOFError, ValueError)):
                self.read(data)

    @unittest.skipUnless(os.name == "nt" and (Path(__file__).resolve().parents[1] / "windows/bin/Tests.exe").exists(), "Build on Windows first")
    def test_windows_packet_is_decoded_by_linux(self):
        exe = Path(__file__).resolve().parents[1] / "windows/bin/Tests.exe"
        data = base64.b64decode(subprocess.check_output([str(exe), "--display-packet"]).strip())
        displays = self.read(data)
        self.assertGreaterEqual(len(displays), 1)
        self.assertEqual(sum(screen["primary"] for screen in displays), 1)


if __name__ == "__main__":
    unittest.main()
