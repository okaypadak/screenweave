import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import kde
import setup


class SetupTests(unittest.TestCase):
    def test_parse_ipv4(self):
        self.assertEqual(setup.parse_ipv4(" 192.168.1.5 "), "192.168.1.5")
        self.assertEqual(setup.parse_ipv4("", allow_empty=True), "")
        with self.assertRaises(ValueError):
            setup.parse_ipv4("")
        with self.assertRaises(ValueError):
            setup.parse_ipv4("0.0.0.0")
        with self.assertRaises(ValueError):
            setup.parse_ipv4("not-an-ip")

    def test_parse_pairing_lines(self):
        pin = base64.b64encode(b"a" * 32).decode("ascii")
        key = base64.b64encode(b"b" * 32).decode("ascii")
        parsed = setup.parse_pairing_lines(["192.168.1.10", "47831", pin, key])
        self.assertEqual(parsed, f"192.168.1.10\n47831\n{pin}\n{key}\n")

        with self.assertRaises(ValueError):
            setup.parse_pairing_lines(["192.168.1.10", "47831", pin])
        with self.assertRaises(ValueError):
            setup.parse_pairing_lines(["192.168.1.10", "99999", pin, key])
        with self.assertRaises(ValueError):
            setup.parse_pairing_lines(["192.168.1.10", "47831", "short", key])

    def _run_with_temp_env(self, fn):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "share/screenweave"
            legacy_root = base / "share/ekran-karart"
            libexec = base / "libexec/screenweave"
            legacy_libexec = base / "libexec/ekran-karartma"
            data_home = base / "share"
            config_home = base / "config"

            def fake_which(cmd):
                return {
                    "plasma-apply-wallpaperimage": "/usr/bin/plasma-apply-wallpaperimage",
                    "swayidle": "/usr/bin/swayidle",
                    "systemctl": "/usr/bin/systemctl",
                }.get(cmd)

            with patch.object(kde, "ROOT", root), \
                 patch.object(kde, "LEGACY_ROOT", legacy_root), \
                 patch.object(kde, "LIBEXEC", libexec), \
                 patch.object(kde, "LEGACY_LIBEXEC", legacy_libexec), \
                 patch.dict(kde.os.environ, {"XDG_DATA_HOME": str(data_home), "XDG_CONFIG_HOME": str(config_home)}), \
                 patch.object(kde.shutil, "which", side_effect=fake_which), \
                 patch.object(setup.shutil, "which", side_effect=fake_which), \
                 patch.object(kde.subprocess, "run"):
                fn(root, config_home)

    def test_interactive_server_flow(self):
        def check(root, config_home):
            answers = iter([
                "1",            # role: server
                "e",            # tray
                "h",            # dim
                "192.168.1.5",  # local ipv4
                "192.168.1.2",  # peer ipv4
            ])
            outputs = []
            with patch.object(setup, "check_dependencies", return_value=([], [])), \
                 patch.object(setup, "detect_local_ipv4", return_value="192.168.1.5"):
                setup.run_setup(
                    args=[],
                    input_fn=lambda _p="": next(answers),
                    output_fn=outputs.append,
                )

            net = json.loads((root / "mouse-server/network.json").read_text(encoding="utf-8"))
            self.assertEqual(net, {"local": "192.168.1.5", "peer": "192.168.1.2"})
            self.assertFalse((root / "pair.txt").exists())
            self.assertFalse((config_home / "autostart/screenweave-wallpaper.desktop").exists())

        self._run_with_temp_env(check)

    def test_interactive_client_flow(self):
        pin = base64.b64encode(b"c" * 32).decode("ascii")
        key = base64.b64encode(b"d" * 32).decode("ascii")

        def check(root, config_home):
            answers = iter([
                "2",            # role: client
                "e",            # tray
                "e",            # wallpaper
                "h",            # dim
                "1",            # paste 4 lines
                "192.168.1.20", # host
                "47831",        # port
                pin,            # pin
                key,            # key
            ])
            with patch.object(setup, "check_dependencies", return_value=([], [])):
                setup.run_setup(
                    args=[],
                    input_fn=lambda _p="": next(answers),
                    output_fn=lambda _m="": None,
                )

            pair_text = (root / "pair.txt").read_text(encoding="utf-8")
            self.assertEqual(pair_text, f"192.168.1.20\n47831\n{pin}\n{key}\n")
            self.assertFalse((root / "mouse-server/network.json").exists())
            self.assertTrue((config_home / "autostart/screenweave-wallpaper.desktop").is_file())

        self._run_with_temp_env(check)


if __name__ == "__main__":
    unittest.main()
