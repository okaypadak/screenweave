import io
import unittest
from unittest.mock import MagicMock, patch
import mouse_protocol as p
from capture_receiver import CaptureReceiver


class FakeSocket(io.BytesIO):
    def recv(self, size):
        return self.read(min(4, size))


class ReceiverTests(unittest.TestCase):
    def test_fragmented_events_are_dispatched_on_idle_and_closed(self):
        events = [(p.RELATIVE, 3, -2, 0), (p.BUTTON, 1, 1, 0)]
        sock = FakeSocket(b"\x04" + b"".join(p.encode(*event) for event in events))
        callbacks = []
        pointer, finished = MagicMock(), MagicMock()
        receiver = CaptureReceiver("pair", pointer, lambda *args: callbacks.append(args), finished)
        with patch("capture_receiver.open_paired", return_value=sock):
            receiver._receive()
        self.assertFalse(pointer.apply.called)
        while callbacks:
            callback, *args = callbacks.pop(0)
            callback(*args)
        self.assertEqual(pointer.apply.call_args_list[0].args[0], events[0])
        self.assertEqual(pointer.apply.call_args_list[1].args[0], events[1])
        pointer.close.assert_called_once()
        finished.assert_called_once()

    def test_bad_handshake_closes_pointer_without_applying_events(self):
        callbacks = []
        pointer, finished = MagicMock(), MagicMock()
        receiver = CaptureReceiver("pair", pointer, lambda *args: callbacks.append(args), finished)
        with patch("capture_receiver.open_paired", return_value=FakeSocket(b"\0")):
            receiver._receive()
        callback, *args = callbacks.pop()
        callback(*args)
        pointer.apply.assert_not_called()
        pointer.close.assert_called_once()
        finished.assert_called_once()

    def test_receive_extends_socket_timeout_for_wait(self):
        class TimeoutFakeSocket(FakeSocket):
            def __init__(self, data):
                super().__init__(data)
                self.timeout = 6

            def settimeout(self, value):
                self.timeout = value

        sock = TimeoutFakeSocket(b"\x04")
        receiver = CaptureReceiver("pair", MagicMock(), lambda *args: None, MagicMock())
        with patch("capture_receiver.open_paired", return_value=sock):
            receiver._receive()
        self.assertEqual(sock.timeout, 300)


if __name__ == "__main__":
    unittest.main()
