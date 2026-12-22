#!/usr/bin/env python3
"""Interactive role-based installer and setup wizard for ScreenWeave (Linux)."""

import argparse
import base64
import importlib.util
import ipaddress
import json
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import kde
import server_identity

DEFAULT_PORT = 47831
HERE = Path(__file__).resolve().parent


def detect_local_ipv4():
    """Best-effort detection of the primary local IPv4 address."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("1.1.1.1", 80))
            ip = sock.getsockname()[0]
            addr = ipaddress.IPv4Address(ip)
            if not addr.is_loopback and not addr.is_unspecified:
                return str(addr)
    except OSError:
        pass
    return ""


def parse_ipv4(value, allow_empty=False):
    """Validate and normalize an IPv4 address string."""
    text = value.strip()
    if not text:
        if allow_empty:
            return ""
        raise ValueError("IPv4 adresi boş olamaz.")
    addr = ipaddress.IPv4Address(text)
    if addr.is_unspecified:
        raise ValueError("0.0.0.0 kullanılamaz; geçerli bir IPv4 adresi girin.")
    return str(addr)


def parse_pairing_lines(lines):
    """Validate ScreenWeave's 4-line pairing format and return normalized text."""
    cleaned = [line.strip() for line in lines if line.strip()]
    if len(cleaned) != 4:
        raise ValueError("Eşleştirme bilgisi tam olarak 4 satır olmalıdır (host, port, pin, anahtar).")
    host, port_text, pin_b64, key_b64 = cleaned
    if not host:
        raise ValueError("Sunucu adresi boş olamaz.")
    try:
        port = int(port_text)
    except ValueError as exc:
        raise ValueError("Port sayı olmalıdır.") from exc
    if not 1 <= port <= 65535:
        raise ValueError("Port 1 ile 65535 arasında olmalıdır.")
    try:
        pin = base64.b64decode(pin_b64, validate=True)
        key = base64.b64decode(key_b64, validate=True)
    except Exception as exc:
        raise ValueError("PIN veya anahtar geçerli base64 formatında değil.") from exc
    if len(pin) != 32 or len(key) != 32:
        raise ValueError("PIN ve anahtar 32 bayt (base64) uzunluğunda olmalıdır.")
    return f"{host}\n{port}\n{pin_b64}\n{key_b64}\n"


def _has_module(name):
    return importlib.util.find_spec(name) is not None


def check_dependencies(role):
    """Return (missing_required_pkgs, missing_optional_items) for the selected role."""
    missing_pip = []
    missing_system = []

    if role in ("server", "both") and not _has_module("cryptography"):
        missing_pip.append(("cryptography>=41", HERE / "requirements-server.txt", "Sunucu TLS kimliği için gerekli"))

    if role in ("client", "both") and not _has_module("libei"):
        missing_pip.append(("python-libei", HERE / "requirements-capture.txt", "İstemci InputCapture fare yakalama için (isteğe bağlı/deneysel)"))

    for mod, pkg in (("PySide6", "PySide6"), ("dbus", "python3-dbus"), ("gi", "PyGObject (GTK 4 / Libadwaita)")):
        if not _has_module(mod):
            missing_system.append(pkg)

    return missing_pip, missing_system


def prompt_choice(title, options, default=None, input_fn=input, output_fn=print):
    """Prompt the user to pick one option from [(key, label), ...]."""
    output_fn(f"\n{title}")
    for key, label in options:
        marker = " (varsayılan)" if key == default else ""
        output_fn(f"  [{key}] {label}{marker}")
    valid = {key: key for key, _ in options}
    while True:
        suffix = f" [{default}]" if default else ""
        ans = input_fn(f"Seçiminiz{suffix}: ").strip()
        if not ans and default is not None:
            return default
        if ans in valid:
            return valid[ans]
        output_fn("Geçersiz seçim, lütfen listeden bir numara girin.")


def prompt_yes_no(question, default=True, input_fn=input):
    hint = "E/h" if default else "e/H"
    while True:
        ans = input_fn(f"{question} [{hint}]: ").strip().lower()
        if not ans:
            return default
        if ans in ("e", "evet", "y", "yes"):
            return True
        if ans in ("h", "hayır", "hayir", "n", "no"):
            return False


def prompt_validated(label, validator, default="", input_fn=input, output_fn=print):
    while True:
        suffix = f" [{default}]" if default else ""
        raw = input_fn(f"{label}{suffix}: ").strip()
        if not raw and default:
            raw = default
        try:
            return validator(raw)
        except ValueError as exc:
            output_fn(f"Hata: {exc}")


def save_network_config(root_dir, local_ip, peer_ip):
    network_file = Path(root_dir) / "mouse-server/network.json"
    network_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    network_file.write_text(
        json.dumps({"local": local_ip, "peer": peer_ip}, ensure_ascii=False),
        encoding="utf-8",
    )
    network_file.chmod(0o600)
    return network_file


