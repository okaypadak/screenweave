import subprocess, tempfile, io, unittest, struct
from unittest.mock import patch, MagicMock
from pathlib import Path
import kde
class FullPacket(io.BytesIO):
    recv=io.BytesIO.read
class Packet(io.BytesIO):
    def recv(self, n):
        return self.read(min(n, 71))
class ClientTests(unittest.TestCase):
    @unittest.skipUnless((Path(__file__).resolve().parents[1]/"windows/bin/Tests.exe").exists() and kde.os.name=="nt","Build on Windows first")
    def test_windows_packets(self):
        exe=Path(__file__).resolve().parents[1]/"windows/bin/Tests.exe"
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run([str(exe),folder],check=True)
            for name in ["aurora","japan","mars","forest","coast","city","terminal","silicon","fiber","hearth"]:
                image=Path(folder)/(name+".png")
                self.assertEqual(kde.receive(FullPacket(image.with_suffix(".png.packet").read_bytes())),image.read_bytes())

    def test_invalid(self):
        for p in [b"",b"\2",b"\1"+bytes(4),b"\1"+struct.pack(">I",33)+bytes(33)]:
            with self.assertRaises((ValueError,EOFError)):
                kde.receive(Packet(p))
    def test_same(self):
        self.assertIsNone(kde.receive(Packet(b"\0")))
    def test_sync(self):
        import base64,hashlib
        with tempfile.TemporaryDirectory() as tmp, patch.object(kde,'ROOT',Path(tmp)), patch.object(kde.socket,'create_connection'),patch.object(kde.ssl,'SSLContext') as tls,patch.object(kde.subprocess,'run') as run:
            cred=base64.b64encode(hashlib.sha256(b"test").digest()).decode()
            (Path(tmp)/"pair.txt").write_text("localhost\n47831\n"+cred+"\n"+cred)
            sock=tls.return_value.wrap_socket.return_value.__enter__.return_value
            sock.getpeercert.return_value=b"wrong"
            with self.assertRaises(ValueError):
                kde.sync()
            sock.sendall.assert_not_called()
            sock.getpeercert.return_value=b"test"
            png=b"\x89PNG\r\n\x1a\n"+bytes(8)+struct.pack(">II",1920,1080)+bytes(120)
            sock.recv.side_effect=Packet(b"\1"+struct.pack(">I",len(png))+png).recv
            kde.sync()
            self.assertEqual(next(Path(tmp).glob("active-*.png")).read_bytes(),png)
            self.assertEqual(run.call_args.args[0][0],"plasma-apply-wallpaperimage")
            sock.recv.side_effect=Packet(b"\0").recv
            kde.sync()
            run.assert_called_once()

    def test_install_migrates_to_screenweave(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "share/screenweave"
            legacy_root = base / "share/ekran-karart"
            libexec = base / "libexec/screenweave"
            legacy_libexec = base / "libexec/ekran-karartma"
            data_home = base / "share"
            config_home = base / "config"

            (legacy_root / "mouse-server").mkdir(parents=True)
            (legacy_root / "pair.txt").write_text("192.168.1.2\n47831\npin\nkey\n", encoding="utf-8")
            (legacy_root / "display-layout.json").write_text("[]", encoding="utf-8")
            (legacy_root / "mouse-server/network.json").write_text('{"local":"192.168.1.5","peer":"192.168.1.2"}', encoding="utf-8")
            legacy_libexec.mkdir(parents=True)
            (legacy_libexec / "swayidle").write_text("#!/bin/sh\n", encoding="utf-8")

            apps = data_home / "applications"
            apps.mkdir(parents=True)
            (apps / "fedora-setup-idle-dim-tray.desktop").write_text("old", encoding="utf-8")
            systemd_dir = config_home / "systemd/user"
            systemd_dir.mkdir(parents=True)
            (systemd_dir / "fedora-setup-idle-dim-tray.service").write_text("old", encoding="utf-8")
            (systemd_dir / "fedora-setup-idle-dim.service").write_text("old", encoding="utf-8")
            auto = config_home / "autostart"
            auto.mkdir(parents=True)
            (auto / "ekran-karart.desktop").write_text("old", encoding="utf-8")

            def fake_which(cmd):
                return {"plasma-apply-wallpaperimage": "/usr/bin/plasma-apply-wallpaperimage",
                        "systemctl": "/usr/bin/systemctl"}.get(cmd)

            with patch.object(kde, "ROOT", root), \
                 patch.object(kde, "LEGACY_ROOT", legacy_root), \
                 patch.object(kde, "LIBEXEC", libexec), \
                 patch.object(kde, "LEGACY_LIBEXEC", legacy_libexec), \
                 patch.dict(kde.os.environ, {"XDG_DATA_HOME": str(data_home), "XDG_CONFIG_HOME": str(config_home)}), \
                 patch.object(kde.shutil, "which", side_effect=fake_which), \
                 patch.object(kde.subprocess, "run") as run:
                kde.install()

            self.assertEqual((root / "pair.txt").read_text(encoding="utf-8"), "192.168.1.2\n47831\npin\nkey\n")
            self.assertEqual((root / "display-layout.json").read_text(encoding="utf-8"), "[]")
            self.assertTrue((root / "mouse-server/network.json").is_file())
            self.assertTrue((libexec / "screenweave").is_file())
            self.assertTrue((libexec / "screenweave-dim").is_file())
            self.assertTrue((libexec / "swayidle").is_file())
            self.assertTrue((apps / "screenweave.desktop").is_file())
            self.assertFalse((apps / "fedora-setup-idle-dim-tray.desktop").exists())
            self.assertTrue((systemd_dir / "screenweave.service").is_file())
            self.assertTrue((systemd_dir / "screenweave-dim.service").is_file())
            self.assertFalse((systemd_dir / "fedora-setup-idle-dim-tray.service").exists())
            self.assertFalse((systemd_dir / "fedora-setup-idle-dim.service").exists())
            self.assertTrue((auto / "screenweave-wallpaper.desktop").is_file())
            self.assertFalse((auto / "ekran-karart.desktop").exists())
            commands = [call.args[0] for call in run.call_args_list]
            self.assertIn(["/usr/bin/systemctl", "--user", "daemon-reload"], commands)
            self.assertIn(["/usr/bin/systemctl", "--user", "enable", "screenweave.service", "screenweave-dim.service"], commands)
            self.assertIn(["/usr/bin/systemctl", "--user", "restart", "screenweave.service"], commands)
            self.assertIn(["/usr/bin/systemctl", "--user", "restart", "screenweave-dim.service"], commands)
if __name__=="__main__": unittest.main()
