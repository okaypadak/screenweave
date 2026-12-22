"""Coordinate portal capture signals, libei devices and a mouse sender.

The caller must deliver portal signals and libei events on the same thread.
Opening the portal, registering barriers, and dispatching its file descriptor
are the caller's responsibilities. No capture is started by importing this.
"""
from ei_mouse_forwarder import EiMouseForwarder


class CaptureCoordinator:
    def __init__(self, portal_session, client, ei):
        self.portal = portal_session
        self.ei = ei
        self.forwarder = EiMouseForwarder(client, ei.EventType)
        self.activation_id = None
        self.sequences = {}
        self.closed = False

    def activated(self, activation_id):
        if self.closed:
            raise RuntimeError("Capture session is closed")
        activation_id = int(activation_id)
        if self.activation_id == activation_id:
            return
        if self.activation_id is not None:
            # The transport may announce the new sequence before the portal
            # delivers its activation signal. Keep those announcements while
            # ending the old sequence.
            next_sequences = {device: sequence for device, sequence in self.sequences.items()
                              if sequence == activation_id}
            try:
                self.release()
            except Exception:
                try:
                    self.portal.release(activation_id)
                finally:
                    self.close()
                raise
            self.sequences.update(next_sequences)
        self.activation_id = activation_id
        self.forwarder.activate()

    def deactivated(self, activation_id):
        if self.closed or self.activation_id != int(activation_id):
            return
        try:
            self.forwarder.deactivate()
        finally:
            self.activation_id = None
            self.sequences.clear()

    def event(self, event):
        if self.closed:
            return
        kind, types = event.event_type, self.ei.EventType
        if kind == types.SEAT_ADDED:
            capabilities = (self.ei.DeviceCapability.POINTER,
                            self.ei.DeviceCapability.BUTTON,
                            self.ei.DeviceCapability.SCROLL)
            keyboard = getattr(self.ei.DeviceCapability, "KEYBOARD", None)
            if keyboard is not None:
                capabilities = capabilities + (keyboard,)
            event.seat.bind(capabilities)
        elif kind == types.DEVICE_START_EMULATING:
            self.sequences[event.device] = int(event.emulating_sequence)
        elif kind in (types.DEVICE_STOP_EMULATING, types.DEVICE_REMOVED, types.DEVICE_PAUSED):
            self.sequences.pop(event.device, None)
            if self.activation_id is not None:
                self.release()
        elif kind == types.DISCONNECT:
            self.close()
        elif self.activation_id is not None and self.sequences.get(event.device) == self.activation_id:
            try:
                self.forwarder.handle(event)
            except Exception:
                self.close()
                raise

    def release(self, cursor_position=None):
        if self.activation_id is None:
            return
        activation_id = self.activation_id
        # Release local capture even if the remote connection is already dead.
        try:
            self.forwarder.deactivate()
        finally:
            self.activation_id = None
            self.sequences.clear()
            if cursor_position is None:
                self.portal.release(activation_id)
            else:
                self.portal.release(activation_id, cursor_position=cursor_position)

    def close(self):
        if self.closed:
            return
        self.closed = True
        try:
            self.release()
        finally:
            try:
                self.forwarder.close()
            finally:
                self.portal.close()