def save_pair_config(root_dir, pairing_content):
    pair_file = Path(root_dir) / "pair.txt"
    pair_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    pair_file.write_text(pairing_content, encoding="utf-8")
    pair_file.chmod(0o600)
    return pair_file


def maybe_install_pip_reqs(missing_pip, input_fn=input, output_fn=print, run_fn=subprocess.run):
    if not missing_pip:
        return
    output_fn("\nEksik Python paketleri tespit edildi:")
    for pkg, req_file, desc in missing_pip:
        output_fn(f"  - {pkg}: {desc} ({req_file.name})")
    if prompt_yes_no("Eksik Python paketlerini pip ile kurmayı deneyelim mi?", default=True, input_fn=input_fn):
        seen = set()
        for _pkg, req_file, _desc in missing_pip:
            if req_file in seen or not req_file.is_file():
                continue
            seen.add(req_file)
            cmd = [sys.executable, "-m", "pip", "install", "--user", "-r", str(req_file)]
            output_fn(f"Çalıştırılıyor: {' '.join(cmd)}")
            result = run_fn(cmd, check=False)
            if getattr(result, "returncode", 1) != 0:
                output_fn(f"Uyarı: {req_file.name} kurulumu tamamlanamadı. Gerekirse elle kurabilirsiniz.")


def configure_server_interactive(root_dir, input_fn=input, output_fn=print):
    output_fn("\n--- Sunucu (Server) Yapılandırması ---")
    detected_ip = detect_local_ipv4()
    local_ip = prompt_validated(
        "Bu Linux cihazının yerel IPv4 adresi",
        lambda v: parse_ipv4(v, allow_empty=False),
        default=detected_ip,
        input_fn=input_fn,
        output_fn=output_fn,
    )
    peer_ip = prompt_validated(
        "Bağlanacak karşı cihazın (İstemci/Windows) IPv4 adresi (isteğe bağlı, boş bırakabilirsiniz)",
        lambda v: parse_ipv4(v, allow_empty=True),
        default="",
        input_fn=input_fn,
        output_fn=output_fn,
    )
    net_file = save_network_config(root_dir, local_ip, peer_ip)
    output_fn(f"Ağ ayarları kaydedildi: {net_file}")

    pairing_info = None
    if _has_module("cryptography"):
        try:
            pairing_info = server_identity.pairing_text(Path(root_dir) / "mouse-server", local_ip, DEFAULT_PORT)
            output_fn("\nSunucu TLS kimliği hazır! İstemci cihaza yapıştırılacak eşleştirme bilgileri:")
            output_fn("-" * 50)
            output_fn(pairing_info.strip())
            output_fn("-" * 50)
        except Exception as exc:
            output_fn(f"Uyarı: Sunucu kimliği oluşturulamadı: {exc}")
    else:
        output_fn("Not: 'cryptography' paketi yüklü olmadığı için sunucu eşleştirme anahtarı henüz üretilmedi.")
    return local_ip, peer_ip, pairing_info


def configure_client_interactive(root_dir, input_fn=input, output_fn=print):
    output_fn("\n--- İstemci (Client) Yapılandırması ---")
    existing = Path(root_dir) / "pair.txt"
    if existing.is_file():
        output_fn(f"Mevcut eşleştirme dosyası bulundu: {existing}")
        if not prompt_yes_no("Mevcut pair.txt dosyasını yenilemek ister misiniz?", default=False, input_fn=input_fn):
            return existing

    mode = prompt_choice(
        "Sunucu eşleştirme bilgilerini (pair.txt) nasıl girmek istersiniz?",
        [
            ("1", "4 satırlık eşleştirme metnini yapıştır (host / port / pin / anahtar)"),
            ("2", "Bilgileri tek tek gir"),
            ("3", "Hazır pair.txt dosya yolunu göster"),
            ("4", "Şimdilik atla (daha sonra ekle)"),
        ],
        default="1",
        input_fn=input_fn,
        output_fn=output_fn,
    )

    if mode == "4":
        output_fn("İstemci eşleştirme adımı atlandı.")
        return None

    while True:
        try:
            if mode == "1":
                output_fn("Lütfen 4 satırı yapıştırın (her satırdan sonra Enter):")
                lines = [input_fn(f"Satır {i}/4: ") for i in range(1, 5)]
                content = parse_pairing_lines(lines)
            elif mode == "2":
                host = input_fn("Sunucu IPv4 veya alan adı: ").strip()
                port = input_fn(f"Port [{DEFAULT_PORT}]: ").strip() or str(DEFAULT_PORT)
                pin = input_fn("Sertifika PIN (base64): ").strip()
                key = input_fn("Eşleştirme Anahtarı (base64): ").strip()
                content = parse_pairing_lines([host, port, pin, key])
            else:
                src_path = Path(input_fn("pair.txt dosya yolu: ").strip()).expanduser()
                content = parse_pairing_lines(src_path.read_text(encoding="utf-8").splitlines())
            saved = save_pair_config(root_dir, content)
            output_fn(f"Eşleştirme bilgileri kaydedildi: {saved}")
            return saved
        except (ValueError, OSError) as exc:
            output_fn(f"Hata: {exc}")
            if not prompt_yes_no("Tekrar denemek ister misiniz?", default=True, input_fn=input_fn):
                return None


