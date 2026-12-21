from types import SimpleNamespace as Obj
import unittest
from unittest.mock import MagicMock, call
from capture_coordinator import CaptureCoordinator
import mouse_protocol as p


class Types:
    SEAT_ADDED = 1
    DEVICE_START_EMULATING = 2
    DEVICE_STOP_EMULATING = 3
    DEVICE_REMOVED = 4
    DEVICE_PAUSED = 5
    DISCONNECT = 6
    POINTER_MOTION = 7
    BUTTON_BUTTON = 8
    SCROLL_DISCRETE = 9


class Capabilities:
    POINTER = 1
    BUTTON = 2
    SCROLL = 3


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.portal, self.client = MagicMock(), MagicMock()
        self.bridge = CaptureCoordinator(self.portal, self.client,
                                         Obj(EventType=Types, DeviceCapability=Capabilities))
        self.device = object()

    def test_only_current_activation_forwards_input(self):
        motion = Obj(event_type=Types.POINTER_MOTION, device=self.device,
                     pointer_event=Obj(dx=5, dy=-3))
        self.bridge.event(Obj(event_type=Types.DEVICE_START_EMULATING,
                              device=self.device, emulating_sequence=9))
        self.bridge.activated(10)
        self.bridge.event(motion)
        self.client.send.assert_not_called()
        self.bridge.event(Obj(event_type=Types.DEVICE_START_EMULATING,
                              device=self.device, emulating_sequence=10))
        self.bridge.event(motion)
        self.client.send.assert_called_once_with((p.RELATIVE, 5, -3, 0))
        self.bridge.deactivated(9)
        self.assertEqual(self.bridge.activation_id, 10)
        self.bridge.deactivated(10)
        self.assertEqual(self.client.send.call_args_list[-1], call((p.RELEASE_ALL, 0, 0, 0)))

    def test_network_failure_releases_local_capture(self):
        self.bridge.activated(12)
        self.bridge.event(Obj(event_type=Types.DEVICE_START_EMULATING,
                              device=self.device, emulating_sequence=12))
        self.client.send.side_effect = OSError("disconnected")
        with self.assertRaises(OSError):
            self.bridge.event(Obj(event_type=Types.POINTER_MOTION, device=self.device,
                                  pointer_event=Obj(dx=1, dy=0)))
        self.portal.release.assert_called_once_with(12)
        self.portal.close.assert_called_once()
        self.client.close.assert_called_once()
        self.assertTrue(self.bridge.closed)

    def test_bind_pointer_capabilities(self):
        seat = MagicMock()
        self.bridge.event(Obj(event_type=Types.SEAT_ADDED, seat=seat))
        seat.bind.assert_called_once_with((1, 2, 3))

    def test_new_transport_sequence_can_precede_new_portal_activation(self):
        self.bridge.activated(10)
        self.bridge.event(Obj(event_type=Types.DEVICE_START_EMULATING,
                              device=self.device, emulating_sequence=11))
        self.bridge.activated(11)
        self.bridge.event(Obj(event_type=Types.POINTER_MOTION, device=self.device,
                              pointer_event=Obj(dx=2, dy=3)))
        self.assertEqual(self.client.send.call_args_list[-1], call((p.RELATIVE, 2, 3, 0)))
        self.portal.release.assert_called_once_with(10)


if __name__ == "__main__":
    unittest.main()
