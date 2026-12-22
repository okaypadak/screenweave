"""Experimental KDE Wayland capture to an already paired Windows receiver."""
from capture_coordinator import CaptureCoordinator
from mouse_client import MouseClient
from layout_config import validate
from remote_displays import read_displays
import math
import mouse_protocol

BUS = "org.freedesktop.portal.Desktop"
OBJECT = "/org/freedesktop/portal/desktop"
INPUT = "org.freedesktop.portal.InputCapture"
SESSION = "org.freedesktop.portal.Session"


def barriers_for_edge(zones, edge):
    """Return exposed pixel-inclusive portal barriers for an edge direction."""
    if edge not in ("left", "right", "top", "bottom"):
        raise ValueError("Geçersiz ekran kenarı")
    barriers = []
    vertical = edge in ("left", "right")
    for width, height, x, y in zones:
        if width <= 0 or height <= 0:
            raise ValueError("Geçersiz ekran bölgesi")
        line = (x if edge == "left" else x + width) if vertical else (y if edge == "top" else y + height)
        intervals = [(y, y + height) if vertical else (x, x + width)]
        for ow, oh, ox, oy in zones:
            if (ow, oh, ox, oy) == (width, height, x, y):
                continue
            touching = ((ox + ow == line if edge == "left" else ox == line) if vertical
                        else (oy + oh == line if edge == "top" else oy == line))
            if not touching:
                continue
            low, high = (oy, oy + oh) if vertical else (ox, ox + ow)
            remaining = []
            for start, end in intervals:
                if high <= start or low >= end:
                    remaining.append((start, end))
                else:
                    if start < low:
                        remaining.append((start, low))
                    if high < end:
                        remaining.append((high, end))
            intervals = remaining
        for start, end in intervals:
            if end > start:
                ident = len(barriers) + 1
                barriers.append((ident, line, start, line, end - 1) if vertical
                                else (ident, start, line, end - 1, line))
    return barriers


def layout_transitions(zones, entries, edge):
    """Map accepted portal barriers to their local and remote displays."""
    validate(entries)
    exposed = barriers_for_edge(zones, edge)
    local = [entry for entry in entries if entry["device"] == "linux"]
    remote = [entry for entry in entries if entry["device"] == "windows"]
    expected = sorted((item["width"], item["height"], item["native_x"], item["native_y"]) for item in local)
    if expected != sorted(tuple(zone) for zone in zones):
        raise ValueError("Yerel ekranlar değişti; düzeni yeniden kaydedin")
    vertical = edge in ("left", "right")
    result = []
    for source in local:
        for target in remote:
            adjacent = {"left": target["x"] + target["width"] == source["x"],
                        "right": target["x"] == source["x"] + source["width"],
                        "top": target["y"] + target["height"] == source["y"],
                        "bottom": target["y"] == source["y"] + source["height"]}[edge]
            if not adjacent:
                continue
            axis = "y" if vertical else "x"
            native_axis = "native_y" if vertical else "native_x"
            extent = "height" if vertical else "width"
            start = max(source[axis], target[axis])
            end = min(source[axis] + source[extent], target[axis] + target[extent])
            if start >= end:
                continue
            start += source[native_axis] - source[axis]
            end += source[native_axis] - source[axis]
            line = ((source["native_x"] if edge == "left" else source["native_x"] + source["width"])
                    if vertical else
                    (source["native_y"] if edge == "top" else source["native_y"] + source["height"]))
            for _, x1, y1, x2, y2 in exposed:
                if (x1 if vertical else y1) != line:
                    continue
                low, high = (y1, y2 + 1) if vertical else (x1, x2 + 1)
                lo, hi = max(start, low), min(end, high)
                if lo < hi:
                    ident = len(result) + 1
                    barrier = ((ident, line, lo, line, hi - 1) if vertical
                               else (ident, lo, line, hi - 1, line))
                    result.append((barrier, source, target))
    return result


def barriers_for_layout(zones, entries, edge):
    return [barrier for barrier, _source, _target in layout_transitions(zones, entries, edge)]


def select_transition(transitions, barrier_id):
    matches = [item for item in transitions if item[0][0] == barrier_id]
    if barrier_id == 0 and len(transitions) == 1:
        matches = transitions
    if len(matches) != 1:
        raise ValueError("Geçiş noktası belirlenemedi")
    return matches[0]


