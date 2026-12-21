using System;
using System.IO;

// The owner must authenticate the stream before calling Receive and provide
// a timeout or close it on cancellation. This class never opens a listener.
static class MouseSession {
    public static void Receive(Stream stream, Action<MouseProtocol.Event> apply, IDisposable sink) {
        try {
            var packet = new byte[MouseProtocol.Size];
            while (true) {
                int offset = 0;
                while (offset < packet.Length) {
                    int count = stream.Read(packet, offset, packet.Length - offset);
                    if (count == 0) {
                        if (offset != 0) throw new EndOfStreamException("Truncated mouse event");
                        return;
                    }
                    offset += count;
                }
                apply(MouseProtocol.Decode(packet));
            }
        } finally { sink.Dispose(); }
    }
}
