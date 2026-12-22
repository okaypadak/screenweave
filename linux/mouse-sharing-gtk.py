#!/usr/bin/env python3
"""GTK 4 / Libadwaita role-based setup, display layout, and mouse sharing interface."""

import argparse
import base64
import ipaddress
import json
import os
import signal
import socket
import subprocess
import sys
import threading
from pathlib import Path

import gi
import kde_displays

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk


APP_CSS = b"""
.role-card {
    background-color: @card_bg_color;
    border-radius: 16px;
    border: 1px solid alpha(@window_fg_color, 0.12);
    padding: 20px;
    transition: border-color 150ms ease, background-color 150ms ease;
}
.role-card:hover {
    border-color: alpha(@accent_bg_color, 0.55);
}
.role-tag {
    font-size: 0.78em;
    font-weight: 700;
    padding: 3px 10px;
    border-radius: 999px;
    background-color: alpha(@accent_bg_color, 0.16);
    color: @accent_color;
}
.status-card {
    padding: 14px 16px;
}
.status-pill {
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 0.82em;
    font-weight: 600;
    background-color: alpha(@window_fg_color, 0.08);
    color: @window_fg_color;
}
.status-pill.active {
    background-color: alpha(@success_color, 0.20);
    color: @success_color;
}
.status-pill.warn {
    background-color: alpha(@warning_color, 0.20);
    color: @warning_color;
}
.pairing-view {
    padding: 10px 12px;
    border-radius: 10px;
    border: 1px solid alpha(@window_fg_color, 0.10);
    background-color: alpha(@window_fg_color, 0.04);
    font-family: "JetBrains Mono", monospace;
    font-size: 0.9em;
}
.pairing-view text {
    background-color: transparent;
}
"""

DATA_ROOT = Path.home() / ".local/share/screenweave"
ROLE_FILE = DATA_ROOT / "role.txt"
PAIR_FILE = DATA_ROOT / "pair.txt"
LAYOUT_PATH = DATA_ROOT / "display-layout.json"
NETWORK_FILE = DATA_ROOT / "mouse-server/network.json"
PORTAL_TOKEN_FILE = DATA_ROOT / "portal-restore-token.txt"


def _load_portal_token():
    try:
        token = PORTAL_TOKEN_FILE.read_text(encoding="utf-8").strip()
        return token or None
    except OSError:
        return None


def _save_portal_token(token):
    try:
        DATA_ROOT.mkdir(parents=True, exist_ok=True)
        PORTAL_TOKEN_FILE.write_text(token, encoding="utf-8")
        PORTAL_TOKEN_FILE.chmod(0o600)
    except OSError:
        pass


def _clear_group(group, rows):
    for row in rows:
        group.remove(row)
    rows.clear()


def _detect_local_ipv4():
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


def _parse_pairing_text(raw_text):
    cleaned = [line.strip() for line in raw_text.splitlines() if line.strip()]
    if len(cleaned) != 4:
        raise ValueError("Eşleştirme kodu tam olarak 4 satır olmalıdır (IP, port, pin, anahtar).")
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
        raise ValueError("PIN ve anahtar 32 bayt uzunluğunda olmalıdır.")
    return f"{host}\n{port}\n{pin_b64}\n{key_b64}\n", host, port


def _set_pill(pill, text, state="neutral"):
    pill.set_text(text)
    pill.remove_css_class("active")
    pill.remove_css_class("warn")
    if state == "active":
        pill.add_css_class("active")
    elif state == "warn":
        pill.add_css_class("warn")


def _screenweave_icon_path():
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    for path in (
        data / "icons/hicolor/256x256/apps/screenweave.png",
        Path(__file__).resolve().with_name("screenweave.png"),
        Path(__file__).resolve().parents[1] / "assets/screenweave.png",
    ):
        if path.is_file():
            return path
    return None


