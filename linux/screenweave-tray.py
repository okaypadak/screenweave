#!/usr/bin/python3
"""Plasma system tray controls for idle screen dimming."""

import ipaddress
import json
import os
import signal
import sys
from pathlib import Path

import dbus
from PySide6.QtCore import QProcess, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
)


TITLE = "ScreenWeave"
DATA_ROOT = Path.home() / ".local/share/screenweave"
NETWORK_FILE = DATA_ROOT / "mouse-server/network.json"


def screenweave_icon():
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    for path in (data / "icons/hicolor/256x256/apps/screenweave.png",
                 Path(__file__).resolve().with_name("screenweave.png"),
                 Path(__file__).resolve().parents[1] / "assets/screenweave.png"):
        if path.is_file():
            return QIcon(str(path))
    return QIcon.fromTheme("screenweave", QIcon.fromTheme("preferences-desktop-display"))



TRAY_ID = "screenweave"
UNIT = "screenweave-dim.service"
SYSTEMD = "org.freedesktop.systemd1"
PROPERTIES = "org.freedesktop.DBus.Properties"
POWER = "org.kde.Solid.PowerManagement"


class ScreenWeaveTray:
    def __init__(self, app):
        self.bus = dbus.SessionBus()
        self.manager = dbus.Interface(
            self.bus.get_object(SYSTEMD, "/org/freedesktop/systemd1", introspect=False),
            f"{SYSTEMD}.Manager",
        )
        self.power = dbus.Interface(
            self.bus.get_object(POWER, "/org/kde/Solid/PowerManagement", introspect=False),
            POWER,
        )
        self.state_file = Path(os.environ["XDG_RUNTIME_DIR"]) / UNIT.removesuffix(
            ".service"
        ) / "brightness.json"
        self.active = False

        self.menu = QMenu()
        self.status = self.menu.addAction("")
        self.status.setEnabled(False)
        self.preview = self.menu.addAction("Karartmayı dene (5 sn)", self.test_dimming)
        self.pause = self.menu.addAction("Duraklat")
        self.pause.setCheckable(True)
        self.pause.triggered.connect(self.toggle_dimming)
        self.menu.addSeparator()
        self.menu.addAction("Duvar kâğıdını güncelle", self.sync_wallpaper)
        self.menu.addAction("Sunucu eşleştirme bilgilerini kopyala", self.copy_pairing)
        self.menu.addAction("Ağ ayarları…", self.configure_network)
        self.menu.addAction("Sunucu…", self.open_server)
        self.menu.addAction("Fare paylaşımı", self.open_mouse_sharing)
        self.menu.addSeparator()
        self.autostart = self.menu.addAction("Oturum açınca başlat")
        self.autostart.setCheckable(True)
        self.autostart.triggered.connect(self.set_autostart)
        self.menu.addAction("Çıkış", self.exit_app)

        self.app = app
        self.tray = QSystemTrayIcon(app.windowIcon(), app)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.on_tray_activated)
        self.process = QProcess(app)
        self.sharing_process = QProcess(app)
        self.server_process = QProcess(app)
        self.process.finished.connect(self.operation_finished)
        self.process.errorOccurred.connect(self.operation_error)
        self.timer = QTimer(app)
        self.timer.timeout.connect(self.refresh)
        self.refresh()
        self.tray.show()
        self.timer.start(1000)

    def refresh(self):
        busy = self.process.state() != QProcess.ProcessState.NotRunning
        available = True
        on_ac = dimmed = enabled = False
        try:
            path = self.manager.LoadUnit(UNIT, timeout=1)
            unit = dbus.Interface(
                self.bus.get_object(SYSTEMD, path, introspect=False), PROPERTIES
            )
            self.active = unit.Get(f"{SYSTEMD}.Unit", "ActiveState", timeout=1) == "active"
            enabled = unit.Get(f"{SYSTEMD}.Unit", "UnitFileState", timeout=1) == "enabled"
            on_ac = self.power.currentProfile(timeout=1) == "AC"
            dimmed = self.state_file.is_file()
        except dbus.DBusException:
            available = False
            self.active = False

        if busy:
            label = "İşlem sürüyor…"
        elif not available:
            label = "Karartma hizmetine ulaşılamıyor"
        elif not self.active:
            label = "Duraklatıldı"
        elif dimmed:
            label = "Karartıldı · %1 parlaklık"
        elif on_ac:
            label = "Prizde · 60 sn · %1 parlaklık"
        else:
            label = "Pilde · Beklemede"

        self.status.setText(label)
        self.tray.setToolTip(f"{TITLE}\n{label}")
        self.preview.setEnabled(available and on_ac and not dimmed and not busy)
        self.pause.setText("Duraklat")
        self.pause.setChecked(available and not self.active)
        self.pause.setEnabled(available and not busy)
        self.autostart.setChecked(enabled)
        self.autostart.setEnabled(available and not busy)

    def run(self, program, arguments):
        if self.process.state() == QProcess.ProcessState.NotRunning:
            self.process.start(program, arguments)
            self.refresh()

    def on_tray_activated(self, reason):
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.open_mouse_sharing()

    def _launch_gtk(self, proc, args, title):
        if proc.state() != QProcess.ProcessState.NotRunning:
            pid = proc.processId()
            if pid > 0:
                try:
                    os.kill(pid, signal.SIGUSR1)
                except OSError:
                    pass
            return
        script = DATA_ROOT / "mouse-sharing-gtk.py"
        if not script.is_file():
            self.notify_error(f"{title} arayüzü kurulu değil.")
            return
        proc.start(sys.executable, [str(script), *args])
        if not proc.waitForStarted(2000):
            self.notify_error(f"{title} arayüzü açılamadı.")

    def open_server(self):
        self._launch_gtk(self.server_process, ["--page", "server"], "Sunucu")

    def open_mouse_sharing(self):
        self._launch_gtk(self.sharing_process, ["--page", "client"], "Fare paylaşımı")

    def exit_app(self):
        for proc in (self.sharing_process, self.server_process):
            if proc.state() != QProcess.ProcessState.NotRunning:
                proc.terminate()
                if not proc.waitForFinished(2000):
                    proc.kill()
                    proc.waitForFinished(1000)
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.process.terminate()
            self.process.waitForFinished(1000)
        self.app.quit()

    def sync_wallpaper(self):
        script = DATA_ROOT / "kde.py"
        if not script.is_file():
            self.notify_error("Duvar kâğıdı istemcisi kurulu değil.")
            return
        self.run(sys.executable, [str(script), "--once"])

    def load_network(self):
        try:
            data = json.loads(NETWORK_FILE.read_text(encoding="utf-8"))
            return str(data.get("local", "")), str(data.get("peer", ""))
        except (OSError, ValueError):
            return "", ""

    def configure_network(self):
        local_value, peer_value = self.load_network()
        dialog = QDialog()
        dialog.setWindowTitle("Ağ ayarları")
        layout = QFormLayout(dialog)
        local_edit = QLineEdit(local_value)
        local_edit.setPlaceholderText("192.168.1.5")
        peer_edit = QLineEdit(peer_value)
        peer_edit.setPlaceholderText("192.168.1.2")
        layout.addRow("Linux IPv4", local_edit)
        layout.addRow("Windows IPv4", peer_edit)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        try:
            local_ip = str(ipaddress.IPv4Address(local_edit.text().strip()))
            peer_ip = str(ipaddress.IPv4Address(peer_edit.text().strip()))
            if local_ip == "0.0.0.0" or peer_ip == "0.0.0.0":
                raise ValueError("Belirli IPv4 adresleri girin.")
            NETWORK_FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            NETWORK_FILE.write_text(
                json.dumps({"local": local_ip, "peer": peer_ip}, ensure_ascii=False),
                encoding="utf-8",
            )
            NETWORK_FILE.chmod(0o600)
            return True
        except (OSError, ValueError) as error:
            QMessageBox.warning(None, TITLE, str(error))
            return False

    def copy_pairing(self):
        local_ip, _peer_ip = self.load_network()
        if not local_ip and not self.configure_network():
            return
        local_ip, _peer_ip = self.load_network()
        if not local_ip:
            return
        try:
            if str(DATA_ROOT) not in sys.path:
                sys.path.insert(0, str(DATA_ROOT))
            from server_identity import pairing_text
            text = pairing_text(DATA_ROOT / "mouse-server", local_ip)
            QApplication.clipboard().setText(text)
            self.tray.showMessage(
                TITLE,
                "Eşleştirme bilgileri kopyalandı. Yalnızca kendi Windows cihazına yapıştır.",
                QSystemTrayIcon.MessageIcon.Information,
            )
        except Exception as error:
            QMessageBox.warning(None, TITLE, f"Kopyalanamadı: {error}")

    def toggle_dimming(self):
        self.run("/usr/bin/systemctl", ["--user", "stop" if self.active else "start", UNIT])

    def set_autostart(self, checked):
        self.run("/usr/bin/systemctl", ["--user", "enable" if checked else "disable", UNIT])

    def test_dimming(self):
        helper = Path(__file__).resolve().with_name("screenweave-dim")
        self.run("/usr/bin/systemd-run", [
            "--user", "--wait", "--collect", "--quiet", "--unit=screenweave-dim-preview",
            "--property=RuntimeDirectory=screenweave-dim-preview",
            f'--property=ExecStopPost="{helper}" restore', str(helper), "preview",
        ])

    def operation_finished(self, exit_code, exit_status):
        if exit_code or exit_status != QProcess.ExitStatus.NormalExit:
            reason = bytes(self.process.readAllStandardError()).decode(errors="replace").strip()
            self.notify_error(reason)
        self.refresh()

    def operation_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.notify_error(self.process.errorString())
            self.refresh()

    def notify_error(self, reason):
        print(reason or "İşlem tamamlanamadı.", file=sys.stderr, flush=True)
        self.tray.showMessage(TITLE, "İşlem tamamlanamadı.", QSystemTrayIcon.MessageIcon.Warning)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(TITLE)
    app.setWindowIcon(screenweave_icon())
    app.setApplicationDisplayName(TITLE)
    app.setDesktopFileName(TRAY_ID)
    app.setQuitOnLastWindowClosed(False)
    tray = ScreenWeaveTray(app)
    result = app.exec()
    tray.tray.hide()
    return result


if __name__ == "__main__":
    sys.exit(main())
