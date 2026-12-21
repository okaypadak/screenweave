import base64
import os
from pathlib import Path
import subprocess
import unittest
import mouse_protocol as protocol


class MouseProtocolTests(unittest.TestCase):
    def test_valid_events_round_trip(self):
        for event in [(protocol.RELATIVE, -32767, 1234, 0),
                      (protocol.ABSOLUTE, 65535, 0, 0),
                      (protocol.BUTTON, 5, 1, 0),
                      (protocol.WHEEL, -120, 120, 0),
                      (protocol.RELEASE_ALL, 0, 0, 0)]:
            self.assertEqual(protocol.decode(protocol.encode(*event)), event)

    def test_invalid_events_and_lengths_rejected(self):
        for event in [(0, 0, 0, 0), (protocol.BUTTON, 6, 1, 0),
                      (protocol.BUTTON, 1, 2, 0), (protocol.RELATIVE, 32768, 0, 0),
                      (protocol.WHEEL, 0, 0, 1)]:
            with self.assertRaises(ValueError):
                protocol.encode(*event)
        for data in (b"", bytes(12), bytes(14), bytes(13)):
            with self.assertRaises(ValueError):
                protocol.decode(data)

    @unittest.skipUnless(os.name == "nt" and (Path(__file__).resolve().parents[1] / "windows/bin/Tests.exe").exists(), "Build on Windows first")
    def test_windows_wire_compatibility(self):
        exe = Path(__file__).resolve().parents[1] / "windows/bin/Tests.exe"
        wire = base64.b64decode(subprocess.check_output([str(exe), "--mouse-protocol"]).strip())
        self.assertEqual(wire, protocol.encode(protocol.RELATIVE, -32767, 1234, 0))
        self.assertEqual(protocol.decode(wire), (protocol.RELATIVE, -32767, 1234, 0))


if __name__ == "__main__":
    unittest.main()
