using System;

// Fixed-size payloads are intended for an authenticated stream. This codec
// does not establish a connection or authenticate the sender.
static class MouseProtocol {
    public const int Size = 13;
    public const byte Relative = 1, Absolute = 2, Button = 3, Wheel = 4, ReleaseAll = 5, Heartbeat = 6, ReturnEdge = 7, ReturnEnd = 8, LogicalAbsolute = 9, Key = 10;
    public struct Event {
        public byte Kind; public int X, Y, Value;
        public Event(byte kind, int x, int y, int value) { Kind=kind; X=x; Y=y; Value=value; }
    }
    static bool In(int x, int min, int max) { return x >= min && x <= max; }
    public static void Validate(Event e) {
        if(e.Kind==ReturnEdge && In(e.X,1,4) && In(e.Y,-100000,100000) && In(e.Value,-100000,100000))return;
        if(e.Kind==ReturnEnd && In(e.X,-100000,100000) && e.Y==0 && e.Value==0)return;
        if(e.Kind==LogicalAbsolute && In(e.X,-100000,100000) && In(e.Y,-100000,100000) && e.Value==0)return;
        if (e.Value == 0 && (
            (e.Kind == Relative && In(e.X,-32767,32767) && In(e.Y,-32767,32767)) ||
            (e.Kind == Absolute && In(e.X,0,65535) && In(e.Y,0,65535)) ||
            (e.Kind == Button && In(e.X,1,5) && In(e.Y,0,1)) ||
            (e.Kind == Wheel && In(e.X,-12000,12000) && In(e.Y,-12000,12000)) ||
            (e.Kind == Key && In(e.X,1,767) && In(e.Y,0,1)) ||
            ((e.Kind == ReleaseAll || e.Kind == Heartbeat) && e.X == 0 && e.Y == 0))) return;
        throw new ArgumentException("Invalid mouse event");
    }
    static void WriteInt(byte[] b, int offset, int value) {
        unchecked { b[offset]=(byte)(value>>24); b[offset+1]=(byte)(value>>16); b[offset+2]=(byte)(value>>8); b[offset+3]=(byte)value; }
    }
    static int ReadInt(byte[] b, int offset) {
        return unchecked((int)(((uint)b[offset]<<24)|((uint)b[offset+1]<<16)|((uint)b[offset+2]<<8)|b[offset+3]));
    }
    public static byte[] Encode(Event e) {
        Validate(e); var b=new byte[Size]; b[0]=e.Kind;
        WriteInt(b,1,e.X); WriteInt(b,5,e.Y); WriteInt(b,9,e.Value); return b;
    }
    public static Event Decode(byte[] b) {
        if (b == null || b.Length != Size) throw new ArgumentException("Invalid mouse event length");
        var e=new Event(b[0],ReadInt(b,1),ReadInt(b,5),ReadInt(b,9)); Validate(e); return e;
    }
}
