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
            (Path(tmp)/"pair.txt").write_text("localhost\n49183\n"+cred+"\n"+cred)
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
if __name__=="__main__": unittest.main()
