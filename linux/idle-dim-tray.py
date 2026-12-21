#!/usr/bin/python3
"""Plasma system tray controls for idle screen dimming."""

import os
import sys
from pathlib import Path

import dbus
from PySide6.QtCore import QProcess, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon


TITLE = "ScreenWeave"


def screenweave_icon():
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    for path in (data / "icons/hicolor/256x256/apps/screenweave.png",
                 Path(__file__).resolve().with_name("screenweave.png"),
                 Path(__file__).resolve().parents[1] / "assets/screenweave.png"):
        if path.is_file():
            return QIcon(str(path))
    return QIcon.fromTheme("screenweave", QIcon.fromTheme("preferences-desktop-display"))



TRAY_ID = "fedora-setup-idle-dim-tray"
UNIT = "fedora-setup-idle-dim.service"
SYSTEMD = "org.freedesktop.systemd1"
PROPERTIES = "org.freedesktop.DBus.Properties"
POWER = "org.kde.Solid.PowerManagement"


class IdleDimTray:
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
        self.menu.addSeparator()
        self.preview = self.menu.addAction("Karartmayı dene (5 sn)", self.test_dimming)
        self.pause = self.menu.addAction("Duraklat", self.toggle_dimming)
        self.autostart = self.menu.addAction("Oturum açınca karartmayı başlat")
        self.autostart.setCheckable(True)
        self.autostart.triggered.connect(self.set_autostart)
        self.menu.addSeparator()
        self.menu.addAction("Fare paylaşımı", self.open_mouse_sharing)
        self.menu.addAction("Simgeyi kapat", app.quit)

        self.tray = QSystemTrayIcon(app.windowIcon(), app)
        self.tray.setContextMenu(self.menu)
        self.process = QProcess(app)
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
        self.pause.setText("Duraklat" if self.active else "Sürdür")
        self.pause.setEnabled(available and not busy)
        self.autostart.setChecked(enabled)
        self.autostart.setEnabled(available and not busy)

    def run(self, program, arguments):
        if self.process.state() == QProcess.ProcessState.NotRunning:
            self.process.start(program, arguments)
            self.refresh()

    def open_mouse_sharing(self):
        script = Path.home() / ".local/share/ekran-karart/mouse-sharing-gtk.py"
        if not script.is_file():
            self.notify_error("Fare paylaşımı arayüzü kurulu değil.")
            return
        started, _pid = QProcess.startDetached(sys.executable, [str(script)])
        if not started:
            self.notify_error("Fare paylaşımı arayüzü açılamadı.")

    def toggle_dimming(self):
        self.run("/usr/bin/systemctl", ["--user", "stop" if self.active else "start", UNIT])

    def set_autostart(self, checked):
        self.run("/usr/bin/systemctl", ["--user", "enable" if checked else "disable", UNIT])

    def test_dimming(self):
        helper = Path(__file__).resolve().with_name("idle-dim")
        self.run("/usr/bin/systemd-run", [
            "--user", "--wait", "--collect", "--quiet", "--unit=fedora-setup-idle-dim-preview",
            "--property=RuntimeDirectory=fedora-setup-idle-dim-preview",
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
    tray = IdleDimTray(app)
    result = app.exec()
    tray.tray.hide()
    return result


if __name__ == "__main__":
    sys.exit(main())
