#!/usr/bin/env python3
import base64, hashlib, hmac, os, shutil, socket, ssl, struct, subprocess, sys, time
from pathlib import Path

ROOT = Path.home()/".local/share/ekran-karart"
def read_exact(sock, size):
    data = bytearray()
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise EOFError("Bağlantı kesildi")
        data.extend(chunk)
    return bytes(data)

def receive(sock):
    status = read_exact(sock, 1)
    if status == b'\0':
        return None
    if status != b'\1':
        raise ValueError("Yanıt tanınmadı")
    n, = struct.unpack(">I",read_exact(sock,4))
    if not 32 <= n <= 12*1024*1024:
        raise ValueError("Geçersiz boyut")
    data = read_exact(sock,n)
    if data[:8] != b'\x89PNG\r\n\x1a\n' or struct.unpack(">II",data[16:24]) != (1920,1080):
        raise ValueError("1920×1080 PNG bekleniyor")
    return data

def sync():
    host,port,pin,key=(ROOT/"pair.txt").read_text().splitlines()
    old=next(ROOT.glob("active-*.png"),None)
    digest=hashlib.sha256(old.read_bytes()).digest() if old else bytes(32)
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname=False
    ctx.verify_mode=ssl.CERT_NONE  # Verify the paired DER fingerprint before sending credentials.
    with socket.create_connection((host,int(port)),timeout=6) as raw:
        with ctx.wrap_socket(raw,server_hostname=host) as sock:
            if not hmac.compare_digest(hashlib.sha256(sock.getpeercert(True)).digest(),base64.b64decode(pin)):
                raise ValueError("Windows sertifikası eşleşmiyor")
            sock.sendall(base64.b64decode(key)+digest)
            data=receive(sock)
    if data is None:
        return
    new=ROOT/("next-"+hashlib.sha256(data).hexdigest()+".png")
    new.write_bytes(data)
    target=ROOT/new.name.replace("next-","active-")
    new.replace(target)
    try:
        subprocess.run(["plasma-apply-wallpaperimage",str(target)],check=True,timeout=15)
    except Exception:
        if old!=target:
            target.unlink(missing_ok=True)
        raise
    if old and old!=target:
        old.unlink(missing_ok=True)
    print("KDE duvar kâğıdı güncellendi",flush=True)

def install():
    if not shutil.which("plasma-apply-wallpaperimage"):
        raise SystemExit("plasma-apply-wallpaperimage bulunamadı. KDE Plasma araçlarını kontrol et.")
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    for name in ("pair.txt","kde.py"):
        src=Path(__file__).resolve().with_name(name)
        if src!=ROOT/name:
            shutil.copyfile(src,ROOT/name)
        (ROOT/name).chmod(0o600)
    for name in ("mouse-sharing-gtk.py", "screen_layout.py", "layout_config.py", "layout_editor.py", "layout_sync.py", "kde_displays.py", "remote_displays.py", "server_identity.py", "mouse_server.py", "mouse_protocol.py", "mouse_session.py", "mouse_client.py", "capture_receiver.py", "ei_mouse_forwarder.py", "capture_coordinator.py", "capture_runtime.py", "portal_pointer.py", "portal_session.py"):
        src = Path(__file__).resolve().with_name(name)
        if src != ROOT/name:
            shutil.copyfile(src, ROOT/name)
        (ROOT/name).chmod(0o600)
    data=Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local/share")
    source=Path(__file__).resolve().parent
    icon=source/"screenweave.png"
    if not icon.exists():
        icon=source.parent/"assets/screenweave.png"
    destination=data/"icons/hicolor/256x256/apps/screenweave.png"
    destination.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(icon,destination)
    helper=Path.home()/".local/libexec/ekran-karartma/idle-dim"
    if helper.is_file() and not helper.is_symlink():
        backup=helper.with_name("idle-dim.pre-screenweave")
        if not backup.exists():
            shutil.copy2(helper,backup)
        update=helper.with_name("idle-dim.screenweave-new")
        shutil.copyfile(source/"idle-dim.py",update)
        update.chmod(0o755)
        update.replace(helper)
    tray=Path.home()/".local/libexec/ekran-karartma/idle-dim-tray"
    if tray.is_file() and not tray.is_symlink():
        backup=tray.with_name("idle-dim-tray.pre-screenweave")
        if not backup.exists():
            shutil.copy2(tray,backup)
        update=tray.with_name("idle-dim-tray.screenweave-new")
        shutil.copyfile(source/"idle-dim-tray.py",update)
        update.chmod(0o755)
        update.replace(tray)
        apps=data/"applications"
        apps.mkdir(parents=True,exist_ok=True)
        desktop="fedora-setup-idle-dim-tray.desktop"
        shutil.copyfile(source/desktop,apps/desktop)
    auto=Path(os.getenv("XDG_CONFIG_HOME",Path.home()/".config"))/"autostart"
    auto.mkdir(parents=True,exist_ok=True)
    (auto/"ekran-karart.desktop").write_text("[Desktop Entry]\nType=Application\nName=ScreenWeave\nIcon=screenweave\nOnlyShowIn=KDE;\nExec=python3 \""+str(ROOT/"kde.py")+"\" --watch\n")
    print("Kuruldu. Sonraki KDE oturumunda eşitleme başlayacak.")
if __name__=="__main__":
    os.umask(0o077)
    if sys.argv[1:]==["--install"]:
        install()
    elif sys.argv[1:]==["--once"]:
        sync()
    elif sys.argv[1:]==["--watch"]:
        while True:
            try:
                sync()
            except Exception as e:
                print(str(e),file=sys.stderr,flush=True)
            time.sleep(5)
    else:
        raise SystemExit("python3 kde.py --install | --once | --watch")
