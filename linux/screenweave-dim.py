#!/usr/bin/python3
"""Dim the built-in display on AC power and restore brightness on input."""

import argparse
import json
import os
import time
from pathlib import Path

import dbus


SCREEN = "org.kde.ScreenBrightness"
SCREEN_PATH = "/org/kde/ScreenBrightness"
DISPLAY = f"{SCREEN}.Display"
POWER = "org.kde.Solid.PowerManagement"
POWER_PATH = "/org/kde/Solid/PowerManagement"
KEYBOARD = f"{POWER}.Actions.KeyboardBrightnessControl"
KEYBOARD_PATH = f"{POWER_PATH}/Actions/KeyboardBrightnessControl"
PROPERTIES = "org.freedesktop.DBus.Properties"
CHANGE_SCREEN_SETTINGS = 4
SUPPRESS_INDICATOR = 1


def interface(bus, service, path, name):
    return dbus.Interface(bus.get_object(service, path, introspect=False), name)


def display_properties(bus, owner, path):
    return interface(bus, owner, path, PROPERTIES).GetAll(DISPLAY, timeout=3)


def begin_dimming(bus, state_file):
    power = interface(bus, POWER, POWER_PATH, POWER)
    policy = interface(bus, POWER, f"{POWER_PATH}/PolicyAgent", f"{POWER}.PolicyAgent")
    if power.currentProfile(timeout=3) != "AC" or policy.HasInhibition(
        dbus.UInt32(CHANGE_SCREEN_SETTINGS), timeout=3
    ):
        return False

    owner = bus.get_name_owner(SCREEN)
    names = interface(bus, owner, SCREEN_PATH, PROPERTIES).Get(
        SCREEN, "DisplaysDBusNames", timeout=3
    )
    for name in names:
        path = f"{SCREEN_PATH}/{name}"
        props = display_properties(bus, owner, path)
        if props["IsInternal"]:
            break
    else:
        return False

    previous = int(props["Brightness"])
    target = min(previous, max(1, int(props["MaxBrightness"]) // 100))
    keyboard = interface(bus, owner, KEYBOARD_PATH, KEYBOARD)
    previous_keyboard = int(keyboard.keyboardBrightness(timeout=3))
    state = {
        "owner": str(owner),
        "path": path,
        "previous": previous,
        "target": target,
        "keyboard": previous_keyboard,
    }
    pending = state_file.with_suffix(".tmp")
    pending.write_text(json.dumps(state))
    pending.replace(state_file)
    if target < previous:
        interface(bus, owner, path, DISPLAY).SetBrightness(
            dbus.Int32(target), dbus.UInt32(SUPPRESS_INDICATOR), timeout=3
        )
    if previous_keyboard > 0:
        keyboard.setKeyboardBrightnessSilent(dbus.Int32(0), timeout=3)
    print(f"Idle screen brightness: {previous} → {target}", flush=True)
    return True


def restore_brightness(bus, state_file):
    if not state_file.exists():
        return
    state = json.loads(state_file.read_text())
    owner = state["owner"]
    if bus.name_has_owner(owner):
        path = state["path"]
        screen = interface(bus, owner, SCREEN_PATH, PROPERTIES)
        names = screen.Get(SCREEN, "DisplaysDBusNames", timeout=3)
        if path.rsplit("/", 1)[-1] in names and state["target"] < state["previous"]:
            props = display_properties(bus, owner, path)
            if props["IsInternal"] and props["Brightness"] == state["target"]:
                interface(bus, owner, path, DISPLAY).SetBrightness(
                    dbus.Int32(state["previous"]), dbus.UInt32(SUPPRESS_INDICATOR), timeout=3
                )
        keyboard = interface(bus, owner, KEYBOARD_PATH, KEYBOARD)
        if state["keyboard"] > 0 and keyboard.keyboardBrightness(timeout=3) == 0:
            keyboard.setKeyboardBrightnessSilent(dbus.Int32(state["keyboard"]), timeout=3)
    state_file.unlink()
    print("Finished restoring idle brightness", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("dim", "restore", "preview"))
    args = parser.parse_args()
    state_file = Path(os.environ["RUNTIME_DIRECTORY"]) / "brightness.json"
    bus = dbus.SessionBus()
    if args.action == "restore":
        restore_brightness(bus, state_file)
    elif args.action == "preview":
        try:
            if not begin_dimming(bus, state_file):
                raise SystemExit("Karartma şu anda kullanılamıyor.")
            time.sleep(5)
        finally:
            restore_brightness(bus, state_file)
    elif not state_file.exists():
        begin_dimming(bus, state_file)


if __name__ == "__main__":
    main()
