import base64
import importlib.util
import os
import hashlib
import ssl
from pathlib import Path
import tempfile
import unittest

import server_identity


@unittest.skipUnless(importlib.util.find_spec("cryptography"), "cryptography is required")
class ServerIdentityTests(unittest.TestCase):
    def test_stable_pairing_and_context_without_listener(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "identity"
            first = server_identity.pairing_text(root, "192.0.2.10")
            second = server_identity.pairing_text(root, "192.0.2.10")
            self.assertEqual(first, second)
            address, port, pin, token = first.splitlines()
            self.assertEqual((address, port), ("192.0.2.10", "47831"))
            self.assertEqual(len(base64.b64decode(pin, validate=True)), 32)
            self.assertEqual(len(base64.b64decode(token, validate=True)), 32)
            self.assertIsNotNone(server_identity.server_context(root))
            if os.name == "posix":
                self.assertEqual((root.stat().st_mode & 0o777), 0o700)
                self.assertEqual(((root / "server.pem").stat().st_mode & 0o777), 0o600)
                self.assertEqual(((root / "token.bin").stat().st_mode & 0o777), 0o600)

    def test_invalid_addresses_do_not_create_identity(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "identity"
            for address in ("0.0.0.0", "::1", "not-an-address"):
                with self.assertRaises(ValueError):
                    server_identity.pairing_text(root, address)
            self.assertFalse(root.exists())

    def test_tls_handshake_and_certificate_pin_in_memory(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "identity"
            _, _, encoded_pin, _ = server_identity.pairing_text(root, "192.0.2.10").splitlines()
            server_context = server_identity.server_context(root)
            client_context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            client_context.check_hostname = False
            client_context.verify_mode = ssl.CERT_NONE
            ci, co, si, so = ssl.MemoryBIO(), ssl.MemoryBIO(), ssl.MemoryBIO(), ssl.MemoryBIO()
            client = client_context.wrap_bio(ci, co, server_hostname="192.0.2.10")
            server = server_context.wrap_bio(si, so, server_side=True)
            done = [False, False]
            for _ in range(20):
                for index, endpoint in enumerate((client, server)):
                    if not done[index]:
                        try:
                            endpoint.do_handshake()
                            done[index] = True
                        except ssl.SSLWantReadError:
                            pass
                si.write(co.read())
                ci.write(so.read())
                if all(done):
                    break
            self.assertTrue(all(done), "TLS handshake did not finish")
            self.assertEqual(hashlib.sha256(client.getpeercert(binary_form=True)).digest(), base64.b64decode(encoded_pin))
            client.write(b"screenweave-test")
            si.write(co.read())
            self.assertEqual(server.read(16), b"screenweave-test")


if __name__ == "__main__":
    unittest.main()
