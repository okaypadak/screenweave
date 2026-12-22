import unittest
from portal_session import PortalSession, DESKTOP


class Match:
    def __init__(self, callback):
        self.callback, self.removed = callback, False

    def remove(self):
        self.removed = True


class FakeProxy:
    def __init__(self, bus):
        self.bus = bus

    def get_dbus_method(self, method, interface):
        self.bus.interfaces.append((method, interface))
        def invoke(*args, **kwargs):
            self.bus.calls.append((method, args, kwargs))
            if method == "Close":
                return None
            token = args[-1]["handle_token"]
            return DESKTOP + "/request/1_42/" + token
        return invoke


class FakeBus:
    def __init__(self):
        self.calls, self.matches, self.interfaces = [], [], []
        self.proxy = FakeProxy(self)

    def get_unique_name(self):
        return ":1.42"

    def get_object(self, _name, _path):
        return self.proxy

    def add_signal_receiver(self, callback, **kwargs):
        match = Match(callback)
        self.matches.append((match, kwargs))
        return match

    def respond(self, code, values):
        matches = [item for item, kw in self.matches if kw["signal_name"] == "Response" and not item.removed]
        assert len(matches) == 1
        matches[0].callback(code, values)


class PortalSessionTests(unittest.TestCase):
    def setUp(self):
        self.bus, self.ready, self.errors, self.closed = FakeBus(), [], [], []
        self.session = PortalSession(self.bus, self.ready.append, self.errors.append,
                                     lambda: self.closed.append(True), uint32=int)

    def test_pointer_permission_lifecycle(self):
        self.session.start()
        self.bus.respond(0, {"session_handle": "/session/example"})
        self.assertEqual(self.bus.calls[-1][0], "SelectDevices")
        self.assertEqual(self.bus.calls[-1][1][-1]["types"], 3)
        self.bus.respond(0, {})
        self.assertEqual(self.bus.calls[-1][0], "Start")
        self.bus.respond(0, {"devices": 2})
        self.assertEqual(self.session.state, "ready")
        self.assertFalse(self.ready[0].keyboard)
        self.assertEqual(len(self.ready), 1)
        self.session.close()
        self.assertEqual(self.session.state, "closed")
        self.assertTrue(any(call[0] == "Close" for call in self.bus.calls))
        self.assertEqual(self.errors, [])

    def test_rejection_and_missing_pointer_permission(self):
        self.session.start()
        self.bus.respond(1, {})
        self.assertEqual(self.session.state, "closed")
        self.assertEqual(len(self.errors), 1)
        bus, errors = FakeBus(), []
        session = PortalSession(bus, lambda _pointer: self.fail(), errors.append, uint32=int)
        session.start()
        bus.respond(0, {"session_handle": "/session/example"})
        bus.respond(0, {})
        bus.respond(0, {"devices": 1})
        self.assertEqual(session.state, "closed")
        self.assertEqual(len(errors), 1)

    def test_cancel_closes_request_and_ignores_late_response(self):
        self.session.start()
        match = self.bus.matches[-1][0]
        self.session.close()
        match.callback(0, {"session_handle": "/session/late"})
        self.assertEqual(self.session.state, "closed")
        self.assertFalse(self.ready)
        self.assertTrue(any(call[0] == "Close" for call in self.bus.calls))

    def test_opt_in_screen_sources_before_start(self):
        bus, ready, errors = FakeBus(), [], []
        session = PortalSession(bus, ready.append, errors.append, uint32=int, select_screens=True)
        session.start()
        bus.respond(0, {"session_handle": "/session/example"})
        bus.respond(0, {})
        self.assertEqual(bus.interfaces[-1], ("SelectSources", "org.freedesktop.portal.ScreenCast"))
        self.assertEqual(bus.calls[-1][1][-1]["types"], 1)
        self.assertTrue(bus.calls[-1][1][-1]["multiple"])
        bus.respond(0, {})
        bus.respond(0, {"devices": 2, "streams": [(12, {"position": (0, 0), "size": (100, 80)})]})
        self.assertEqual(session.state, "ready")
        self.assertEqual(ready[0].streams, [(12, 0, 0, 100, 80)])
        self.assertFalse(errors)

    def test_persist_mode_and_restore_token(self):
        bus, ready, errors, tokens = FakeBus(), [], [], []
        session = PortalSession(
            bus,
            ready.append,
            errors.append,
            uint32=int,
            persist_mode=2,
            restore_token="old-token",
            on_restore_token=tokens.append,
        )
        session.start()
        bus.respond(0, {"session_handle": "/session/example"})
        options = bus.calls[-1][1][-1]
        self.assertEqual(options["types"], 3)
        self.assertEqual(options["persist_mode"], 2)
        self.assertEqual(options["restore_token"], "old-token")
        bus.respond(0, {})
        bus.respond(0, {"devices": 3, "restore_token": "new-token"})
        self.assertEqual(tokens, ["new-token"])
        self.assertEqual(session.state, "ready")
        self.assertTrue(ready[0].keyboard)
        self.assertFalse(errors)


if __name__ == "__main__":
    unittest.main()