class Application(Adw.Application):
    def __init__(self, initial_page=None):
        super().__init__(
            application_id="work.screenweave.MouseSharing",
            flags=Gio.ApplicationFlags.NON_UNIQUE,
        )
        self.initial_page = initial_page

    def do_startup(self):
        Adw.Application.do_startup(self)
        GLib.set_prgname("screenweave")
        GLib.set_application_name("ScreenWeave")
        Gtk.Window.set_default_icon_name("screenweave")
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.DEFAULT)
        provider = Gtk.CssProvider()
        provider.load_from_data(APP_CSS)
        display = Gdk.Display.get_default()
        if display:
            Gtk.StyleContext.add_provider_for_display(
                display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
            icon_path = _screenweave_icon_path()
            if icon_path is not None:
                Gtk.IconTheme.get_for_display(display).add_search_path(str(icon_path.parent))

    def do_activate(self):
        window = Adw.ApplicationWindow(
            application=self, title="ScreenWeave — Kurulum ve Bağlantı"
        )
        window.set_icon_name("screenweave")
        window.set_default_size(700, 760)

        toolbar = Adw.ToolbarView()
        window.set_content(toolbar)

        header = Adw.HeaderBar()
        back_button = Gtk.Button(label="← Rolü değiştir")
        back_button.set_visible(False)
        header.pack_start(back_button)

        header_title = Adw.WindowTitle(title="ScreenWeave", subtitle="Kurulum ve Bağlantı")
        icon_path = _screenweave_icon_path()
        if icon_path is not None:
            app_icon = Gtk.Image.new_from_file(str(icon_path))
        else:
            app_icon = Gtk.Image.new_from_icon_name("screenweave")
        app_icon.set_pixel_size(22)
        title_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title_box.set_valign(Gtk.Align.CENTER)
        title_box.append(app_icon)
        title_box.append(header_title)
        header.set_title_widget(title_box)

        displays_nav_btn = Gtk.Button(label="Ekran ayarları…")
        displays_nav_btn.set_visible(False)
        header.pack_end(displays_nav_btn)

        toolbar.add_top_bar(header)

        stack = Adw.ViewStack()
        toolbar.set_content(stack)

        display = Gdk.Display.get_default()
        monitors = display.get_monitors() if display else None
        window_closed = [False]
        last_role_view = ["choose"]

        def load_role():
            try:
                value = ROLE_FILE.read_text(encoding="utf-8").strip()
                return value if value in ("server", "client") else ""
            except OSError:
                return ""

        def save_role(role):
            try:
                ROLE_FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                ROLE_FILE.write_text(role, encoding="utf-8")
                ROLE_FILE.chmod(0o600)
            except OSError:
                pass

        def load_network():
            try:
                data = json.loads(NETWORK_FILE.read_text(encoding="utf-8"))
                return str(data.get("local", "")), str(data.get("peer", ""))
            except (OSError, ValueError):
                return "", ""

        def save_network(local_ip, peer_ip):
            NETWORK_FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            NETWORK_FILE.write_text(
                json.dumps({"local": local_ip, "peer": peer_ip}, ensure_ascii=False),
                encoding="utf-8",
            )
            NETWORK_FILE.chmod(0o600)

        saved_local, saved_peer = load_network()

        # ------------------------------------------------------------------
        # View 1: Rol Seçimi (Windows MouseSharing.cs mantığı)
        # ------------------------------------------------------------------
        choose_scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        choose_clamp = Adw.Clamp(maximum_size=720, margin_top=24, margin_bottom=24, margin_start=20, margin_end=20)
        choose_scroll.set_child(choose_clamp)
        choose_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        choose_clamp.set_child(choose_box)

        choose_title = Gtk.Label(label="Bu bilgisayar nasıl çalışacak?", xalign=0)
        choose_title.add_css_class("title-1")
        choose_sub = Gtk.Label(
            label="Görevinizi seçin. Sonraki ekranda yalnızca seçtiğiniz rol için gereken adımlar gösterilir.",
            xalign=0,
            wrap=True,
        )
        choose_sub.add_css_class("dim-label")
        choose_box.append(choose_title)
        choose_box.append(choose_sub)

        role_grid = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14, homogeneous=True)
        choose_box.append(role_grid)

        # Server Role Card
        server_role_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        server_role_card.add_css_class("role-card")
        s_tag = Gtk.Label(label="SUNUCU (SERVER)", halign=Gtk.Align.START)
        s_tag.add_css_class("role-tag")
        s_title = Gtk.Label(label="Ana bilgisayar / Sunucu", xalign=0)
        s_title.add_css_class("title-3")
        s_desc = Gtk.Label(
            label="• Eşleştirme kodunu burada oluşturursunuz.\n\n"
                  "• Diğer bilgisayar (Windows/Linux) bu bilgisayara bağlanır.\n\n"
                  "• Fare sunucusunu bu taraftan başlatırsınız.",
            xalign=0,
            wrap=True,
            vexpand=True,
        )
        s_desc.add_css_class("dim-label")
        pick_server_btn = Gtk.Button(label="Sunucu olarak devam et")
        pick_server_btn.add_css_class("suggested-action")
        pick_server_btn.add_css_class("pill")
        server_role_card.append(s_tag)
        server_role_card.append(s_title)
        server_role_card.append(s_desc)
        server_role_card.append(pick_server_btn)
        role_grid.append(server_role_card)

        # Client Role Card
        client_role_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        client_role_card.add_css_class("role-card")
        c_tag = Gtk.Label(label="İSTEMCİ (CLIENT)", halign=Gtk.Align.START)
        c_tag.add_css_class("role-tag")
        c_title = Gtk.Label(label="Bağlanan bilgisayar / İstemci", xalign=0)
        c_title.add_css_class("title-3")
        c_desc = Gtk.Label(
            label="• Karşı sunucudan aldığınız eşleştirme kodunu buraya yapıştırırsınız.\n\n"
                  "• Ekran düzenini sürükleyip yerleştirirsiniz.\n\n"
                  "• İki yönlü fare paylaşımını buradan başlatırsınız.",
            xalign=0,
            wrap=True,
            vexpand=True,
        )
        c_desc.add_css_class("dim-label")
        pick_client_btn = Gtk.Button(label="İstemci olarak devam et")
        pick_client_btn.add_css_class("suggested-action")
        pick_client_btn.add_css_class("pill")
        client_role_card.append(c_tag)
        client_role_card.append(c_title)
        client_role_card.append(c_desc)
        client_role_card.append(pick_client_btn)
        role_grid.append(client_role_card)

        choose_footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        choose_displays_btn = Gtk.Button(label="Ekran ayarları…")
        choose_tip = Gtk.Label(label="İpucu: Bir bilgisayarı Sunucu, diğerini İstemci seçin.", xalign=0, hexpand=True)
        choose_tip.add_css_class("dim-label")
        choose_tip.add_css_class("caption")
        choose_footer.append(choose_displays_btn)
        choose_footer.append(choose_tip)
        choose_box.append(choose_footer)

        stack.add_named(choose_scroll, "choose")

        # ------------------------------------------------------------------
        # View 2: Sunucu · Linux (Adım 1: Ağ, Adım 2: Kod, Adım 3: Sunucu)
        # ------------------------------------------------------------------
        server_page = Adw.PreferencesPage()
        stack.add_named(server_page, "server")

        server_status_group = Adw.PreferencesGroup()
        server_page.add(server_status_group)
        server_status_row = Adw.ActionRow(
            title="Sunucu · Linux",
            subtitle=f"Adres: {saved_local or '—'}:47831 · Hedef: {saved_peer or '—'}",
        )
        server_summary_pill = Gtk.Label(label="○ Kapalı", valign=Gtk.Align.CENTER)
        server_summary_pill.add_css_class("status-pill")
        server_status_row.add_suffix(server_summary_pill)
        server_status_group.add(server_status_row)

        # Step 1: Network IPs
        net_group = Adw.PreferencesGroup(
            title="1. Ağ adresleri",
            description="İki bilgisayarın yerel IPv4 adreslerini kaydedin.",
        )
        server_page.add(net_group)
        s1_pill = Gtk.Label(label="Gerekli", valign=Gtk.Align.CENTER)
        s1_pill.add_css_class("status-pill")
        net_group.set_header_suffix(s1_pill)

        linux_address = Adw.EntryRow(title="Bu bilgisayarın yerel IPv4 adresi (örn. 192.168.1.5)")
        if saved_local:
            linux_address.set_text(saved_local)
        detect_ip_btn = Gtk.Button(label="IP bul", valign=Gtk.Align.CENTER)
        detect_ip_btn.add_css_class("flat")
        linux_address.add_suffix(detect_ip_btn)
        net_group.add(linux_address)

        windows_peer = Adw.EntryRow(title="Karşı cihazın (İstemci) IPv4 adresi (örn. 192.168.1.2)")
        if saved_peer:
            windows_peer.set_text(saved_peer)
        net_group.add(windows_peer)

        s1_btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        s1_btn_box.set_margin_top(10)
        linux_pair_button = Gtk.Button(label="Kaydet ve kodu hazırla")
        linux_pair_button.add_css_class("suggested-action")
        s1_btn_box.append(linux_pair_button)
        net_group.add(s1_btn_box)

        # Step 2: Pairing Code
        pairing_group = Adw.PreferencesGroup(
            title="2. Eşleştirme kodunu karşıya aktar",
            description="Kodu kopyalayıp karşı bilgisayardaki İstemci ekranına yapıştırın. Gizli anahtar içerir.",
        )
        server_page.add(pairing_group)
        s2_pill = Gtk.Label(label="Bekleniyor", valign=Gtk.Align.CENTER)
        s2_pill.add_css_class("status-pill")
        pairing_group.set_header_suffix(s2_pill)

        pair_actions_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        pairing_group.add(pair_actions_box)

        linux_pair_text = Gtk.TextView(
            editable=False, monospace=True, height_request=100, wrap_mode=Gtk.WrapMode.CHAR
        )
        linux_pair_text.add_css_class("pairing-view")
        pair_actions_box.append(linux_pair_text)

        pair_buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        linux_pair_copy = Gtk.Button(label="Eşleştirme kodunu kopyala")
        linux_pair_copy.add_css_class("suggested-action")
        linux_pair_copy.set_sensitive(False)
        pair_buttons.append(linux_pair_copy)
        pair_actions_box.append(pair_buttons)

        linux_pair_status = Gtk.Label(
            label="Önce Adım 1'de iki bilgisayarın IPv4 adresini kaydedin.",
            wrap=True,
            xalign=0,
        )
        linux_pair_status.add_css_class("dim-label")
        linux_pair_status.add_css_class("caption")
        pair_actions_box.append(linux_pair_status)

        # Step 3: Mouse Server Controls
        server_ctrl_group = Adw.PreferencesGroup(title="3. Fare sunucusu")
        server_page.add(server_ctrl_group)
        s3_pill = Gtk.Label(label="Bekleniyor", valign=Gtk.Align.CENTER)
        s3_pill.add_css_class("status-pill")
        server_ctrl_group.set_header_suffix(s3_pill)

        select_screens = Adw.SwitchRow(
            title="Geçiş konumu için monitör seçimine izin ver",
            subtitle="Ek ekran izni ister",
        )
        server_ctrl_group.add(select_screens)

        allow_linux_source = Adw.SwitchRow(
            title="Linux faresini karşıya göndermeye izin ver",
            subtitle="Eşleştirilmiş istemci ile çift yönlü fare geçişi",
        )
        server_ctrl_group.add(allow_linux_source)

        server_btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        server_btn_box.set_margin_top(10)
        linux_server_button = Gtk.Button(label="Sunucuyu başlat")
        linux_server_button.add_css_class("suggested-action")
        linux_server_button.set_hexpand(True)
        server_btn_box.append(linux_server_button)
        server_ctrl_group.add(server_btn_box)

        # ------------------------------------------------------------------
        # View 3: İstemci · Linux (Adım 1: Eşleştirme, Adım 2: Ekranlar, Adım 3: Paylaşım)
        # ------------------------------------------------------------------
        client_page = Adw.PreferencesPage()
        stack.add_named(client_page, "client")

        client_status_group = Adw.PreferencesGroup()
        client_page.add(client_status_group)
        client_status_row = Adw.ActionRow(
            title="İstemci · Linux",
            subtitle=f"Hedef: {saved_peer or '—'}",
        )
        client_summary_pill = Gtk.Label(label="Eşleştirme: Eksik", valign=Gtk.Align.CENTER)
        client_summary_pill.add_css_class("status-pill")
        client_status_row.add_suffix(client_summary_pill)
        client_status_group.add(client_status_row)

        # Client Step 1: Pairing code
        c_pair_group = Adw.PreferencesGroup(
            title="1. Sunucu eşleştirme kodu (pair.txt)",
            description="Karşı sunucuda oluşturulan 4 satırlık kodu buraya yapıştırıp kaydedin.",
        )
        client_page.add(c_pair_group)
        c1_pill = Gtk.Label(label="Gerekli", valign=Gtk.Align.CENTER)
        c1_pill.add_css_class("status-pill")
        c_pair_group.set_header_suffix(c1_pill)

        c_pair_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        c_pair_group.add(c_pair_box)

        client_pair_text = Gtk.TextView(
            editable=True, monospace=True, height_request=100, wrap_mode=Gtk.WrapMode.CHAR
        )
        client_pair_text.add_css_class("pairing-view")
        c_pair_box.append(client_pair_text)

        c_pair_btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        client_pair_save = Gtk.Button(label="Eşleştirme kodunu kaydet")
        client_pair_save.add_css_class("suggested-action")
        c_pair_btns.append(client_pair_save)
        c_pair_box.append(c_pair_btns)

        client_pair_status = Gtk.Label(
            label="Sunucudan aldığınız 4 satırlık eşleştirme bilgisini yapıştırın.",
            wrap=True,
            xalign=0,
        )
        client_pair_status.add_css_class("dim-label")
        client_pair_status.add_css_class("caption")
        c_pair_box.append(client_pair_status)

        # Client Step 2: Screens & Layout shortcut
        c_layout_group = Adw.PreferencesGroup(
            title="2. Ekranlar ve düzen",
            description="Uzak ekranları çekip yerel ekranlarınızla konumlarını ayarlayın.",
        )
        client_page.add(c_layout_group)
        c_layout_row = Adw.ActionRow(
            title="Ekran düzeni ve monitörler",
            subtitle="Uzak ekranları getirip sürükle-bırak ile yerleştirin",
        )
        open_displays_btn = Gtk.Button(label="Ekranları aç…", valign=Gtk.Align.CENTER)
        open_displays_btn.add_css_class("suggested-action")
        c_layout_row.add_suffix(open_displays_btn)
        c_layout_group.add(c_layout_row)

        # Client Step 3: Mouse sharing controls
        send_group = Adw.PreferencesGroup(
            title="3. Fare paylaşımı · Linux faresini karşıya gönder",
            description="Karşı cihazda paylaşım ve fare kontrol izni açık olmalı. Fare güvenlik için en geç 30 sn içinde geri döner.",
        )
        client_page.add(send_group)

        edge_choice = Gtk.ComboBoxText()
        edge_choice.set_valign(Gtk.Align.CENTER)
        for edge, label in (
            ("right", "Sağ kenar"),
            ("left", "Sol kenar"),
            ("top", "Üst kenar"),
            ("bottom", "Alt kenar"),
        ):
            edge_choice.append(edge, label)
        edge_choice.set_active_id("right")
        edge_row = Adw.ActionRow(title="Geçiş kenarı")
        edge_row.add_suffix(edge_choice)
        send_group.add(edge_row)

        capture_status_row = Adw.ActionRow(title="Durum", subtitle="Bağlı değil")
        send_group.add(capture_status_row)

        capture_btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        capture_btn_box.set_margin_top(10)
        capture_button = Gtk.Button(label="Deneysel paylaşımı başlat")
        capture_button.add_css_class("suggested-action")
        capture_button.set_hexpand(True)
        capture_btn_box.append(capture_button)
        send_group.add(capture_btn_box)

        recv_group = Adw.PreferencesGroup(
            title="Karşı farenin bu bilgisayarı kontrol etmesine izin ver"
        )
        client_page.add(recv_group)

        receive_auto = Adw.SwitchRow(
            title="Kaydedilen düzene göre kenardan geçiş yap",
            subtitle="Monitör seçimi izni ister",
        )
        receive_auto.set_active(True)
        recv_group.add(receive_auto)

        receive_status_row = Adw.ActionRow(title="Durum", subtitle="Bağlı değil")
        recv_group.add(receive_status_row)

        recv_btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        recv_btn_box.set_margin_top(10)
        receive_button = Gtk.Button(label="Karşı fareyi al")
        receive_button.add_css_class("suggested-action")
        receive_button.set_hexpand(True)
        recv_btn_box.append(receive_button)
        recv_group.add(recv_btn_box)

        info_group = Adw.PreferencesGroup()
        client_page.add(info_group)
        session = os.environ.get("XDG_SESSION_TYPE", "bilinmiyor")
        session_label = Gtk.Label(label=f"Oturum: {session}", wrap=True, xalign=0)
        session_label.add_css_class("dim-label")
        session_label.add_css_class("caption")
        info_group.add(session_label)

        # ------------------------------------------------------------------
        # View 4: Ekranlar & Düzen
        # ------------------------------------------------------------------
        displays_page = Adw.PreferencesPage()
        stack.add_named(displays_page, "displays")

        local_group = Adw.PreferencesGroup(
            title="Yerel Monitörler",
            description="Boyut ve konumlar oturumun mantıksal ekran koordinatlarıdır.",
        )
        displays_page.add(local_group)
        local_rows = []

        def local_screens():
            screens = []
            for index in range(monitors.get_n_items() if monitors else 0):
                monitor = monitors.get_item(index)
                geometry = monitor.get_geometry()
                name = monitor.get_model() or "Ekran"
                screens.append({
                    "id": f"{name} ({geometry.x},{geometry.y})",
                    "x": geometry.x,
                    "y": geometry.y,
                    "width": geometry.width,
                    "height": geometry.height,
                    "primary": False,
                })
            return screens

        def refresh_local_monitors(*_args):
            _clear_group(local_group, local_rows)
            if not monitors or monitors.get_n_items() == 0:
                row = Adw.ActionRow(title="Monitör bulunamadı.")
                local_group.add(row)
                local_rows.append(row)
                return
            for index in range(monitors.get_n_items()):
                monitor = monitors.get_item(index)
                geometry = monitor.get_geometry()
                name = monitor.get_model() or f"Ekran {index + 1}"
                row = Adw.ActionRow(
                    title=name,
                    subtitle=f"{geometry.width} × {geometry.height} · Konum: {geometry.x}, {geometry.y}",
                )
                row.add_prefix(Gtk.Image.new_from_icon_name("video-display-symbolic"))
                local_group.add(row)
                local_rows.append(row)

        if monitors:
            monitors.connect("items-changed", refresh_local_monitors)
        refresh_local_monitors()

        remote_group = Adw.PreferencesGroup(title="Eşleştirilmiş Karşı Monitörler")
        displays_page.add(remote_group)
        remote_rows = []
        remote_screens = []

        remote_status_row = Adw.ActionRow(title="Durum", subtitle="Henüz alınmadı")
        remote_group.add(remote_status_row)

        remote_btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        remote_btn_box.set_margin_top(10)
        remote_button = Gtk.Button(label="Karşı monitörleri getir")
        remote_button.add_css_class("suggested-action")
        edit_button = Gtk.Button(label="Ekran düzenini ayarla")
        edit_button.set_sensitive(False)
        remote_btn_box.append(remote_button)
        remote_btn_box.append(edit_button)
        remote_group.add(remote_btn_box)

        kde_group = Adw.PreferencesGroup(title="KDE Ekran Çözünürlüğü")
        displays_page.add(kde_group)

        output_choice = Gtk.ComboBoxText()
        output_choice.set_valign(Gtk.Align.CENTER)
        output_row = Adw.ActionRow(title="Çıkış")
        output_row.add_suffix(output_choice)
        kde_group.add(output_row)

        mode_choice = Gtk.ComboBoxText()
        mode_choice.set_valign(Gtk.Align.CENTER)
        mode_row = Adw.ActionRow(title="Çözünürlük ve yenileme hızı")
        mode_row.add_suffix(mode_choice)
        kde_group.add(mode_row)

        mode_footer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        mode_footer.set_margin_top(10)
        mode_button = Gtk.Button(label="Çözünürlüğü uygula")
        mode_status = Gtk.Label(wrap=True, xalign=0)
        mode_status.add_css_class("dim-label")
        mode_status.add_css_class("caption")
        mode_footer.append(mode_button)
        mode_footer.append(mode_status)
        kde_group.add(mode_footer)

        # ------------------------------------------------------------------
        # Refresh & View Switching
        # ------------------------------------------------------------------
        linux_server_state = {"server": None, "portal": None, "source": None}
        runtime = [None]
        receiving = {"portal": None, "receiver": None}

        def refresh_server_view():
            loc, peer = load_network()
            if loc and not linux_address.get_text().strip():
                linux_address.set_text(loc)
            if peer and not windows_peer.get_text().strip():
                windows_peer.set_text(peer)
            server_status_row.set_subtitle(f"Adres: {loc or '—'}:47831 · Hedef: {peer or '—'}")
            configured = bool(loc)
            running = linux_server_state["portal"] is not None
            _set_pill(s1_pill, "Hazır" if configured else "Gerekli", "active" if configured else "warn")
            if configured:
                try:
                    from server_identity import pairing_text
                    value = pairing_text(DATA_ROOT / "mouse-server", loc)
                    linux_pair_text.get_buffer().set_text(value)
                    linux_pair_copy.set_sensitive(True)
                    _set_pill(s2_pill, "Hazır", "active")
                    if not running:
                        linux_pair_status.set_text("Eşleştirme kodu hazır. Karşıdaki İstemci ekranına yapıştırın.")
                except Exception as exc:
                    linux_pair_text.get_buffer().set_text("")
                    linux_pair_copy.set_sensitive(False)
                    _set_pill(s2_pill, "Eksik", "warn")
                    linux_pair_status.set_text(f"Kod üretilemedi: {exc}")
            else:
                _set_pill(s2_pill, "Bekleniyor", "neutral")
                linux_pair_copy.set_sensitive(False)
            if running:
                _set_pill(server_summary_pill, "● Dinliyor", "active")
                _set_pill(s3_pill, "Açık", "active")
            else:
                _set_pill(server_summary_pill, "○ Kapalı", "neutral")
                _set_pill(s3_pill, "Başlatılabilir" if configured else "Bekleniyor", "warn" if configured else "neutral")

        def refresh_client_view():
            if PAIR_FILE.is_file():
                try:
                    raw = PAIR_FILE.read_text(encoding="utf-8")
                    norm, host, port = _parse_pairing_text(raw)
                    client_pair_text.get_buffer().set_text(norm.strip())
                    _set_pill(client_summary_pill, "Eşleştirme: Hazır", "active")
                    _set_pill(c1_pill, "Hazır", "active")
                    client_status_row.set_subtitle(f"Sunucu: {host}:{port}")
                    client_pair_status.set_text(f"Kayıtlı sunucu: {host}:{port}")
                    return
                except (OSError, ValueError):
                    pass
            _set_pill(client_summary_pill, "Eşleştirme: Eksik", "warn")
            _set_pill(c1_pill, "Gerekli", "warn")
            client_status_row.set_subtitle("Sunucu eşleştirmesi bekleniyor")

        def show_view(name):
            if name in ("choose", "server", "client"):
                last_role_view[0] = name
            stack.set_visible_child_name(name)
            if name == "choose":
                header_title.set_title("ScreenWeave")
                header_title.set_subtitle("Kurulum ve Bağlantı")
                back_button.set_visible(False)
                displays_nav_btn.set_visible(False)
            elif name == "server":
                header_title.set_title("Sunucu · Linux")
                header_title.set_subtitle("Eşleştirme ve fare sunucusu")
                back_button.set_label("← Rolü değiştir")
                back_button.set_visible(True)
                displays_nav_btn.set_visible(True)
                refresh_server_view()
            elif name == "client":
                header_title.set_title("İstemci · Linux")
                header_title.set_subtitle("Eşleştirme ve fare paylaşımı")
                back_button.set_label("← Rolü değiştir")
                back_button.set_visible(True)
                displays_nav_btn.set_visible(True)
                refresh_client_view()
            elif name == "displays":
                header_title.set_title("Ekranlar ve Düzen")
                header_title.set_subtitle("Yerel ve uzak monitörler")
                back_button.set_label("← Geri")
                back_button.set_visible(True)
                displays_nav_btn.set_visible(False)

        pick_server_btn.connect("clicked", lambda *_: (save_role("server"), show_view("server")))
        pick_client_btn.connect("clicked", lambda *_: (save_role("client"), show_view("client")))
        choose_displays_btn.connect("clicked", lambda *_: show_view("displays"))
        open_displays_btn.connect("clicked", lambda *_: show_view("displays"))
        displays_nav_btn.connect("clicked", lambda *_: show_view("displays"))

        def on_back(_btn):
            if stack.get_visible_child_name() == "displays":
                show_view(last_role_view[0])
            else:
                show_view("choose")

        back_button.connect("clicked", on_back)

        # ------------------------------------------------------------------
        # Callbacks & Runtime Logic
        # ------------------------------------------------------------------
        def on_detect_ip(_btn):
            ip = _detect_local_ipv4()
            if ip:
                linux_address.set_text(ip)
                linux_pair_status.set_text(f"Yerel IPv4 algılandı: {ip}")
            else:
                linux_pair_status.set_text("Aktif yerel IPv4 bulunamadı; elle girin.")

        detect_ip_btn.connect("clicked", on_detect_ip)

        def save_client_pairing(_btn):
            buf = client_pair_text.get_buffer()
            raw = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
            try:
                norm, host, port = _parse_pairing_text(raw)
                PAIR_FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                PAIR_FILE.write_text(norm, encoding="utf-8")
                PAIR_FILE.chmod(0o600)
                refresh_client_view()
                client_pair_status.set_text(f"Eşleştirme kaydedildi: {host}:{port}")
            except (ValueError, OSError) as exc:
                client_pair_status.set_text(f"Hata: {exc}")

        client_pair_save.connect("clicked", save_client_pairing)

        def fetch_remote(_button):
            from remote_displays import read_displays

            remote_button.set_sensitive(False)
            remote_status_row.set_subtitle("Bağlanıyor…")

            def work():
                try:
                    displays = read_displays(PAIR_FILE)
                    error = None
                except Exception as exc:
                    displays, error = [], str(exc)

                def finish():
                    nonlocal remote_screens
                    if window_closed[0]:
                        return GLib.SOURCE_REMOVE
                    _clear_group(remote_group, remote_rows)
                    for screen in displays:
                        primary = " · Ana ekran" if screen["primary"] else ""
                        row = Adw.ActionRow(
                            title=str(screen["id"]),
                            subtitle=f"{screen['width']} × {screen['height']} · Konum: {screen['x']}, {screen['y']}{primary}",
                        )
                        row.add_prefix(Gtk.Image.new_from_icon_name("video-display-symbolic"))
                        remote_group.add(row)
                        remote_rows.append(row)
                    remote_screens = displays
                    edit_button.set_sensitive(bool(displays))
                    remote_status_row.set_subtitle(
                        f"Alınamadı: {error}" if error else f"{len(displays)} ekran bulundu"
                    )
                    remote_button.set_sensitive(True)
                    return GLib.SOURCE_REMOVE

                GLib.idle_add(finish)

            threading.Thread(target=work, daemon=True).start()

        remote_button.connect("clicked", fetch_remote)

        def copy_linux_pairing(_button):
            buffer = linux_pair_text.get_buffer()
            text = buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False)
            if text and display:
                display.get_clipboard().set(text)
                linux_pair_status.set_text(
                    "Eşleştirme bilgileri panoya kopyalandı. Karşı cihazdaki İstemci ekranına yapıştırın."
                )

        linux_pair_copy.connect("clicked", copy_linux_pairing)

        def make_linux_pairing(_button):
            try:
                from server_identity import pairing_text

                directory = DATA_ROOT / "mouse-server"
                local_ip = str(ipaddress.IPv4Address(linux_address.get_text().strip()))
                peer_raw = windows_peer.get_text().strip()
                peer_ip = str(ipaddress.IPv4Address(peer_raw)) if peer_raw else ""
                if local_ip == "0.0.0.0" or peer_ip == "0.0.0.0":
                    raise ValueError("0.0.0.0 kullanılamaz.")
                value = pairing_text(directory, local_ip)
                save_network(local_ip, peer_ip)
                linux_pair_text.get_buffer().set_text(value)
                linux_pair_copy.set_sensitive(True)
                refresh_server_view()
                linux_pair_status.set_text(
                    "Eşleştirme kodu hazırlandı. Kopyalayıp karşıdaki İstemci ekranına yapıştırın."
                )
            except Exception as error:
                linux_pair_text.get_buffer().set_text("")
                linux_pair_copy.set_sensitive(False)
                linux_pair_status.set_text("Eşleştirme oluşturulamadı: " + str(error))

        linux_pair_button.connect("clicked", make_linux_pairing)

        if monitors:
            def update_server_displays(*_args):
                if linux_server_state["server"] is not None:
                    linux_server_state["server"].update_displays(local_screens())

            monitor_handlers = []

            def reconnect_monitors(*_args):
                for monitor, handler in monitor_handlers:
                    monitor.disconnect(handler)
                monitor_handlers.clear()
                for index in range(monitors.get_n_items()):
                    monitor = monitors.get_item(index)
                    monitor_handlers.append(
                        (monitor, monitor.connect("notify", update_server_displays))
                    )
                update_server_displays()

            monitors.connect("items-changed", reconnect_monitors)
            reconnect_monitors()

        def stop_linux_server(message="Linux fare sunucusu kapalı."):
            source, linux_server_state["source"] = linux_server_state["source"], None
            server, linux_server_state["server"] = linux_server_state["server"], None
            portal, linux_server_state["portal"] = linux_server_state["portal"], None
            if source:
                source.close()
            if server:
                server.stop()
            if portal:
                portal.close()
            linux_server_button.set_label("Sunucuyu başlat")
            linux_server_button.remove_css_class("destructive-action")
            linux_server_button.add_css_class("suggested-action")
            allow_linux_source.set_sensitive(True)
            select_screens.set_sensitive(True)
            linux_address.set_sensitive(True)
            windows_peer.set_sensitive(True)
            edge_choice.set_sensitive(True)
            refresh_server_view()
            linux_pair_status.set_text(message)

        def toggle_linux_server(_button):
            if linux_server_state["portal"] is not None:
                stop_linux_server()
                return
            if runtime[0] is not None or receiving["portal"] is not None:
                linux_pair_status.set_text("Önce diğer fare paylaşımını durdurun.")
                return
            try:
                import dbus
                from dbus.mainloop.glib import DBusGMainLoop
                from portal_session import PortalSession
                from mouse_server import MouseServer

                address = str(ipaddress.IPv4Address(linux_address.get_text().strip()))
                peer_raw = windows_peer.get_text().strip()
                if not peer_raw:
                    raise ValueError("Karşı cihazın (İstemci) IPv4 adresini girin")
                peer = str(ipaddress.IPv4Address(peer_raw))
                if address == "0.0.0.0" or peer == "0.0.0.0":
                    raise ValueError("Belirli IPv4 adresleri girin")
                save_network(address, peer)
                DBusGMainLoop(set_as_default=True)
                permit_source = allow_linux_source.get_active()
                selected_edge = edge_choice.get_active_id()

                def status(message):
                    server = linux_server_state["server"]
                    if server is not None and server.stop_event.is_set():
                        stop_linux_server(message)
                        return False
                    linux_pair_status.set_text(message)
                    return False

                def on_ready(pointer):
                    try:
                        def capture_source(stream, screens):
                            from layout_config import load, validate
                            from capture_runtime import CaptureRuntime, validate_remote_topology
                            from mouse_client import MouseClient

                            layout = load(LAYOUT_PATH)
                            if isinstance(screens, dict) and type(screens.get("version")) is int and screens["version"] == 1:
                                entries = validate(screens.get("displays"))
                                remote_live = [
                                    {
                                        "id": item["id"],
                                        "x": item["native_x"],
                                        "y": item["native_y"],
                                        "width": item["width"],
                                        "height": item["height"],
                                    }
                                    for item in entries
                                    if item["device"] == "windows"
                                ]
                            elif isinstance(screens, list):
                                remote_live = screens
                            else:
                                raise ValueError("Karşı ekran listesi geçersiz")
                            validate_remote_topology(layout, remote_live)
                            server = linux_server_state["server"]
                            if server is None:
                                raise RuntimeError("Linux sunucusu kapalı")
                            expected = sorted((s["id"], s["x"], s["y"], s["width"], s["height"]) for s in server.get_displays())
                            saved = sorted((s["id"], s["native_x"], s["native_y"], s["width"], s["height"])
                                           for s in layout if s["device"] == "linux")
                            if not expected or expected != saved:
                                raise ValueError("Linux ekranları değişti; düzeni yeniden kaydedin")
                            stream.sendall(b"\x04")
                            client = MouseClient(stream)

                            def begin_source():
                                if linux_server_state["server"] is None:
                                    client.close()
                                    return GLib.SOURCE_REMOVE
                                try:
                                    def report(message):
                                        linux_pair_status.set_text(message)
                                        source = linux_server_state["source"]
                                        if source is not None and source.closed:
                                            linux_server_state["source"] = None

                                    source = CaptureRuntime(
                                        None,
                                        selected_edge,
                                        report,
                                        layout,
                                        connected_client=client,
                                        verify_remote=False,
                                    )
                                    linux_server_state["source"] = source
                                    source.start()
                                except Exception as error:
                                    linux_server_state["source"] = None
                                    client.close()
                                    linux_pair_status.set_text("Fare yakalama başlatılamadı: " + str(error))
                                return GLib.SOURCE_REMOVE

                            GLib.idle_add(begin_source)
                            try:
                                client.stop.wait(330)
                            finally:
                                client.close()

                        server = MouseServer(
                            DATA_ROOT / "mouse-server",
                            address,
                            peer,
                            pointer,
                            GLib.idle_add,
                            status,
                            displays=local_screens(),
                            capture_source=capture_source if permit_source else None,
                        )
                        server.start()
                        linux_server_state["server"] = server
                        refresh_server_view()
                        linux_pair_status.set_text(f"Sunucu dinliyor: {address}:{server.port}")
                    except Exception as error:
                        stop_linux_server("Başlatılamadı: " + str(error))

                portal = PortalSession(
                    dbus.SessionBus(),
                    on_ready,
                    lambda error: stop_linux_server("İzin alınamadı: " + error),
                    lambda: stop_linux_server("Masaüstü izni kapattı."),
                    select_screens=select_screens.get_active(),
                )
                linux_server_state["portal"] = portal
                linux_server_button.set_label("Sunucuyu durdur")
                linux_server_button.remove_css_class("suggested-action")
                linux_server_button.add_css_class("destructive-action")
                allow_linux_source.set_sensitive(False)
                select_screens.set_sensitive(False)
                linux_address.set_sensitive(False)
                windows_peer.set_sensitive(False)
                edge_choice.set_sensitive(False)
                _set_pill(server_summary_pill, "Başlatılıyor…", "warn")
                linux_pair_status.set_text("Masaüstü fare kontrol izni bekleniyor…")
                portal.start()
            except Exception as error:
                stop_linux_server("Başlatılamadı: " + str(error))

        linux_server_button.connect("clicked", toggle_linux_server)

        def open_editor(_button):
            from layout_editor import open_editor as show_layout_editor

            try:
                local = local_screens()
                show_layout_editor(
                    window,
                    local,
                    remote_screens,
                    LAYOUT_PATH,
                    lambda entries: remote_status_row.set_subtitle(
                        f"Düzen kaydedildi ({len(entries)} ekran)"
                    ),
                )
            except Exception as error:
                remote_status_row.set_subtitle(f"Düzenleyici açılamadı: {error}")

        edit_button.connect("clicked", open_editor)

        # KDE outputs & mode state
        kde_outputs = []

        def mode_label(mode):
            size = mode.get("size", mode)
            rate = mode.get("refreshRate", "")
            rate_text = f"{rate:g}" if isinstance(rate, float) else str(rate)
            return f"{size['width']}×{size['height']} @ {rate_text} Hz"

        def load_modes(*_args):
            mode_choice.remove_all()
            index = output_choice.get_active()
            if index < 0 or index >= len(kde_outputs):
                mode_button.set_sensitive(False)
                return
            output = kde_outputs[index]
            for mode in output["modes"]:
                mode_choice.append(str(mode["id"]), mode_label(mode))
            if output.get("currentModeId") is not None:
                mode_choice.set_active_id(str(output["currentModeId"]))
            mode_button.set_sensitive(mode_choice.get_active_id() is not None)

        def load_kde_outputs():
            try:
                kde_outputs[:] = kde_displays.read_outputs()
            except Exception as error:
                mode_button.set_sensitive(False)
                mode_status.set_text(f"KDE ekranları okunamadı: {error}")
                return
            output_choice.remove_all()
            if not kde_outputs:
                mode_button.set_sensitive(False)
                mode_status.set_text("Etkin KDE ekranı bulunamadı.")
                return
            for output in kde_outputs:
                output_choice.append_text(output.get("name", str(output["id"])))
            output_choice.set_active(0)
            load_modes()

        def apply_mode(_button):
            index = output_choice.get_active()
            mode_id = mode_choice.get_active_id()
            if index < 0 or mode_id is None:
                return
            output = kde_outputs[index]
            mode_button.set_sensitive(False)
            mode_status.set_text("Çözünürlük uygulanıyor…")
            try:
                kde_displays.set_mode(output["id"], mode_id)
                mode_status.set_text(f"Uygulandı: {output.get('name')} -> {mode_choice.get_active_text()}")
                load_kde_outputs()
            except Exception as error:
                mode_status.set_text(f"Uygulanamadı: {error}")
                mode_button.set_sensitive(True)

        output_choice.connect("changed", load_modes)
        mode_choice.connect(
            "changed",
            lambda choice: mode_button.set_sensitive(choice.get_active_id() is not None),
        )
        mode_button.connect("clicked", apply_mode)
        load_kde_outputs()

        def stop_capture(message="Bağlı değil"):
            if runtime[0] is not None:
                runtime[0].close()
                runtime[0] = None
            capture_button.set_label("Deneysel paylaşımı başlat")
            capture_button.remove_css_class("destructive-action")
            capture_button.add_css_class("suggested-action")
            edge_choice.set_sensitive(True)
            capture_status_row.set_subtitle(message)

        def toggle_capture(_button):
            if runtime[0] is not None:
                stop_capture()
                return
            if linux_server_state["portal"] is not None or receiving["portal"] is not None:
                capture_status_row.set_subtitle("Önce diğer fare paylaşımını durdurun.")
                return
            try:
                from capture_runtime import CaptureRuntime
                from layout_config import default_layout, load_or_default
                from remote_displays import read_displays

                selected_edge = edge_choice.get_active_id()
                local = local_screens()
                displays = remote_screens or read_displays(PAIR_FILE)
                try:
                    layout = load_or_default(LAYOUT_PATH, local, displays)
                except ValueError:
                    layout = default_layout(local, displays)

                def on_status(message):
                    capture_status_row.set_subtitle(message)
                    if runtime[0] is not None and runtime[0].closed:
                        stop_capture(message)

                capture = CaptureRuntime(
                    PAIR_FILE,
                    selected_edge,
                    on_status,
                    layout,
                )
                capture.start()
                runtime[0] = capture
                capture_button.set_label("Deneysel paylaşımı durdur")
                capture_button.remove_css_class("suggested-action")
                capture_button.add_css_class("destructive-action")
                edge_choice.set_sensitive(False)
                capture_status_row.set_subtitle("Masaüstü fare yakalama izni bekleniyor…")
            except Exception as error:
                stop_capture(f"Başlatılamadı: {error}")

        capture_button.connect("clicked", toggle_capture)

        def stop_receiving(message="Bağlı değil"):
            receiver, receiving["receiver"] = receiving["receiver"], None
            portal, receiving["portal"] = receiving["portal"], None
            if receiver is not None:
                receiver.close()
            if portal is not None:
                portal.close()
            receive_button.set_label("Karşı fareyi al")
            receive_button.remove_css_class("destructive-action")
            receive_button.add_css_class("suggested-action")
            receive_auto.set_sensitive(True)
            receive_status_row.set_subtitle(message)

        def toggle_receiving(_button):
            if receiving["portal"] is not None:
                stop_receiving()
                return
            if runtime[0] is not None or linux_server_state["portal"] is not None:
                receive_status_row.set_subtitle("Önce diğer fare paylaşımını durdurun.")
                return
            try:
                import dbus
                from dbus.mainloop.glib import DBusGMainLoop
                from capture_receiver import CaptureReceiver
                from portal_session import PortalSession

                DBusGMainLoop(set_as_default=True)
                use_layout = receive_auto.get_active()
                layout = None
                if use_layout:
                    from layout_config import load_or_default

                    def require_remote():
                        raise FileNotFoundError("Önce ekran düzenini kaydedin.")

                    layout = load_or_default(LAYOUT_PATH, local_screens, require_remote)
                    expected = {
                        (item["x"], item["y"], item["width"], item["height"])
                        for item in local_screens()
                    }
                    saved = {
                        (item["native_x"], item["native_y"], item["width"], item["height"])
                        for item in layout
                        if item["device"] == "linux"
                    }
                    if not expected or expected != saved:
                        raise ValueError("Linux ekranları değişti; ekran düzenini yeniden kaydedin.")

                def on_ready(pointer):
                    if layout is not None:
                        selected = {
                            (x, y, width, height)
                            for _id, x, y, width, height in pointer.streams
                        }
                        expected = {
                            (item["x"], item["y"], item["width"], item["height"])
                            for item in local_screens()
                        }
                        if not expected or not expected.issubset(selected):
                            raise ValueError("Portalda bütün yerel monitörleri seçin.")
                    receiver = CaptureReceiver(
                        PAIR_FILE,
                        pointer,
                        GLib.idle_add,
                        lambda error: stop_receiving(error or "Fare oturumu sona erdi."),
                        layout,
                        on_status=lambda message: receive_status_row.set_subtitle(message),
                        auto_reconnect=True,
                    )
                    receiving["receiver"] = receiver
                    receive_status_row.set_subtitle(
                        "Karşı fareye bağlanılıyor; geçiş beklemesi süresiz."
                    )
                    receiver.start()

                portal = PortalSession(
                    dbus.SessionBus(),
                    on_ready,
                    lambda error: stop_receiving("İzin alınamadı: " + error),
                    lambda: stop_receiving("Masaüstü izni kapattı."),
                    select_screens=use_layout,
                    persist_mode=2,
                    restore_token=_load_portal_token(),
                    on_restore_token=_save_portal_token,
                )
                receiving["portal"] = portal
                receive_button.set_label("Fare alımını durdur")
                receive_button.remove_css_class("suggested-action")
                receive_button.add_css_class("destructive-action")
                receive_auto.set_sensitive(False)
                receive_status_row.set_subtitle("Masaüstü fare kontrol izni bekleniyor…")
                portal.start()
            except Exception as error:
                stop_receiving("Başlatılamadı: " + str(error))

        receive_button.connect("clicked", toggle_receiving)

        def shutdown_and_quit(*_args):
            window_closed[0] = True
            if runtime[0] is not None:
                runtime[0].close()
                runtime[0] = None
            stop_receiving()
            stop_linux_server()
            self.quit()
            return False

        def show_window(*_args):
            window.set_visible(True)
            window.present()
            return True

        def closing(*_args):
            window.set_visible(False)
            return True

        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, show_window)
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, shutdown_and_quit)

        start_view = self.initial_page or load_role() or "choose"
        show_view(start_view)
        window.connect("close-request", closing)
        window.present()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ScreenWeave GTK4 arayüzü")
    parser.add_argument("--page", choices=("choose", "server", "client", "displays"), default=None)
    parsed, remaining = parser.parse_known_args()
    Application(initial_page=parsed.page).run([sys.argv[0], *remaining])
