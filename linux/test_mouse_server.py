import io
import base64
import os
from pathlib import Path
import subprocess
import json
import struct
import tempfile
import unittest
from unittest.mock import MagicMock, call
import mouse_protocol as p
import mouse_server


class Duplex:
    def __init__(self, data):
        self.source = io.BytesIO(data)
        self.output = io.BytesIO()

    def read(self, count):
        return self.source.read(min(count, 5))

    def write(self, data):
        self.output.write(data)

    def flush(self):
        pass


class ServerTests(unittest.TestCase):
    def test_authenticates_before_creating_pointer_sink(self):
        token = bytes(range(32))
        sink = MagicMock()
        factory = MagicMock(return_value=sink)
        wire = p.encode(p.RELATIVE, 4, -2)
        stream = Duplex(token + mouse_server.REQUEST + wire)
        self.assertEqual(mouse_server.serve_peer(stream, token, factory), "ended")
        self.assertEqual(stream.output.getvalue(), b"\x02")
        sink.apply.assert_called_once_with((p.RELATIVE, 4, -2, 0))
        sink.close.assert_called_once()
        factory.reset_mock()
        self.assertEqual(mouse_server.serve_peer(Duplex(bytes(32)), token, factory), "invalid-token")
        factory.assert_not_called()

    def test_events_and_release_are_applied_on_idle(self):
        callbacks = []
        pointer = MagicMock()
        sink = mouse_server.PortalQueue(pointer, lambda callback: callbacks.append(callback), self.fail)
        sink.apply((p.BUTTON, 1, 1, 0))
        sink.apply((p.RELATIVE, 2, 3, 0))
        sink.close()
        self.assertFalse(pointer.apply.called)
        callbacks.pop()()
        self.assertEqual(pointer.apply.call_args_list, [call((p.BUTTON, 1, 1, 0)), call((p.RELATIVE, 2, 3, 0))])
        pointer.release.assert_called_once()
        self.assertTrue(sink.drained.is_set())

    def test_unsupported_absolute_event_is_rejected(self):
        sink = mouse_server.PortalQueue(MagicMock(), lambda _callback: None, self.fail)
        with self.assertRaises(ValueError):
            sink.apply((p.ABSOLUTE, 10, 10, 0))

    def test_display_request_is_authenticated_and_does_not_start_input(self):
        token = bytes(range(32))
        screen = {"id": "Ekran", "x": -20, "y": 0, "width": 1920, "height": 1080, "primary": False}
        stream = Duplex(token + mouse_server.DISPLAYS_REQUEST)
        factory = MagicMock()
        self.assertEqual(mouse_server.serve_peer(stream, token, factory, lambda: [screen]), "displays-sent")
        factory.assert_not_called()
        data = stream.output.getvalue()
        self.assertEqual(data[0], 3)
        if os.name == "nt":
            exe = Path(__file__).resolve().parents[1] / "windows/bin/Tests.exe"
            if exe.exists():
                subprocess.run([str(exe), "--linux-displays-stdin"], input=base64.b64encode(data), check=True)

    def test_layout_upload_requires_matching_linux_displays(self):
        token = bytes(range(32))
        display = {"id": "panel", "x": 0, "y": 0, "width": 100, "height": 50, "primary": False}
        layout = [{"device": "linux", "id": "panel", "x": 0, "y": 0, "width": 100, "height": 50, "native_x": 0, "native_y": 0},
                  {"device": "windows", "id": "win", "x": 100, "y": 0, "width": 100, "height": 50, "native_x": 0, "native_y": 0}]
        with tempfile.TemporaryDirectory() as folder:
            server = mouse_server.MouseServer(Path(folder) / "identity", "127.0.0.1", "127.0.0.1",
                                               MagicMock(), lambda _callback: None, lambda _message: None,
                                               displays=[display])
            def request(items, key=token):
                data = json.dumps({"version": 1, "displays": items}).encode()
                return Duplex(key + mouse_server.LAYOUT_PUT + struct.pack(">I", len(data)) + data)
            accepted = request(layout)
            self.assertEqual(mouse_server.serve_peer(accepted, token, MagicMock(), save_layout=server.save_layout), "layout-saved")
            self.assertEqual(accepted.output.getvalue(), b"\x05")
            saved = (Path(folder) / "display-layout.json").read_bytes()
            layout[0]["width"] = 101
            rejected = request(layout)
            self.assertEqual(mouse_server.serve_peer(rejected, token, MagicMock(), save_layout=server.save_layout), "layout-rejected")
            self.assertEqual(rejected.output.getvalue(), b"\x00")
            self.assertEqual((Path(folder) / "display-layout.json").read_bytes(), saved)
            rejected = request(layout, key=bytes(32))
            self.assertEqual(mouse_server.serve_peer(rejected, token, MagicMock(), save_layout=server.save_layout), "invalid-token")

    def test_serve_peer_works_without_flush_method(self):
        class NoFlushStream:
            def __init__(self, data):
                self.source = io.BytesIO(data)
                self.output = io.BytesIO()

            def read(self, count):
                return self.source.read(count)

            def write(self, data):
                self.output.write(data)

        token = bytes(range(32))
        sink = MagicMock()
        stream = NoFlushStream(token + mouse_server.REQUEST + p.encode(p.RELATIVE, 7, -3))
        self.assertEqual(mouse_server.serve_peer(stream, token, lambda: sink), "ended")
        self.assertEqual(stream.output.getvalue(), b"\x02")
        sink.apply.assert_called_once_with((p.RELATIVE, 7, -3, 0))
        sink.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
