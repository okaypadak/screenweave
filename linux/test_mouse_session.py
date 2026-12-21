import io
import unittest
from unittest.mock import MagicMock, call
import mouse_protocol as p
import mouse_session
from portal_pointer import PortalPointer


class Fragmented(io.BytesIO):
    def read(self, n=-1):
        return super().read(min(n, 3))


class SessionTests(unittest.TestCase):
    def test_fragmented_stream_and_close(self):
        events = [(p.BUTTON, 1, 1, 0), (p.RELATIVE, 10, -4, 0)]
        stream = Fragmented(b"".join(p.encode(*event) for event in events))
        sink = MagicMock()
        mouse_session.receive(stream, sink)
        self.assertEqual(sink.apply.call_args_list, [call(event) for event in events])
        sink.close.assert_called_once()

    def test_invalid_or_truncated_stream_closes_sink(self):
        for data, error in ((b"bad", EOFError), (bytes(13), ValueError)):
            sink = MagicMock()
            with self.assertRaises(error):
                mouse_session.receive(Fragmented(data), sink)
            sink.close.assert_called_once()

    def test_portal_button_release_on_disconnect(self):
        proxy = MagicMock()
        pointer = PortalPointer(proxy, "/session/1")
        wire = p.encode(p.BUTTON, 1, 1)
        mouse_session.receive(Fragmented(wire), pointer)
        button = proxy.get_dbus_method.return_value
        self.assertEqual(button.call_args_list, [
            call("/session/1", {}, 0x110, 1, signature="oa{sv}iu"),
            call("/session/1", {}, 0x110, 0, signature="oa{sv}iu"),
        ])

    def test_wheel_accumulates_partial_steps(self):
        proxy = MagicMock()
        pointer = PortalPointer(proxy, "/session/1")
        pointer.apply((p.WHEEL, 0, 60, 0))
        proxy.get_dbus_method.assert_not_called()
        pointer.apply((p.WHEEL, 0, 60, 0))
        proxy.get_dbus_method.assert_called_once_with("NotifyPointerAxisDiscrete", "org.freedesktop.portal.RemoteDesktop")
        proxy.get_dbus_method.return_value.assert_called_once_with("/session/1", {}, 0, -1, signature="oa{sv}ui")

    def test_absolute_position_uses_authorized_stream_coordinates(self):
        proxy = MagicMock()
        pointer = PortalPointer(proxy, "/session/1", [(37, {"position": (-100, 20), "size": (100, 80)})])
        pointer.apply((p.LOGICAL_ABSOLUTE, -30, 50, 0))
        proxy.get_dbus_method.assert_called_once_with("NotifyPointerMotionAbsolute", "org.freedesktop.portal.RemoteDesktop")
        proxy.get_dbus_method.return_value.assert_called_once_with("/session/1", {}, 37, 70.0, 30.0, signature="oa{sv}udd")
        with self.assertRaises(ValueError):
            pointer.apply((p.LOGICAL_ABSOLUTE, 1, 50, 0))


if __name__ == "__main__":
    unittest.main()