def remote_entry(transitions, entries, edge, barrier_id, position):
    """Map a portal activation to normalized Windows virtual desktop pixels."""
    barrier, source, target = select_transition(transitions, barrier_id)
    if position is None or len(position) != 2:
        raise ValueError("Geçiş noktası belirlenemedi")
    if not all(isinstance(value, (int, float)) and math.isfinite(value) for value in position):
        raise ValueError("Geçiş koordinatı geçersiz")
    vertical = edge in ("left", "right")
    coordinate = position[1] if vertical else position[0]
    low, high = (barrier[2], barrier[4]) if vertical else (barrier[1], barrier[3])
    coordinate = min(high, max(low, math.floor(coordinate)))
    axis = "y" if vertical else "x"
    native_axis = "native_y" if vertical else "native_x"
    common = coordinate - source[native_axis] + source[axis]
    target_coordinate = common - target[axis] + target[native_axis]
    if vertical:
        px = target["native_x"] if edge == "right" else target["native_x"] + target["width"] - 1
        py = target_coordinate
    else:
        px = target_coordinate
        py = target["native_y"] if edge == "bottom" else target["native_y"] + target["height"] - 1
    remote = [item for item in entries if item["device"] == "windows"]
    min_x = min(item["native_x"] for item in remote)
    min_y = min(item["native_y"] for item in remote)
    max_x = max(item["native_x"] + item["width"] for item in remote)
    max_y = max(item["native_y"] + item["height"] for item in remote)
    # Windows MOUSEEVENTF_ABSOLUTE uses 0..65535 over the virtual desktop.
    x = 0 if max_x - min_x <= 1 else round((px - min_x) * 65535 / (max_x - min_x - 1))
    y = 0 if max_y - min_y <= 1 else round((py - min_y) * 65535 / (max_y - min_y - 1))
    return x, y


def return_boundary(transition, edge):
    barrier, source, target = transition
    vertical = edge in ("left", "right")
    axis, native_axis = ("y", "native_y") if vertical else ("x", "native_x")
    low, high = (barrier[2], barrier[4]) if vertical else (barrier[1], barrier[3])
    offset = source[axis] - source[native_axis] - target[axis] + target[native_axis]
    start, end = low + offset, high + offset
    if edge == "right":
        return 1, target["native_x"], start, end
    if edge == "left":
        return 2, target["native_x"] + target["width"] - 1, start, end
    if edge == "bottom":
        return 3, target["native_y"], start, end
    return 4, target["native_y"] + target["height"] - 1, start, end


def local_return(transition, edge, point):
    barrier, source, target = transition
    direction, line, low, high = return_boundary(transition, edge)
    coordinate = point[1] if direction in (1, 2) else point[0]
    if (point[0] if direction in (1, 2) else point[1]) != line or not low <= coordinate <= high:
        raise ValueError("Uzak dönüş noktası düzenle eşleşmiyor")
    if direction in (1, 2):
        y = coordinate - target["native_y"] + target["y"] - source["y"] + source["native_y"]
        x = (source["native_x"] + max(0, source["width"] - 2) if edge == "right"
             else source["native_x"] + min(1, source["width"] - 1))
    else:
        x = coordinate - target["native_x"] + target["x"] - source["x"] + source["native_x"]
        y = (source["native_y"] + max(0, source["height"] - 2) if edge == "bottom"
             else source["native_y"] + min(1, source["height"] - 1))
    return float(x), float(y)


def validate_remote_topology(entries, live):
    saved = sorted((item["id"], item["native_x"], item["native_y"], item["width"], item["height"])
                   for item in entries if item["device"] == "windows")
    current = sorted((item["id"], item["x"], item["y"], item["width"], item["height"]) for item in live)
    if not saved or saved != current:
        raise ValueError("Windows ekranları değişti; listeyi yenileyip düzeni kaydedin")