def run_setup(args=None, input_fn=input, output_fn=print, run_fn=subprocess.run):
    os.umask(0o077)
    parser = argparse.ArgumentParser(description="ScreenWeave etkileşimli kurulum sihirbazı")
    parser.add_argument("--role", choices=("server", "client", "both"), help="Cihaz rolü")
    parser.add_argument("--non-interactive", action="store_true", help="Soru sormadan varsayılanlarla kur")
    parsed = parser.parse_args(args)

    output_fn("==========================================")
    output_fn("   ScreenWeave Kurulum Sihirbazı (Linux)")
    output_fn("==========================================")

    if parsed.role:
        role = parsed.role
    elif parsed.non_interactive:
        role = "both"
    else:
        role_choice = prompt_choice(
            "Bu bilgisayar ScreenWeave düzeninde ne olacak (nesiniz)?",
            [
                ("1", "Sunucu (Server) — Diğer cihazlar buna bağlanacak"),
                ("2", "İstemci (Client) — Başka bir ScreenWeave sunucusuna bağlanacak"),
                ("3", "Her ikisi (Sunucu + İstemci) — Çift yönlü paylaşım"),
            ],
            default="3",
            input_fn=input_fn,
            output_fn=output_fn,
        )
        role = {"1": "server", "2": "client", "3": "both"}[role_choice]

    missing_pip, missing_system = check_dependencies(role)
    if missing_system:
        output_fn("\nUyarı: Bazı masaüstü arayüz paketleri eksik görünüyor: " + ", ".join(missing_system))
        output_fn("  Tepsi simgesi ve GTK penceresi için sistem paket yöneticinizden bunları kurmanız gerekebilir.")

    if not parsed.non_interactive:
        maybe_install_pip_reqs(missing_pip, input_fn=input_fn, output_fn=output_fn, run_fn=run_fn)

    has_wallpaper_cmd = bool(shutil.which("plasma-apply-wallpaperimage"))
    has_swayidle = bool(shutil.which("swayidle")) or (kde.LEGACY_LIBEXEC / "swayidle").is_file() or (kde.LIBEXEC / "swayidle").is_file()

    if parsed.non_interactive:
        enable_tray = True
        enable_wallpaper = (role in ("client", "both")) and has_wallpaper_cmd
        enable_dim = has_swayidle
    else:
        output_fn("\n--- Masaüstü Bileşenleri ---")
        enable_tray = prompt_yes_no("Sistem tepsisi ve GTK arayüzü (screenweave.service) kurulsun mu?", default=True, input_fn=input_fn)
        enable_wallpaper = False
        if role in ("client", "both"):
            if has_wallpaper_cmd:
                enable_wallpaper = prompt_yes_no("KDE duvar kâğıdı otomatik eşitlemesi açılsın mı?", default=True, input_fn=input_fn)
            else:
                output_fn("Not: 'plasma-apply-wallpaperimage' bulunamadı; KDE duvar kâğıdı eşitlemesi atlanıyor.")
        enable_dim = False
        if has_swayidle:
            enable_dim = prompt_yes_no("Prizde boşta ekran karartma (screenweave-dim.service) açılsın mı?", default=True, input_fn=input_fn)
        else:
            output_fn("Not: 'swayidle' bulunamadı; boşta ekran karartma servisi atlanıyor.")

    kde.install(
        require_wallpaper=False,
        enable_wallpaper=enable_wallpaper,
        enable_dim=enable_dim,
        enable_tray=enable_tray,
        quiet=True,
    )

    if not parsed.non_interactive:
        if role in ("server", "both"):
            configure_server_interactive(kde.ROOT, input_fn=input_fn, output_fn=output_fn)
        if role in ("client", "both"):
            configure_client_interactive(kde.ROOT, input_fn=input_fn, output_fn=output_fn)

    output_fn("\n==========================================")
    output_fn("Kurulum tamamlandı!")
    role_tr = {"server": "Sunucu", "client": "İstemci", "both": "Sunucu + İstemci"}[role]
    output_fn(f"  Rol: {role_tr}")
    output_fn(f"  Veri dizini: {kde.ROOT}")
    if enable_tray:
        output_fn("  Sistem tepsisi servisi: Etkin (screenweave.service)")
    if enable_wallpaper:
        output_fn("  KDE duvar kâğıdı eşitleme: Etkin")
    if enable_dim:
        output_fn("  Boşta ekran karartma: Etkin (screenweave-dim.service)")
    output_fn("==========================================")


if __name__ == "__main__":
    run_setup()
