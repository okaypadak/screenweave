import unittest
import sys
import threading
from types import ModuleType, SimpleNamespace as Obj
from unittest.mock import MagicMock, patch
from capture_runtime import barriers_for_edge, CaptureRuntime
from layout_config import default_layout
from capture_runtime import layout_transitions
import mouse_protocol as protocol


class BarrierTests(unittest.TestCase):
    def test_excludes_edges_between_local_monitors(self):
        zones = [(100, 100, 0, 0), (50, 50, 100, 20)]
        self.assertEqual(barriers_for_edge(zones, "right"), [
            (1, 100, 0, 100, 19), (2, 100, 70, 100, 99),
            (3, 150, 20, 150, 69)])
        self.assertEqual(barriers_for_edge(zones, "left"), [(1, 0, 0, 0, 99)])

    def test_horizontal_edges_and_negative_coordinates(self):
        self.assertEqual(barriers_for_edge([(20, 10, -20, -10)], "bottom"),
                         [(1, -20, 0, -1, 0)])
        with self.assertRaises(ValueError):
            barriers_for_edge([(0, 10, 0, 0)], "left")
        with self.assertRaises(ValueError):
            barriers_for_edge([], "diagonal")


class Types:
    SEAT_ADDED, DEVICE_START_EMULATING, DEVICE_STOP_EMULATING = 1, 2, 3
    DEVICE_REMOVED, DEVICE_PAUSED, DISCONNECT = 4, 5, 6
    POINTER_MOTION, BUTTON_BUTTON, SCROLL_DISCRETE = 7, 8, 9


class RuntimeTests(unittest.TestCase):
    def test_portal_to_network_and_shutdown(self):
        connection, session, receiver = MagicMock(), MagicMock(), MagicMock()
        session.capabilities, session.eis_fd = 2, 42
        session.session_handle = "/session/test"
        session.zones.return_value = (7, [(100, 100, 0, 0)])
        session.set_pointer_barriers.return_value = []
        receiver.fd, receiver.events = 5, []
        client = MagicMock()
        client.stop = threading.Event()
        glib = Obj(IO_IN=1, IO_HUP=2, IO_ERR=4,
                   io_add_watch=MagicMock(return_value=100),
                   timeout_add=MagicMock(return_value=101),
                   timeout_add_seconds=MagicMock(return_value=102),
                   source_remove=MagicMock())
        gio = Obj(BusType=Obj(SESSION=1), DBusSignalFlags=Obj(NONE=0),
                  bus_get_sync=MagicMock(return_value=connection))
        ei = Obj(Receiver=Obj(create_for_fd=MagicMock(return_value=receiver)),
                 EventType=Types, DeviceCapability=Obj(POINTER=1, BUTTON=2, SCROLL=3))
        portal = Obj(DeviceType=Obj(POINTER=2),
                     InputCaptureSession=Obj(negotiate=MagicMock(return_value=session)))
        gi = ModuleType("gi")
        repository = ModuleType("gi.repository")
        repository.Gio, repository.GLib = gio, glib
        gi.repository = repository
        libei = ModuleType("libei")
        libei.ei, libei.portal = ei, portal
        messages = []
        with patch.dict(sys.modules, {"gi": gi, "gi.repository": repository, "libei": libei}), \
             patch("capture_runtime.MouseClient.connect", return_value=client):
            runtime = CaptureRuntime("pair.txt", "right", messages.append)
            runtime.start()
            session.set_pointer_barriers.assert_called_once_with([(1, 100, 0, 100, 99)], 7)
            session.enable.assert_called_once()
            params = Obj(unpack=lambda: ("/session/test", {"activation_id": 3}))
            runtime._signal(None, None, None, None, "Activated", params)
            device = object()
            receiver.events = [Obj(event_type=Types.DEVICE_START_EMULATING, device=device, emulating_sequence=3),
                               Obj(event_type=Types.POINTER_MOTION, device=device, pointer_event=Obj(dx=4, dy=-2))]
            self.assertTrue(runtime._dispatch(5, glib.IO_IN))
            client.send.assert_called_with((protocol.RELATIVE, 4, -2, 0))
            client.stop.set()
            self.assertFalse(runtime._health_check())
            session.release.assert_called_once_with(3)
            session.close.assert_called_once()
            client.close.assert_called_once()
            self.assertTrue(runtime.closed)

    def test_stale_portal_activation_does_not_cancel_current_timeout(self):
        runtime = CaptureRuntime("pair.txt", "left", lambda _message: None)
        runtime.session = Obj(session_handle="/session/test")
        runtime.coordinator = Obj(activation_id=10, deactivated=MagicMock())
        runtime.GLib = Obj(source_remove=MagicMock())
        runtime.deadline = 123
        params = Obj(unpack=lambda: ("/session/test", {"activation_id": 9}))
        runtime._signal(None, None, None, None, "Deactivated", params)
        self.assertEqual(runtime.deadline, 123)

    def test_return_notice_releases_capture_at_matching_local_point(self):
        runtime = CaptureRuntime("pair.txt", "right", lambda _message: None)
        layout = default_layout([{"id": "l", "x": 0, "y": 0, "width": 100, "height": 100}],
                                [{"id": "w", "x": -100, "y": 10, "width": 100, "height": 50}])
        layout[1]["y"] = 30
        runtime.active_transition = layout_transitions([(100, 100, 0, 0)], layout, "right")[0]
        runtime.coordinator = MagicMock()
        runtime.coordinator.activation_id = 3
        runtime.client = MagicMock()
        runtime.client.stop.is_set.return_value = False
        runtime.client.poll_return.return_value = (-100, 35)
        self.assertTrue(runtime._health_check())
        runtime.coordinator.release.assert_called_once_with(cursor_position=(98.0, 55.0))
        self.assertIsNone(runtime.active_transition)


if __name__ == "__main__":
    unittest.main()