class CaptureRuntime:
    """Run through GTK's GLib context; start() is an explicit user action."""
    def __init__(self, pairing_path, edge, status, layout=None, connected_client=None, verify_remote=True):
        self.pairing_path, self.edge, self.status = pairing_path, edge, status
        self.layout = layout
        self.connected_client = connected_client
        self.verify_remote = verify_remote
        self.transitions = []
        self.active_transition = None
        self.session = self.client = self.receiver = self.coordinator = None
        self.connection = None
        self.subscriptions = []
        self.watch = self.deadline = self.health = None
        self.closed = False

    def start(self):
        from gi.repository import Gio, GLib
        from libei import ei, portal
        self.GLib, self.ei = GLib, ei
        try:
            if self.layout is not None and self.verify_remote:
                validate_remote_topology(self.layout, read_displays(self.pairing_path))
            self.client = self.connected_client or MouseClient.connect(self.pairing_path)
            self.connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            capabilities = portal.DeviceType.POINTER | getattr(portal.DeviceType, "KEYBOARD", 0)
            self.session = portal.InputCaptureSession.negotiate(
                capabilities=capabilities, connection=self.connection)
            if self.session.capabilities is not None and not self.session.capabilities & portal.DeviceType.POINTER:
                raise RuntimeError("Masaüstü fare yakalama iznini vermedi")
            self.receiver = ei.Receiver.create_for_fd(self.session.eis_fd, name="ScreenWeave")
            self.coordinator = CaptureCoordinator(self.session, self.client, ei)
            for signal in ("Activated", "Deactivated", "Disabled", "ZonesChanged"):
                sub = self.connection.signal_subscribe(BUS, INPUT, signal, OBJECT, None,
                    Gio.DBusSignalFlags.NONE, self._signal)
                self.subscriptions.append(sub)
            sub = self.connection.signal_subscribe(BUS, SESSION, "Closed", self.session.session_handle,
                None, Gio.DBusSignalFlags.NONE, self._session_closed)
            self.subscriptions.append(sub)
            zone_set, zones = self.session.zones()
            if self.layout is not None:
                self.transitions = layout_transitions(zones, self.layout, self.edge)
                barriers = [item[0] for item in self.transitions]
            else:
                barriers = barriers_for_edge(zones, self.edge)
            if not barriers:
                raise RuntimeError("Seçilen yönde uygun ekran kenarı yok")
            if self.session.set_pointer_barriers(barriers, zone_set):
                raise RuntimeError("Masaüstü ekran kenarlarından birini reddetti")
            self.watch = GLib.io_add_watch(self.receiver.fd,
                GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self._dispatch)
            self.health = GLib.timeout_add(100, self._health_check)
            self.session.enable()
            self.status("Hazır: seçilen ekran kenarına ilerleyin.")
        except Exception:
            self.close()
            raise

    def _signal(self, _conn, _sender, _path, _iface, signal, parameters):
        if self.closed:
            return
        session, options = parameters.unpack()
        if str(session) != self.session.session_handle:
            return
        try:
            if signal == "Activated":
                if self.layout is not None:
                    try:
                        self.active_transition = select_transition(self.transitions, int(options.get("barrier_id", 0)))
                        x, y = remote_entry(self.transitions, self.layout, self.edge,
                                            int(options.get("barrier_id", 0)), options.get("cursor_position"))
                        direction, line, start, end = return_boundary(self.active_transition, self.edge)
                        self.client.send((mouse_protocol.RETURN_EDGE, direction, line, start))
                        self.client.send((mouse_protocol.RETURN_END, end, 0, 0))
                        self.client.send((mouse_protocol.ABSOLUTE, x, y, 0))
                    except Exception:
                        # Capture has already been activated by the compositor.
                        self.session.release(int(options["activation_id"]))
                        raise
                self.coordinator.activated(options["activation_id"])
                if self.deadline:
                    self.GLib.source_remove(self.deadline)
                # A hard limit ensures the local pointer returns even if the
                # remote desktop cannot yet signal a return transition.
                self.deadline = self.GLib.timeout_add_seconds(30, self._timeout)
                self.status("Fare uzak bilgisayarda; en geç 30 saniyede geri döner.")
            elif signal == "Deactivated":
                activation_id = options["activation_id"]
                if self.coordinator.activation_id == int(activation_id):
                    self.coordinator.deactivated(activation_id)
                    self.active_transition = None
                    self._cancel_deadline()
                    self.status("Fare bu bilgisayarda.")
            else:
                self.close()
                self.status("Ekran düzeni veya yakalama durumu değişti; oturum kapatıldı.")
        except Exception as error:
            self.close()
            self.status("Fare paylaşımı kapatıldı: " + str(error))

    def _session_closed(self, *_args):
        if not self.closed:
            self.close()
            self.status("Masaüstü fare yakalama iznini kapattı.")

    def _dispatch(self, _fd, condition):
        if self.closed:
            return False
        try:
            if condition & (self.GLib.IO_HUP | self.GLib.IO_ERR):
                raise ConnectionError("libei bağlantısı kapandı")
            self.receiver.dispatch()
            for event in self.receiver.events:
                self.coordinator.event(event)
                if self.coordinator.closed:
                    raise ConnectionError("libei bağlantısı kapandı")
            return True
        except Exception as error:
            self.watch = None
            self.close()
            self.status("Fare paylaşımı kapatıldı: " + str(error))
            return False

    def _timeout(self):
        self.deadline = None
        try:
            self.coordinator.release()
            self.status("Fare bu bilgisayara geri verildi.")
        except Exception as error:
            self.close()
            self.status("Fare paylaşımı kapatıldı: " + str(error))
        return False

    def _health_check(self):
        if self.client.stop.is_set():
            self.health = None
            self.close()
            self.status("Fare bağlantısı kesildi; yerel yakalama kapatıldı.")
            return False
        try:
            point = self.client.poll_return()
            if point is not None:
                if self.coordinator.activation_id is None or self.active_transition is None:
                    raise ValueError("Beklenmeyen fare dönüşü")
                position = local_return(self.active_transition, self.edge, point)
                self.coordinator.release(cursor_position=position)
                self.active_transition = None
                self._cancel_deadline()
                self.status("Fare bu bilgisayara geri döndü.")
        except Exception as error:
            self.health = None
            self.close()
            self.status("Fare paylaşımı kapatıldı: " + str(error))
            return False
        return True

    def _cancel_deadline(self):
        if self.deadline:
            self.GLib.source_remove(self.deadline)
            self.deadline = None

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self.deadline:
            self._cancel_deadline()
        if self.watch:
            self.GLib.source_remove(self.watch)
            self.watch = None
        if self.health:
            self.GLib.source_remove(self.health)
            self.health = None
        if self.connection:
            for sub in self.subscriptions:
                self.connection.signal_unsubscribe(sub)
            self.subscriptions.clear()
        if self.session:
            try:
                self.session.disable()
            except Exception:
                pass
        if self.coordinator:
            try:
                self.coordinator.close()
            except Exception:
                pass
        else:
            if self.session:
                self.session.close()
            if self.client:
                self.client.close()
        # Releasing the context closes the EIS fd owned by libei.
        self.receiver = None
