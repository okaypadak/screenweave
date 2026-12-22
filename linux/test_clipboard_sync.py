import io
import struct
import unittest
import clipboard_sync
import mouse_protocol
import mouse_server


class Duplex(io.BytesIO):
    def __init__(self, data):
        super().__init__(data)
        self.output = bytearray()

    def write(self, data):
        self.output.extend(data)
        return len(data)


class ClipboardSyncTests(unittest.TestCase):
    def test_encode_decode_turkish_text(self):
        sample = "Merhaba dünya çğıöşü"
        raw = clipboard_sync.encode_payload(sample)
        self.assertEqual(clipboard_sync.decode_payload(raw), sample)
        with self.assertRaises(ValueError):
            clipboard_sync.encode_payload("")
        with self.assertRaises(ValueError):
            clipboard_sync.decode_payload(b"")

    def test_echo_suppression(self):
        state = clipboard_sync.ClipboardState()
        state.remember("alpha")
        self.assertFalse(state.remember_if_new("alpha"))
        self.assertTrue(state.remember_if_new("beta"))
        self.assertFalse(state.remember_if_new("beta"))

    def test_server_clipboard_put(self):
        secret = bytes([7]) * 32
        payload = clipboard_sync.encode_payload("Test pano metni")
        packet = secret + mouse_server.CLIPBOARD_PUT + struct.pack(">I", len(payload)) + payload
        received = []
        stream = Duplex(packet)
        status = mouse_server.serve_peer(stream, secret, lambda: None, set_clipboard=received.append)
        self.assertEqual(status, "clipboard-received")
        self.assertEqual(received, ["Test pano metni"])
        self.assertEqual(bytes(stream.output), clipboard_sync.ACK_BYTE)

    def test_server_rejects_empty_clipboard(self):
        secret = bytes([7]) * 32
        packet = secret + mouse_server.CLIPBOARD_PUT + struct.pack(">I", 0)
        stream = Duplex(packet)
        status = mouse_server.serve_peer(stream, secret, lambda: None, set_clipboard=lambda _t: None)
        self.assertEqual(status, "clipboard-rejected")
        self.assertEqual(bytes(stream.output), b"\x00")

    def test_portal_queue_accepts_key_events(self):
        applied = []
        scheduled = []
        class FakePointer:
            def apply(self, event):
                applied.append(event)
            def close(self):
                pass
        q = mouse_server.PortalQueue(FakePointer(), lambda fn: scheduled.append(fn), lambda _e: None)
        q.apply((mouse_protocol.KEY, 30, 1, 0))
        q.apply((mouse_protocol.KEY, 30, 0, 0))
        self.assertEqual(len(scheduled), 1)
        scheduled[0]()
        self.assertEqual(applied, [(mouse_protocol.KEY, 30, 1, 0), (mouse_protocol.KEY, 30, 0, 0)])


if __name__ == "__main__":
    unittest.main()
