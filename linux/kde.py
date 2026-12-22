#!/usr/bin/env python3
import base64, hashlib, hmac, os, shutil, socket, ssl, struct, subprocess, sys, time
from pathlib import Path

ROOT = Path.home() / ".local/share/screenweave"
LEGACY_ROOT = Path.home() / ".local/share/ekran-karart"
LIBEXEC = Path.home() / ".local/libexec/screenweave"
LEGACY_LIBEXEC = Path.home() / ".local/libexec/ekran-karartma"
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

def _migrate_legacy_data(legacy_root, target_root):
    if not legacy_root.is_dir() or legacy_root == target_root:
        return
    for name in ("pair.txt", "display-layout.json"):
        src = legacy_root / name
        dst = target_root / name
        if src.is_file() and not src.is_symlink() and not dst.exists():
            shutil.copyfile(src, dst)
            dst.chmod(0o600)
    for src in legacy_root.glob("active-*.png"):
        dst = target_root / src.name
        if src.is_file() and not src.is_symlink() and not dst.exists():
            shutil.copyfile(src, dst)
            dst.chmod(0o600)
    legacy_server = legacy_root / "mouse-server"
    if legacy_server.is_dir() and not legacy_server.is_symlink():
        target_server = target_root / "mouse-server"
        target_server.mkdir(mode=0o700, parents=True, exist_ok=True)
        for src in legacy_server.iterdir():
            dst = target_server / src.name
            if src.is_file() and not src.is_symlink() and not dst.exists():
                shutil.copyfile(src, dst)
                dst.chmod(0o600)


def _install_executable(src, dest):
    update = dest.with_name(dest.name + ".screenweave-new")
    shutil.copyfile(src, update)
    update.chmod(0o755)
    update.replace(dest)


def install(require_wallpaper=True, enable_wallpaper=True, enable_dim=True, enable_tray=True, quiet=False):
    if require_wallpaper and not shutil.which("plasma-apply-wallpaperimage"):
        raise SystemExit("plasma-apply-wallpaperimage bulunamadı. KDE Plasma araçlarını kontrol et.")
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    _migrate_legacy_data(LEGACY_ROOT, ROOT)
    source = Path(__file__).resolve().parent
    pair_src = source / "pair.txt"
    if pair_src.is_file() and pair_src != ROOT / "pair.txt":
        shutil.copyfile(pair_src, ROOT / "pair.txt")
        (ROOT / "pair.txt").chmod(0o600)
    for name in ("kde.py", "mouse-sharing-gtk.py", "screen_layout.py", "layout_config.py", "layout_editor.py", "layout_sync.py", "kde_displays.py", "remote_displays.py", "server_identity.py", "mouse_server.py", "mouse_protocol.py", "mouse_session.py", "mouse_client.py", "capture_receiver.py", "ei_mouse_forwarder.py", "capture_coordinator.py", "capture_runtime.py", "portal_pointer.py", "portal_session.py"):
        src = source / name
        if src != ROOT / name:
            shutil.copyfile(src, ROOT / name)
        (ROOT / name).chmod(0o600)
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    icon = source / "screenweave.png"
    if not icon.is_file():
        icon = source.parent / "assets/screenweave.png"
    if icon.is_file():
        destination = data / "icons/hicolor/256x256/apps/screenweave.png"
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(icon, destination)

    LIBEXEC.mkdir(parents=True, exist_ok=True)
    _install_executable(source / "screenweave-dim.py", LIBEXEC / "screenweave-dim")
    _install_executable(source / "screenweave-tray.py", LIBEXEC / "screenweave")
    swayidle_dest = LIBEXEC / "swayidle"
    if not swayidle_dest.exists():
        legacy_swayidle = LEGACY_LIBEXEC / "swayidle"
        if legacy_swayidle.is_file():
            _install_executable(legacy_swayidle, swayidle_dest)
        else:
            system_swayidle = shutil.which("swayidle")
            if system_swayidle:
                try:
                    os.symlink(system_swayidle, swayidle_dest)
                except OSError:
                    _install_executable(Path(system_swayidle), swayidle_dest)

    apps = data / "applications"
    apps.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source / "screenweave.desktop", apps / "screenweave.desktop")
    (apps / "fedora-setup-idle-dim-tray.desktop").unlink(missing_ok=True)

    config_home = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
    systemd_dir = config_home / "systemd/user"
    systemd_dir.mkdir(parents=True, exist_ok=True)
    for unit in ("screenweave.service", "screenweave-dim.service"):
        shutil.copyfile(source / unit, systemd_dir / unit)

    legacy_units = ("fedora-setup-idle-dim-tray.service", "fedora-setup-idle-dim.service")
    systemctl = shutil.which("systemctl")
    if systemctl:
        subprocess.run(
            [systemctl, "--user", "disable", "--now", *legacy_units],
            check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    for legacy_unit in legacy_units:
        (systemd_dir / legacy_unit).unlink(missing_ok=True)
    if systemctl:
        subprocess.run([systemctl, "--user", "daemon-reload"], check=False)
        units_to_enable = []
        if enable_tray:
            units_to_enable.append("screenweave.service")
        if enable_dim:
            units_to_enable.append("screenweave-dim.service")
        if units_to_enable:
            subprocess.run(
                [systemctl, "--user", "enable", *units_to_enable],
                check=False,
            )
        if enable_tray:
            subprocess.run([systemctl, "--user", "restart", "screenweave.service"], check=False)
        if enable_dim and swayidle_dest.exists():
            subprocess.run([systemctl, "--user", "restart", "screenweave-dim.service"], check=False)

    auto = config_home / "autostart"
    auto.mkdir(parents=True, exist_ok=True)
    if enable_wallpaper:
        (auto / "screenweave-wallpaper.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=ScreenWeave\nIcon=screenweave\nOnlyShowIn=KDE;\nExec=python3 \"" + str(ROOT / "kde.py") + "\" --watch\n"
        )
    else:
        (auto / "screenweave-wallpaper.desktop").unlink(missing_ok=True)
    (auto / "ekran-karart.desktop").unlink(missing_ok=True)
    if not quiet:
        print("Kuruldu. ScreenWeave servisleri hazır.")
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
