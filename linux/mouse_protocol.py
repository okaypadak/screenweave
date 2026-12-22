"""ScreenWeave mouse event payloads; transport authentication is separate."""
import struct

PACKET = struct.Struct(">Biii")
RELATIVE, ABSOLUTE, BUTTON, WHEEL, RELEASE_ALL, HEARTBEAT = range(1, 7)
RETURN_EDGE, RETURN_END = 7, 8
LOGICAL_ABSOLUTE = 9
KEY = 10


def validate(kind, x, y, value):
    if kind == RELATIVE and -32767 <= x <= 32767 and -32767 <= y <= 32767 and value == 0:
        return
    if kind == ABSOLUTE and 0 <= x <= 65535 and 0 <= y <= 65535 and value == 0:
        return
    if kind == BUTTON and 1 <= x <= 5 and y in (0, 1) and value == 0:
        return
    if kind == WHEEL and -12000 <= x <= 12000 and -12000 <= y <= 12000 and value == 0:
        return
    if kind in (RELEASE_ALL, HEARTBEAT) and x == y == value == 0:
        return
    if kind == RETURN_EDGE and 1 <= x <= 4 and -100000 <= y <= 100000 and -100000 <= value <= 100000:
        return
    if kind == RETURN_END and -100000 <= x <= 100000 and y == value == 0:
        return
    if kind == LOGICAL_ABSOLUTE and -100000 <= x <= 100000 and -100000 <= y <= 100000 and value == 0:
        return
    if kind == KEY and 1 <= x <= 767 and y in (0, 1) and value == 0:
        return
    raise ValueError("Invalid mouse event")


def encode(kind, x=0, y=0, value=0):
    validate(kind, x, y, value)
    return PACKET.pack(kind, x, y, value)


def decode(data):
    if len(data) != PACKET.size:
        raise ValueError("Invalid mouse event length")
    event = PACKET.unpack(data)
    validate(*event)
    return event
