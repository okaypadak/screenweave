using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Drawing;
using System.Windows.Forms;

// Only invoked by an explicitly started and authenticated sharing session.
// No hooks are installed and no input is injected when the application starts.
sealed class MouseInput : IDisposable {
    [StructLayout(LayoutKind.Sequential)]
    struct Mouse { public int dx, dy; public uint data, flags, time; public UIntPtr extra; }
    [StructLayout(LayoutKind.Sequential)]
    struct Keyboard { public ushort vk, scan; public uint flags, time; public UIntPtr extra; }
    [StructLayout(LayoutKind.Sequential)]
    struct Hardware { public uint message; public ushort low, high; }
    [StructLayout(LayoutKind.Explicit)]
    struct Union { [FieldOffset(0)] public Mouse mouse; [FieldOffset(0)] public Keyboard keyboard; [FieldOffset(0)] public Hardware hardware; }
    [StructLayout(LayoutKind.Sequential)]
    struct Input { public uint type; public Union value; }
    [DllImport("user32.dll", SetLastError=true)]
    static extern uint SendInput(uint count, Input[] inputs, int size);
    [DllImport("user32.dll", SetLastError=true)]
    static extern bool GetCursorPos(out Point point);
    const uint Move=0x0001, LeftDown=0x0002, LeftUp=0x0004, RightDown=0x0008, RightUp=0x0010,
        MiddleDown=0x0020, MiddleUp=0x0040, XDown=0x0080, XUp=0x0100,
        Wheel=0x0800, HorizontalWheel=0x1000, VirtualDesk=0x4000, Absolute=0x8000;
    const uint KeyExtended=0x0001, KeyUp=0x0002, KeyScanCode=0x0008;
    readonly HashSet<int> pressed = new HashSet<int>();
    readonly HashSet<int> pressedKeys = new HashSet<int>();
    readonly Action<int,int> returnRequested;
    int returnEdge, returnLine, returnStart, returnEnd;
    bool hasReturnEdge, returnArmed, suspended;
    bool disposed;
    public MouseInput(Action<int,int> onReturn) { returnRequested=onReturn; }
    public static bool Crosses(Rectangle bounds, Point point, int dx, int dy, int edge, int line, int start, int end, out Point result) {
        result=point;
        if(edge==1 && bounds.Left==line && dx<0 && (long)point.X+dx<line) {
            int y=Math.Max(start,Math.Min(end,point.Y+dy));
            if(point.Y<start || point.Y>end)return false;
            result=new Point(line,y);return true;
        }
        if(edge==2 && bounds.Right-1==line && dx>0 && (long)point.X+dx>line) {
            int y=Math.Max(start,Math.Min(end,point.Y+dy));
            if(point.Y<start || point.Y>end)return false;
            result=new Point(line,y);return true;
        }
        if(edge==3 && bounds.Top==line && dy<0 && (long)point.Y+dy<line) {
            int x=Math.Max(start,Math.Min(end,point.X+dx));
            if(point.X<start || point.X>end)return false;
            result=new Point(x,line);return true;
        }
        if(edge==4 && bounds.Bottom-1==line && dy>0 && (long)point.Y+dy>line) {
            int x=Math.Max(start,Math.Min(end,point.X+dx));
            if(point.X<start || point.X>end)return false;
            result=new Point(x,line);return true;
        }
        return false;
    }
    static Input Make(uint flags, int x, int y, uint data) {
        return new Input { type=0, value=new Union { mouse=new Mouse { dx=x, dy=y, data=data, flags=flags } } };
    }
    static Input MakeKey(ushort scan, bool extended, bool down) {
        uint flags = KeyScanCode | (extended ? KeyExtended : 0u) | (down ? 0u : KeyUp);
        return new Input { type=1, value=new Union { keyboard=new Keyboard { vk=0, scan=scan, flags=flags } } };
    }
    static Input Button(int button, bool down) {
        switch(button) {
            case 1: return Make(down ? LeftDown : LeftUp,0,0,0);
            case 2: return Make(down ? RightDown : RightUp,0,0,0);
            case 3: return Make(down ? MiddleDown : MiddleUp,0,0,0);
            default: return Make(down ? XDown : XUp,0,0,(uint)(button-3));
        }
    }
    static void Send(Input input) {
        if (SendInput(1,new[] { input },Marshal.SizeOf(typeof(Input))) != 1)
            throw new Win32Exception(Marshal.GetLastWin32Error(), "Fare olayı gönderilemedi.");
    }
    public void Apply(MouseProtocol.Event e) {
        if (disposed) throw new ObjectDisposedException("MouseInput");
        MouseProtocol.Validate(e);
        if(e.Kind==MouseProtocol.ReturnEdge){returnEdge=e.X;returnLine=e.Y;returnStart=e.Value;hasReturnEdge=true;returnArmed=false;suspended=false;return;}
        if(e.Kind==MouseProtocol.ReturnEnd){
            if(!hasReturnEdge || e.X<returnStart)throw new ArgumentException("Geçersiz dönüş aralığı");
            returnEnd=e.X;returnArmed=true;hasReturnEdge=false;return;
        }
        if(suspended && e.Kind!=MouseProtocol.ReleaseAll && e.Kind!=MouseProtocol.Heartbeat)return;
        switch(e.Kind) {
            case MouseProtocol.Relative:
                Point point, crossing;
                if(returnArmed && GetCursorPos(out point) && Crosses(Screen.FromPoint(point).Bounds,point,e.X,e.Y,
                        returnEdge,returnLine,returnStart,returnEnd,out crossing)){
                    Release();suspended=true;returnArmed=false;
                    returnRequested(crossing.X,crossing.Y);
                } else Send(Make(Move,e.X,e.Y,0));
                break;
            case MouseProtocol.Absolute: Send(Make(Move|Absolute|VirtualDesk,e.X,e.Y,0)); break;
            case MouseProtocol.Button:
                if ((e.Y == 1) == pressed.Contains(e.X)) break;
                Send(Button(e.X,e.Y == 1));
                if (e.Y == 1) pressed.Add(e.X); else pressed.Remove(e.X);
                break;
            case MouseProtocol.Wheel:
                if(e.X != 0) Send(Make(HorizontalWheel,0,0,unchecked((uint)e.X)));
                if(e.Y != 0) Send(Make(Wheel,0,0,unchecked((uint)e.Y)));
                break;
            case MouseProtocol.Key:
                KeyMap.ScanCode scan;
                if(!KeyMap.TryToScanCode(e.X, out scan)) break;
                if(e.Y == 1) {
                    Send(MakeKey(scan.Code, scan.Extended, true));
                    pressedKeys.Add(e.X);
                } else if(pressedKeys.Contains(e.X)) {
                    Send(MakeKey(scan.Code, scan.Extended, false));
                    pressedKeys.Remove(e.X);
                }
                break;
            case MouseProtocol.ReleaseAll: Release(); break;
        }
    }
    void Release() {
        // Remove each button/key only after the corresponding event succeeds.
        foreach(int button in new List<int>(pressed)) { Send(Button(button,false)); pressed.Remove(button); }
        foreach(int key in new List<int>(pressedKeys)) {
            KeyMap.ScanCode scan;
            if(KeyMap.TryToScanCode(key, out scan)) Send(MakeKey(scan.Code, scan.Extended, false));
            pressedKeys.Remove(key);
        }
    }
    public void Dispose() { if(!disposed) { try { Release(); } finally { disposed=true; } } }
}
