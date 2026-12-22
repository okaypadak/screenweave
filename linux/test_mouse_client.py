import base64
import hashlib
from pathlib import Path
import tempfile
import struct
import unittest
from unittest.mock import patch
import mouse_client
import mouse_protocol as protocol


class MouseClientTests(unittest.TestCase):
    def test_fragmented_return_notice(self):
        with patch.object(mouse_client.MouseClient, "_heartbeat"):
            sock = unittest.mock.MagicMock()
            sock.pending.return_value = 1
            frame = b"R" + struct.pack(">ii", -100, 35)
            sock.recv.side_effect = [frame[:3], frame[3:]]
            client = mouse_client.MouseClient(sock)
            self.assertIsNone(client.poll_return())
            self.assertEqual(client.poll_return(), (-100, 35))
            client.close()
    def test_pin_checked_before_sending_secret_and_paired_handshake(self):
        with tempfile.TemporaryDirectory() as folder, \
             patch.object(mouse_client.socket, "create_connection") as connection, \
             patch.object(mouse_client.ssl, "SSLContext") as tls, \
             patch.object(mouse_client.MouseClient, "_heartbeat"):
            cert = b"certificate"
            token = bytes(range(32))
            pin = hashlib.sha256(cert).digest()
            pair = Path(folder) / "pair.txt"
            pair.write_text("localhost\n47831\n" + base64.b64encode(pin).decode() + "\n" + base64.b64encode(token).decode())
            sock = tls.return_value.wrap_socket.return_value
            sock.getpeercert.return_value = b"incorrect"
            with self.assertRaises(ValueError):
                mouse_client.MouseClient.connect(pair)
            sock.sendall.assert_not_called()
            sock.getpeercert.return_value = cert
            sock.recv.return_value = b"\x02"
            client = mouse_client.MouseClient.connect(pair)
            sock.sendall.assert_called_once_with(token + mouse_client.REQUEST)
            client.send((protocol.RELATIVE, 5, -4, 0))
            self.assertEqual(sock.sendall.call_args.args[0], protocol.encode(protocol.RELATIVE, 5, -4))
            client.close()

            sock.recv.return_value = b"\x06"
            client_abs = mouse_client.MouseClient.connect(pair)
            client_abs.close()


if __name__ == "__main__":
    unittest.main()
