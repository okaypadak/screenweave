"""Translate captured libei pointer events to ScreenWeave mouse events.

An already authorized InputCapture session must own the libei receiver and
call activate/deactivate in response to the portal's capture signals.
"""
import math
import mouse_protocol as protocol

BUTTONS = {0x110: 1, 0x111: 2, 0x112: 3, 0x113: 4, 0x114: 5}


class EiMouseForwarder:
    def __init__(self, client, event_types):
        self.client, self.types = client, event_types
        self.active = False
        self.dx = self.dy = 0.0
        self.buttons = set()
        self.keys = set()

    def activate(self):
        if self.active:
            raise RuntimeError("Capture is already active")
        self.dx = self.dy = 0.0
        self.buttons.clear()
        self.keys.clear()
        self.active = True

    def _motion(self, dx, dy):
        if not math.isfinite(dx) or not math.isfinite(dy) or abs(dx) > 1000000 or abs(dy) > 1000000:
            raise ValueError("Invalid libei motion")
        self.dx += dx
        self.dy += dy
        x, y = math.trunc(self.dx), math.trunc(self.dy)
        self.dx -= x
        self.dy -= y
        while x or y:
            part_x = max(-32767, min(32767, x))
            part_y = max(-32767, min(32767, y))
            self.client.send((protocol.RELATIVE, part_x, part_y, 0))
            x -= part_x
            y -= part_y

    def _wheel(self, dx, dy):
        if not isinstance(dx, int) or not isinstance(dy, int) or abs(dx) > 120000 or abs(dy) > 120000:
            raise ValueError("Invalid libei scroll")
        # libei positive vertical is down; Windows positive vertical is up.
        dy = -dy
        while dx or dy:
            x, y = max(-12000, min(12000, dx)), max(-12000, min(12000, dy))
            self.client.send((protocol.WHEEL, x, y, 0))
            dx -= x
            dy -= y

    def handle(self, event):
        if not self.active:
            return
        kind = event.event_type
        if kind == self.types.POINTER_MOTION:
            motion = event.pointer_event
            self._motion(motion.dx, motion.dy)
        elif kind == self.types.BUTTON_BUTTON:
            button = event.button_event
            number = BUTTONS.get(button.button)
            if number is not None and bool(button.is_press) != (number in self.buttons):
                self.client.send((protocol.BUTTON, number, int(button.is_press), 0))
                if button.is_press:
                    self.buttons.add(number)
                else:
                    self.buttons.remove(number)
        elif kind == self.types.SCROLL_DISCRETE:
            wheel = event.scroll_discrete_event
            self._wheel(wheel.dx, wheel.dy)
        elif kind == getattr(self.types, "KEYBOARD_KEY", None):
            key_event = event.keyboard_event
            code = int(key_event.key)
            is_press = bool(key_event.is_press)
            if 1 <= code <= 767:
                self.client.send((protocol.KEY, code, int(is_press), 0))
                if is_press:
                    self.keys.add(code)
                else:
                    self.keys.discard(code)
        elif kind in (self.types.DISCONNECT, self.types.DEVICE_PAUSED, self.types.DEVICE_REMOVED):
            self.deactivate()

    def deactivate(self):
        if self.active:
            try:
                self.client.send((protocol.RELEASE_ALL, 0, 0, 0))
            finally:
                self.active = False
                self.buttons.clear()
                self.keys.clear()

    def close(self):
        try:
            self.deactivate()
        finally:
            self.client.close()
