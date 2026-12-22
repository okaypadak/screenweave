from types import SimpleNamespace as Obj
import unittest
from unittest.mock import MagicMock, call
from ei_mouse_forwarder import EiMouseForwarder
import mouse_protocol as p


class Types:
    POINTER_MOTION = 1
    BUTTON_BUTTON = 2
    SCROLL_DISCRETE = 3
    DISCONNECT = 4
    DEVICE_PAUSED = 5
    DEVICE_REMOVED = 6
    KEYBOARD_KEY = 7


class ForwarderTests(unittest.TestCase):
    def setUp(self):
        self.client = MagicMock()
        self.forwarder = EiMouseForwarder(self.client, Types)
        self.forwarder.activate()

    def test_motion_keeps_fractional_deltas(self):
        event = Obj(event_type=Types.POINTER_MOTION, pointer_event=Obj(dx=0.6, dy=-0.6))
        self.forwarder.handle(event)
        self.client.send.assert_not_called()
        self.forwarder.handle(event)
        self.client.send.assert_called_once_with((p.RELATIVE, 1, -1, 0))

    def test_buttons_and_disconnect_release(self):
        event = Obj(event_type=Types.BUTTON_BUTTON, button_event=Obj(button=0x110, is_press=True))
        self.forwarder.handle(event)
        self.forwarder.handle(event)
        self.forwarder.handle(Obj(event_type=Types.DISCONNECT))
        self.assertEqual(self.client.send.call_args_list,
                         [call((p.BUTTON, 1, 1, 0)), call((p.RELEASE_ALL, 0, 0, 0))])
        self.assertFalse(self.forwarder.active)

    def test_wheel_direction_and_bounds(self):
        self.forwarder.handle(Obj(event_type=Types.SCROLL_DISCRETE,
                                  scroll_discrete_event=Obj(dx=120, dy=-120)))
        self.client.send.assert_called_once_with((p.WHEEL, 120, 120, 0))
        with self.assertRaises(ValueError):
            self.forwarder._motion(float("nan"), 0)

    def test_close_even_when_release_fails(self):
        self.client.send.side_effect = OSError("network closed")
        with self.assertRaises(OSError):
            self.forwarder.close()
        self.client.close.assert_called_once()
        self.assertFalse(self.forwarder.active)

    def test_keyboard_events_and_disconnect_release(self):
        self.forwarder.handle(Obj(event_type=Types.KEYBOARD_KEY, keyboard_event=Obj(key=30, is_press=True)))
        self.forwarder.handle(Obj(event_type=Types.KEYBOARD_KEY, keyboard_event=Obj(key=30, is_press=False)))
        self.forwarder.handle(Obj(event_type=Types.KEYBOARD_KEY, keyboard_event=Obj(key=29, is_press=True)))
        self.forwarder.handle(Obj(event_type=Types.DISCONNECT))
        self.assertEqual(self.client.send.call_args_list, [
            call((p.KEY, 30, 1, 0)),
            call((p.KEY, 30, 0, 0)),
            call((p.KEY, 29, 1, 0)),
            call((p.RELEASE_ALL, 0, 0, 0)),
        ])
        self.assertFalse(self.forwarder.keys)


if __name__ == "__main__":
    unittest.main()
