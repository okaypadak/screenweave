#!/usr/bin/env python3
"""GTK 4 display information and mouse sharing interface."""
import json
import os
import subprocess
import threading
from pathlib import Path
import gi
import kde_displays

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Gtk


class Application(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="work.screenweave.MouseSharing")

    def do_activate(self):
        window = Gtk.ApplicationWindow(application=self, title="ScreenWeave - Sunucu ve İstemci")
        window.set_default_size(600, 720)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        box.set_margin_top(24)
        box.set_margin_bottom(24)
        box.set_margin_start(24)
        box.set_margin_end(24)
        scroll = Gtk.ScrolledWindow()
        scroll.set_child(box)
        window.set_child(scroll)

        summary_heading = Gtk.Label(label="Sunucu ve İstemci Durumu", xalign=0)
        summary_heading.add_css_class("title-2")
        box.append(summary_heading)
        summary_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12, homogeneous=True)
        box.append(summary_box)

        server_frame = Gtk.Frame(label="Sunucu (Bu bilgisayar · Linux)")
        server_info_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        server_info_box.set_margin_top(8)
        server_info_box.set_margin_bottom(8)
        server_info_box.set_margin_start(10)
        server_info_box.set_margin_end(10)
        server_summary_status = Gtk.Label(label="Durum: Kapalı", xalign=0, wrap=True)
        server_summary_addr = Gtk.Label(label="Adres: — : 47831", xalign=0, wrap=True)
        server_info_box.append(server_summary_status)
        server_info_box.append(server_summary_addr)
        server_frame.set_child(server_info_box)
        summary_box.append(server_frame)

        client_frame = Gtk.Frame(label="İstemci (Karşı bilgisayar · Windows)")
        client_info_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        client_info_box.set_margin_top(8)
        client_info_box.set_margin_bottom(8)
        client_info_box.set_margin_start(10)
        client_info_box.set_margin_end(10)
        pair_file = Path.home() / ".local/share/ekran-karart/pair.txt"
        client_summary_status = Gtk.Label(
            label="Eşleştirme: Hazır" if pair_file.is_file() else "Eşleştirme: Eksik",
            xalign=0, wrap=True,
        )
        client_summary_addr = Gtk.Label(label="Hedef: —", xalign=0, wrap=True)
        client_info_box.append(client_summary_status)
        client_info_box.append(client_summary_addr)
        client_frame.set_child(client_info_box)
        summary_box.append(client_frame)
        box.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

        heading = Gtk.Label(label="Yerel monitörler", xalign=0)
        heading.add_css_class("title-2")
        box.append(heading)
        monitors_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.append(monitors_box)
        display = Gdk.Display.get_default()
        monitors = display.get_monitors() if display else None

        def local_screens():
            screens = []
            for index in range(monitors.get_n_items() if monitors else 0):
                monitor = monitors.get_item(index)
                geometry = monitor.get_geometry()
                name = monitor.get_model() or "Ekran"
                screens.append({"id": "{} ({},{})".format(name, geometry.x, geometry.y),
                                "x": geometry.x, "y": geometry.y,
                                "width": geometry.width, "height": geometry.height,
                                "primary": False})
            return screens

        def refresh(*_args):
            child = monitors_box.get_first_child()
            while child:
                next_child = child.get_next_sibling()
                monitors_box.remove(child)
                child = next_child
            if not monitors or monitors.get_n_items() == 0:
                monitors_box.append(Gtk.Label(label="Monitör bulunamadı.", xalign=0))
                return
            for index in range(monitors.get_n_items()):
                monitor = monitors.get_item(index)
                geometry = monitor.get_geometry()
                name = monitor.get_model() or "Ekran " + str(index + 1)
                label = "{} — {} × {} · {}, {}".format(
                    name, geometry.width, geometry.height, geometry.x, geometry.y)
                monitors_box.append(Gtk.Label(label=label, xalign=0))

        if monitors:
            monitors.connect("items-changed", refresh)
        refresh()
        box.append(Gtk.Label(label="Boyut ve konumlar oturumun mantıksal ekran koordinatlarıdır.", wrap=True, xalign=0))
        remote_heading = Gtk.Label(label="Eşleştirilmiş Windows monitörleri", xalign=0)
        remote_heading.add_css_class("title-2")
        box.append(remote_heading)
        remote_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.append(remote_box)
        remote_status = Gtk.Label(label="Henüz alınmadı", wrap=True, xalign=0)
        box.append(remote_status)
        remote_button = Gtk.Button(label="Windows monitörlerini getir")
        box.append(remote_button)
        window_closed = [False]
        remote_screens = []
        layout_path = Path.home() / ".local/share/ekran-karart/display-layout.json"
        edit_button = Gtk.Button(label="Ekran düzenini ayarla")
        edit_button.set_sensitive(False)
        box.append(edit_button)

        def fetch_remote(_button):
            from remote_displays import read_displays
            remote_button.set_sensitive(False)
            remote_status.set_text("Bağlanıyor…")

            def work():
                try:
                    displays = read_displays(Path.home() / ".local/share/ekran-karart/pair.txt")
                    error = None
                except Exception as exc:
                    displays, error = [], str(exc)

                def finish():
                    nonlocal remote_screens
                    if window_closed[0]:
                        return GLib.SOURCE_REMOVE
                    child = remote_box.get_first_child()
                    while child:
                        next_child = child.get_next_sibling()
                        remote_box.remove(child)
                        child = next_child
                    for screen in displays:
                        text = "{} — {} × {} · {}, {}{}".format(
                            screen["id"], screen["width"], screen["height"],
                            screen["x"], screen["y"], " · Ana ekran" if screen["primary"] else "")
                        remote_box.append(Gtk.Label(label=text, xalign=0))
                    remote_screens = displays
                    edit_button.set_sensitive(bool(displays))
                    remote_status.set_text("Alınamadı: " + error if error else
                                           ("{} ekran bulundu".format(len(displays))))
                    remote_button.set_sensitive(True)
                    return GLib.SOURCE_REMOVE
                GLib.idle_add(finish)

            threading.Thread(target=work, daemon=True).start()

        remote_button.connect("clicked", fetch_remote)

        network_file = Path.home() / ".local/share/ekran-karart/mouse-server/network.json"

        def load_network():
            try:
                data = json.loads(network_file.read_text(encoding="utf-8"))
                return str(data.get("local", "")), str(data.get("peer", ""))
            except (OSError, ValueError):
                return "", ""

        def save_network(local_ip, peer_ip):
            try:
                network_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                network_file.write_text(
                    json.dumps({"local": local_ip, "peer": peer_ip}, ensure_ascii=False),
                    encoding="utf-8",
                )
                network_file.chmod(0o600)
            except OSError:
                pass

        saved_local, saved_peer = load_network()
        server_summary_addr.set_text("Adres: {}:47831".format(saved_local or "—"))
        client_summary_addr.set_text("Hedef: {}".format(saved_peer or "—"))
        server_section_heading = Gtk.Label(label="Linux sunucu eşleştirmesi", xalign=0)
        server_section_heading.add_css_class("title-2")
        box.append(server_section_heading)
        box.append(Gtk.Label(label="Linux'un yerel IPv4 adresini girerek Windows'a aktarılacak eşleştirme bilgilerini oluşturun. Bu işlem sunucuyu başlatmaz.", wrap=True, xalign=0))
        linux_address = Gtk.Entry(placeholder_text="Örnek: 192.168.1.3")
        if saved_local:
            linux_address.set_text(saved_local)
        box.append(linux_address)
        pair_buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        linux_pair_button = Gtk.Button(label="Linux eşleştirme bilgilerini oluştur")
        linux_pair_copy = Gtk.Button(label="Panoya kopyala")
        linux_pair_copy.set_sensitive(False)
        pair_buttons.append(linux_pair_button)
        pair_buttons.append(linux_pair_copy)
        box.append(pair_buttons)
        linux_pair_text = Gtk.TextView(editable=False, monospace=True, height_request=105)
        box.append(linux_pair_text)
        linux_pair_status = Gtk.Label(label="Bilgiler gizli anahtar içerir; yalnızca eşleştireceğiniz cihaza aktarın.", wrap=True, xalign=0)
        box.append(linux_pair_status)

        def copy_linux_pairing(_button):
            buffer = linux_pair_text.get_buffer()
            text = buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False)
            if text and display:
                display.get_clipboard().set(text)
                linux_pair_status.set_text("Eşleştirme bilgileri panoya kopyalandı. Windows'taki Linux eşleştirme penceresine yapıştırın.")

        linux_pair_copy.connect("clicked", copy_linux_pairing)

        def make_linux_pairing(_button):
            try:
                from server_identity import pairing_text
                directory = Path.home() / ".local/share/ekran-karart/mouse-server"
                local_ip = linux_address.get_text().strip()
                peer_ip = windows_peer.get_text().strip()
                value = pairing_text(directory, local_ip)
                save_network(local_ip, peer_ip)
                server_summary_addr.set_text("Adres: {}:47831".format(local_ip or "—"))
                client_summary_addr.set_text("Hedef: {}".format(peer_ip or "—"))
                linux_pair_text.get_buffer().set_text(value)
                linux_pair_copy.set_sensitive(True)
                linux_pair_status.set_text("Bilgileri Windows'taki Linux eşleştirme penceresine aktarın. Sunucu henüz başlatılmadı.")
            except Exception as error:
                linux_pair_text.get_buffer().set_text("")
                linux_pair_copy.set_sensitive(False)
                linux_pair_status.set_text("Eşleştirme oluşturulamadı: " + str(error))

        linux_pair_button.connect("clicked", make_linux_pairing)
        windows_peer = Gtk.Entry(placeholder_text="Windows IPv4 adresi")
        if saved_peer:
            windows_peer.set_text(saved_peer)
        box.append(windows_peer)
        select_screens = Gtk.CheckButton(label="Geçiş konumu için monitör seçimine izin ver (ek ekran izni ister)")
        box.append(select_screens)
        allow_linux_source = Gtk.CheckButton(label="Eşleştirilmiş Windows'a Linux faresini göndermeye izin ver")
        box.append(allow_linux_source)
        linux_server_button = Gtk.Button(label="Linux fare sunucusunu başlat")
        box.append(linux_server_button)
        linux_server_state = {"server": None, "portal": None, "source": None}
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
                    monitor_handlers.append((monitor, monitor.connect("notify", update_server_displays)))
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
            linux_server_button.set_label("Linux fare sunucusunu başlat")
            allow_linux_source.set_sensitive(True)
            select_screens.set_sensitive(True)
            linux_address.set_sensitive(True)
            windows_peer.set_sensitive(True)
            edge_choice.set_sensitive(True)
            server_summary_status.set_text("Durum: Kapalı")
            linux_pair_status.set_text(message)

        def toggle_linux_server(_button):
            if linux_server_state["portal"] is not None:
                stop_linux_server()
                return
            if runtime[0] is not None or receiving["portal"] is not None:
                linux_pair_status.set_text("Önce diğer fare paylaşımını durdurun.")
                return
            try:
                import ipaddress
                import dbus
                from dbus.mainloop.glib import DBusGMainLoop
                from portal_session import PortalSession
                from mouse_server import MouseServer
                address = str(ipaddress.IPv4Address(linux_address.get_text().strip()))
                peer = str(ipaddress.IPv4Address(windows_peer.get_text().strip()))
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
                            from layout_config import load
                            from capture_runtime import CaptureRuntime, validate_remote_topology
                            from mouse_client import MouseClient
                            layout = load(layout_path)
                            if not isinstance(screens, list):
                                raise ValueError("Windows ekran listesi geçersiz")
                            validate_remote_topology(layout, screens)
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
                                    source = CaptureRuntime(None, selected_edge, report, layout,
                                                            connected_client=client, verify_remote=False)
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

                        server = MouseServer(Path.home() / ".local/share/ekran-karart/mouse-server",
                                             address, peer, pointer, GLib.idle_add, status,
                                             displays=local_screens(),
                                             capture_source=capture_source if permit_source else None)
                        server.start()
                        linux_server_state["server"] = server
                        server_summary_status.set_text("Durum: Dinliyor")
                        server_summary_addr.set_text("Adres: {}:47831".format(address))
                        client_summary_addr.set_text("Hedef: {}".format(peer))
                        status("Linux fare sunucusu dinliyor: " + address + ":47831")
                    except Exception as error:
                        stop_linux_server("Sunucu başlatılamadı: " + str(error))

                portal = PortalSession(dbus.SessionBus(), on_ready,
                                       lambda error: stop_linux_server("İzin alınamadı: " + error),
                                       lambda: stop_linux_server("Masaüstü izni kapattı."),
                                       select_screens=select_screens.get_active())
                linux_server_state["portal"] = portal
                linux_server_button.set_label("Linux fare sunucusunu durdur")
                allow_linux_source.set_sensitive(False)
                select_screens.set_sensitive(False)
                linux_address.set_sensitive(False)
                windows_peer.set_sensitive(False)
                edge_choice.set_sensitive(False)
                server_summary_status.set_text("Durum: İzin bekleniyor…")
                linux_pair_status.set_text("Masaüstü fare kontrol izni bekleniyor…")
                portal.start()
            except Exception as error:
                stop_linux_server("Sunucu başlatılamadı: " + str(error))

        linux_server_button.connect("clicked", toggle_linux_server)

        def edit_layout(_button):
            try:
                from layout_editor import open_editor
                open_editor(window, local_screens(), remote_screens, layout_path,
                            lambda _entries: remote_status.set_text("Ekran düzeni kaydedildi."))
            except (OSError, ValueError) as error:
                remote_status.set_text("Düzen açılamadı: " + str(error))

        edit_button.connect("clicked", edit_layout)
        box.append(Gtk.Label(label="KDE ekran çözünürlüğü", xalign=0))
        output_choice = Gtk.ComboBoxText()
        mode_choice = Gtk.ComboBoxText()
        mode_button = Gtk.Button(label="Çözünürlüğü uygula")
        box.append(output_choice)
        box.append(mode_choice)
        box.append(mode_button)
        mode_status = Gtk.Label(wrap=True, xalign=0)
        box.append(mode_status)
        outputs = []

        def show_modes(_choice):
            mode_choice.remove_all()
            index = output_choice.get_active()
            if index < 0 or index >= len(outputs):
                mode_button.set_sensitive(False)
                return
            output = outputs[index]
            for mode in output.get("modes", []):
                mode_choice.append(str(mode["id"]), mode.get("name", str(mode["id"])))
            mode_choice.set_active_id(str(output.get("currentModeId", "")))
            mode_button.set_sensitive(mode_choice.get_active_id() is not None)

        def load_outputs():
            nonlocal outputs
            output_choice.remove_all()
            try:
                outputs = kde_displays.read_outputs()
                for output in outputs:
                    output_choice.append_text(output.get("name", str(output["id"])))
                if outputs:
                    output_choice.set_active(0)
                else:
                    mode_status.set_text("Etkin KDE ekranı bulunamadı.")
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                outputs = []
                mode_status.set_text("KDE ekran ayarlarına ulaşılamadı: " + str(error))
            mode_button.set_sensitive(bool(outputs) and mode_choice.get_active_id() is not None)

        output_choice.connect("changed", show_modes)
        mode_choice.connect("changed", lambda choice: mode_button.set_sensitive(choice.get_active_id() is not None))

        def change_mode(_button):
            index = output_choice.get_active()
            if index < 0 or index >= len(outputs) or mode_choice.get_active_id() is None:
                return
            output = outputs[index]
            old_mode, new_mode = str(output.get("currentModeId", "")), mode_choice.get_active_id()
            if old_mode == new_mode:
                return
            try:
                kde_displays.set_mode(output["id"], new_mode)
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                mode_status.set_text("Çözünürlük değiştirilemedi: " + str(error))
                return
            dialog = Gtk.MessageDialog(transient_for=window, modal=True,
                                       message_type=Gtk.MessageType.QUESTION,
                                       buttons=Gtk.ButtonsType.YES_NO,
                                       text="Yeni ekran ayarlarını korumak istiyor musunuz?")
            dialog.format_secondary_text("15 saniye içinde onaylanmazsa önceki ayara dönülür.")
            state = {"done": False}

            def finish(_dialog, response):
                if state["done"]:
                    return
                state["done"] = True
                if response != Gtk.ResponseType.YES:
                    try:
                        kde_displays.set_mode(output["id"], old_mode)
                    except (OSError, ValueError, subprocess.SubprocessError) as error:
                        mode_status.set_text("Önceki ayar geri yüklenemedi: " + str(error))
                dialog.destroy()
                load_outputs()

            def timeout():
                if not state["done"]:
                    finish(dialog, Gtk.ResponseType.NO)
                return GLib.SOURCE_REMOVE

            dialog.connect("response", finish)
            GLib.timeout_add_seconds(15, timeout)
            dialog.present()

        mode_button.connect("clicked", change_mode)
        load_outputs()
        box.append(Gtk.Label(label="Deneysel: Linux faresini Windows'a gönder", xalign=0))
        box.append(Gtk.Label(label="Windows'ta KDE paylaşımı ve fare kontrol izni açık olmalı. Fare, güvenlik için en geç 30 saniyede geri verilir.", wrap=True, xalign=0))
        edge_choice = Gtk.ComboBoxText()
        for edge, label in (("right", "Sağ kenar"), ("left", "Sol kenar"),
                            ("top", "Üst kenar"), ("bottom", "Alt kenar")):
            edge_choice.append(edge, label)
        edge_choice.set_active_id("right")
        box.append(edge_choice)
        capture_status = Gtk.Label(label="Bağlı değil", wrap=True, xalign=0)
        box.append(capture_status)
        capture_button = Gtk.Button(label="Deneysel paylaşımı başlat")
        box.append(capture_button)
        runtime = [None]

        def capture_message(message):
            capture_status.set_text(message)
            if runtime[0] is not None and runtime[0].closed:
                runtime[0] = None
                capture_button.set_label("Deneysel paylaşımı başlat")
                edge_choice.set_sensitive(True)
                edit_button.set_sensitive(bool(remote_screens))
                remote_button.set_sensitive(True)

        def toggle_capture(_button):
            if runtime[0] is not None:
                runtime[0].close()
                runtime[0] = None
                capture_button.set_label("Deneysel paylaşımı başlat")
                edge_choice.set_sensitive(True)
                edit_button.set_sensitive(bool(remote_screens))
                remote_button.set_sensitive(True)
                capture_status.set_text("Bağlı değil")
                return
            if receiving["portal"] is not None or linux_server_state["portal"] is not None:
                capture_status.set_text("Önce diğer fare oturumunu durdurun.")
                return
            try:
                from capture_runtime import CaptureRuntime
                from layout_config import load, default_layout
                from layout_editor import topology
                layout = load(layout_path)
                if not remote_screens or topology(layout) != topology(default_layout(local_screens(), remote_screens)):
                    raise ValueError("Güncel monitörleri getirip ekran düzenini kaydedin.")
                capture = CaptureRuntime(Path.home() / ".local/share/ekran-karart/pair.txt",
                                         edge_choice.get_active_id(), capture_message, layout)
                capture.start()
                runtime[0] = capture
                edge_choice.set_sensitive(False)
                edit_button.set_sensitive(False)
                remote_button.set_sensitive(False)
                capture_button.set_label("Paylaşımı durdur")
            except Exception as error:
                capture_status.set_text("Başlatılamadı: " + str(error))

        def closing(*_args):
            window_closed[0] = True
            if runtime[0] is not None:
                runtime[0].close()
                runtime[0] = None
            return False

        capture_button.connect("clicked", toggle_capture)
        box.append(Gtk.Label(label="Deneysel: Windows faresini bu bilgisayarda kullan", xalign=0))
        receive_auto = Gtk.CheckButton(label="Kaydedilen düzene göre kenardan geçiş yap (monitör seçimi izni ister)")
        receive_auto.set_active(True)
        box.append(receive_auto)
        receive_status = Gtk.Label(label="Bağlı değil", wrap=True, xalign=0)
        box.append(receive_status)
        receive_button = Gtk.Button(label="Windows faresini al")
        box.append(receive_button)
        receiving = {"portal": None, "receiver": None}

        def stop_receiving(message="Bağlı değil"):
            receiver, receiving["receiver"] = receiving["receiver"], None
            portal, receiving["portal"] = receiving["portal"], None
            if receiver:
                try:
                    receiver.close()
                except Exception:
                    pass
            if portal:
                portal.close()
            receive_button.set_label("Windows faresini al")
            receive_auto.set_sensitive(True)
            receive_status.set_text(message)

        def toggle_receiving(_button):
            if receiving["portal"] is not None:
                stop_receiving()
                return
            if runtime[0] is not None or linux_server_state["portal"] is not None:
                receive_status.set_text("Önce diğer fare paylaşımını durdurun.")
                return
            try:
                import dbus
                from dbus.mainloop.glib import DBusGMainLoop
                from portal_session import PortalSession
                from capture_receiver import CaptureReceiver
                DBusGMainLoop(set_as_default=True)
                use_layout = receive_auto.get_active()
                layout = None
                if use_layout:
                    from layout_config import load
                    layout = load(layout_path)
                    current = sorted((item["id"], item["x"], item["y"], item["width"], item["height"])
                                     for item in local_screens())
                    saved = sorted((item["id"], item["native_x"], item["native_y"], item["width"], item["height"])
                                   for item in layout if item["device"] == "linux")
                    if not current or current != saved:
                        raise ValueError("Linux ekranları değişti; ekran düzenini yeniden kaydedin.")

                def on_ready(pointer):
                    if layout is not None:
                        selected = {(x, y, width, height) for _id, x, y, width, height in pointer.streams}
                        expected = {(item["x"], item["y"], item["width"], item["height"]) for item in local_screens()}
                        if not expected or not expected.issubset(selected):
                            raise ValueError("Portalda bütün yerel monitörleri seçin.")
                    receiver = CaptureReceiver(Path.home() / ".local/share/ekran-karart/pair.txt",
                                               pointer, GLib.idle_add,
                                               lambda error: stop_receiving(error or "Fare oturumu sona erdi."), layout)
                    receiving["receiver"] = receiver
                    receive_status.set_text("Windows faresine bağlanılıyor; geçiş beklemesi en fazla beş dakika sürer.")
                    receiver.start()

                portal = PortalSession(dbus.SessionBus(), on_ready,
                                       lambda error: stop_receiving("İzin alınamadı: " + error),
                                       lambda: stop_receiving("Masaüstü izni kapattı."),
                                       select_screens=use_layout)
                receiving["portal"] = portal
                receive_button.set_label("Fare alımını durdur")
                receive_auto.set_sensitive(False)
                receive_status.set_text("Masaüstü fare kontrol izni bekleniyor…")
                portal.start()
            except Exception as error:
                stop_receiving("Başlatılamadı: " + str(error))

        receive_button.connect("clicked", toggle_receiving)
        window.connect("close-request", closing)
        window.connect("close-request", lambda *_args: stop_receiving())
        window.connect("close-request", lambda *_args: stop_linux_server())
        box.append(Gtk.Label(label="Paylaşım deneysel; Windows kaynaklı otomatik kenar geçişi ve geri dönüşü her iki sunucu rolünde de monitör seçimi izni gerektirir.", wrap=True, xalign=0))
        session = os.environ.get("XDG_SESSION_TYPE", "bilinmiyor")
        status = Gtk.Label(label="Oturum: " + session, wrap=True, xalign=0)
        box.append(status)
        window.present()


if __name__ == "__main__":
    Application().run(None)
