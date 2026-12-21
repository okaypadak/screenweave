"""Consume mouse events from an already authenticated stream."""
import mouse_protocol


def receive(stream, sink):
    """Read complete fixed-size events and always release the input sink.

    Authentication, timeouts and closing the stream belong to the caller.
    A truncated or invalid event terminates the session with an exception.
    """
    try:
        while True:
            data = bytearray()
            while len(data) < mouse_protocol.PACKET.size:
                chunk = stream.read(mouse_protocol.PACKET.size - len(data))
                if not chunk:
                    if data:
                        raise EOFError("Truncated mouse event")
                    return
                data.extend(chunk)
            sink.apply(mouse_protocol.decode(data))
    finally:
        sink.close()
