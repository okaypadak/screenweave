"""Pointer output for a previously authorized XDG RemoteDesktop session.

The caller owns portal authorization and session lifetime. This object never
creates a session and must not be used after ConnectToEIS on that session.
"""
import mouse_protocol as protocol

INTERFACE = "org.freedesktop.portal.RemoteDesktop"
BUTTONS = {1: 0x110, 2: 0x111, 3: 0x112, 4: 0x113, 5: 0x114}


class PortalPointer:
    def __init__(self, proxy, session, streams=(), keyboard=True):
        self.proxy = proxy
        self.session = session
        self.keyboard = bool(keyboard)
        self.pressed = set()
        self.pressed_keys = set()
        self.wheel_x = self.wheel_y = 0
        self.closed = False
        self.streams = []
        for stream_id, properties in streams:
            position, size = properties.get("position"), properties.get("size")
            if position is None or size is None or len(position) != 2 or len(size) != 2:
                continue
            x, y = (int(value) for value in position)
            width, height = (int(value) for value in size)
            if width > 0 and height > 0:
                self.streams.append((int(stream_id), x, y, width, height))

    def _call(self, method, signature, *args):
        call = self.proxy.get_dbus_method(method, INTERFACE)
        call(self.session, {}, *args, signature=signature)

    def apply(self, event):
        if self.closed:
            raise RuntimeError("Pointer session is closed")
        kind, x, y, value = event
        protocol.validate(kind, x, y, value)
        if kind == protocol.RELATIVE:
            self._call("NotifyPointerMotion", "oa{sv}dd", float(x), float(y))
        elif kind == protocol.ABSOLUTE:
            # Absolute portal coordinates require a selected ScreenCast stream;
            # normalized virtual-desktop coordinates alone are insufficient.
            raise NotImplementedError("Absolute position needs a selected portal stream")
        elif kind == protocol.LOGICAL_ABSOLUTE:
            matches = [(stream_id, x - sx, y - sy) for stream_id, sx, sy, width, height in self.streams
                       if sx <= x < sx + width and sy <= y < sy + height]
            if len(matches) != 1:
                raise ValueError("Fare konumu izin verilen tek bir monitörle eşleşmiyor")
            stream_id, local_x, local_y = matches[0]
            self._call("NotifyPointerMotionAbsolute", "oa{sv}udd", stream_id, float(local_x), float(local_y))
        elif kind == protocol.BUTTON:
            if (y == 1) == (x in self.pressed):
                return
            self._call("NotifyPointerButton", "oa{sv}iu", BUTTONS[x], y)
            if y:
                self.pressed.add(x)
            else:
                self.pressed.remove(x)
        elif kind == protocol.WHEEL:
            self.wheel_x += x
            self.wheel_y += y
            # Windows positive vertical wheel is upwards; portal positive is down.
            for axis, attr, sign in ((1, "wheel_x", 1), (0, "wheel_y", -1)):
                total = getattr(self, attr)
                steps = abs(total) // 120 * (1 if total >= 0 else -1)
                if steps:
                    self._call("NotifyPointerAxisDiscrete", "oa{sv}ui", axis, sign * steps)
                    setattr(self, attr, total - steps * 120)
        elif kind == protocol.KEY:
            if not self.keyboard:
                return
            self._call("NotifyKeyboardKeycode", "oa{sv}iu", x, y)
            if y:
                self.pressed_keys.add(x)
            else:
                self.pressed_keys.discard(x)
        elif kind == protocol.RELEASE_ALL:
            self.release()
        elif kind == protocol.HEARTBEAT:
            pass

    def release(self):
        for button in list(self.pressed):
            self._call("NotifyPointerButton", "oa{sv}iu", BUTTONS[button], 0)
            self.pressed.remove(button)
        for key in list(self.pressed_keys):
            if self.keyboard:
                self._call("NotifyKeyboardKeycode", "oa{sv}iu", key, 0)
            self.pressed_keys.discard(key)

    def close(self):
        if not self.closed:
            try:
                self.release()
            finally:
                self.closed = True
