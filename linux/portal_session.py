"""Explicit, asynchronous RemoteDesktop pointer permission lifecycle.

The supplied dbus-python bus must be integrated with a running GLib main loop.
No request is made until start() is called by the application.
"""
import secrets
from portal_pointer import PortalPointer

BUS_NAME = "org.freedesktop.portal.Desktop"
DESKTOP = "/org/freedesktop/portal/desktop"
REMOTE = "org.freedesktop.portal.RemoteDesktop"
SCREENCAST = "org.freedesktop.portal.ScreenCast"
REQUEST = "org.freedesktop.portal.Request"
SESSION = "org.freedesktop.portal.Session"


class PortalSession:
    def __init__(self, bus, on_ready, on_error, on_closed=lambda: None, uint32=None,
                 select_screens=False, boolean=None, persist_mode=None, restore_token=None,
                 on_restore_token=None):
        if uint32 is None:
            import dbus
            uint32 = dbus.UInt32
            if boolean is None:
                boolean = dbus.Boolean
        self.bus, self.on_ready, self.on_error = bus, on_ready, on_error
        self.on_closed, self.uint32 = on_closed, uint32
        self.select_screens = select_screens
        self.boolean = boolean or bool
        self.persist_mode = persist_mode
        self.restore_token = restore_token
        self.on_restore_token = on_restore_token
        self.proxy = bus.get_object(BUS_NAME, DESKTOP)
        self.sender = bus.get_unique_name().lstrip(":").replace(".", "_")
        self.request_path = self.request_match = self.session_match = None
        self.session = self.pointer = None
        self.state = "new"

    @staticmethod
    def _token():
        return "screenweave_" + secrets.token_hex(16)

    def _request(self, method, args, signature, callback, interface=REMOTE):
        token = self._token()
        path = DESKTOP + "/request/" + self.sender + "/" + token
        self.request_path = path

        def response(code, results):
            if self.state == "closed" or self.request_path != path:
                return
            self.request_match.remove()
            self.request_match = self.request_path = None
            if int(code):
                self._fail("Masaüstü portalı isteği reddetti veya iptal edildi.")
                return
            try:
                callback(results)
            except Exception as error:
                self._fail(str(error))

        self.request_match = self.bus.add_signal_receiver(
            response, signal_name="Response", dbus_interface=REQUEST,
            bus_name=BUS_NAME, path=path)
        options = {"handle_token": token}
        if method == "CreateSession":
            options["session_handle_token"] = self._token()
        if method == "SelectDevices":
            options["types"] = self.uint32(3)
            if self.persist_mode is not None:
                options["persist_mode"] = self.uint32(self.persist_mode)
            if self.restore_token:
                options["restore_token"] = str(self.restore_token)
        if method == "SelectSources":
            options["types"] = self.uint32(1)
            options["multiple"] = self.boolean(True)
        returned = self.proxy.get_dbus_method(method, interface)(*args, options, signature=signature)
        # A different path denotes an old or incompatible portal. Do not
        # silently listen to the wrong request and miss a permission result.
        if str(returned) != path:
            raise RuntimeError("Portal istek yolu beklenmedik biçimde değişti.")

    def start(self, parent_window=""):
        if self.state != "new":
            raise RuntimeError("Portal oturumu zaten kullanılıyor.")
        self.state = "creating"
        self.parent_window = parent_window
        try:
            self._request("CreateSession", (), "a{sv}", self._created)
        except Exception as error:
            self._fail(str(error))

    def _created(self, results):
        self.session = str(results["session_handle"])
        self.session_match = self.bus.add_signal_receiver(
            self._session_closed, signal_name="Closed", dbus_interface=SESSION,
            bus_name=BUS_NAME, path=self.session)
        self.state = "selecting"
        self._request("SelectDevices", (self.session,), "oa{sv}", self._selected)

    def _selected(self, _results):
        if self.select_screens:
            self.state = "selecting-screens"
            self._request("SelectSources", (self.session,), "oa{sv}", self._screens_selected, SCREENCAST)
            return
        self._screens_selected(_results)

    def _screens_selected(self, _results):
        self.state = "starting"
        self._request("Start", (self.session, self.parent_window), "osa{sv}", self._started)

    def _started(self, results):
        devices = int(results.get("devices", 0))
        if not devices & 2:
            raise RuntimeError("Fare kontrol izni verilmedi.")
        if self.on_restore_token is not None and results.get("restore_token"):
            self.on_restore_token(str(results["restore_token"]))
        self.pointer = PortalPointer(self.proxy, self.session, results.get("streams", ()),
                                     keyboard=bool(devices & 1))
        self.state = "ready"
        self.on_ready(self.pointer)

    def _session_closed(self, _details):
        if self.state == "closed":
            return
        # Portal already revoked access; attempting button release now fails.
        if self.pointer:
            self.pointer.closed = True
        self.session = None
        self.close()
        self.on_closed()

    def _fail(self, message):
        self.close()
        self.on_error(message)

    def close(self):
        if self.state == "closed":
            return
        self.state = "closed"
        if self.request_match:
            self.request_match.remove()
            self.request_match = None
        if self.session_match:
            self.session_match.remove()
            self.session_match = None
        if self.pointer:
            try:
                self.pointer.close()
            except Exception:
                pass
        for path, interface in ((self.request_path, REQUEST), (self.session, SESSION)):
            if path:
                try:
                    self.bus.get_object(BUS_NAME, path).get_dbus_method("Close", interface)()
                except Exception:
                    pass
        self.request_path = self.session = None
