using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

// Construct and dispose on a thread running a Windows message loop. The
// receiver callback must enqueue promptly; it must not perform network I/O.
// Merely constructing the application does not install this capture.
sealed class WindowsMouseCapture : NativeWindow, IDisposable {
    [StructLayout(LayoutKind.Sequential)]
    struct RawDevice { public ushort usagePage, usage; public uint flags; public IntPtr target; }
    [StructLayout(LayoutKind.Sequential)]
    struct RawHeader { public uint type, size; public IntPtr device, parameter; }
    [StructLayout(LayoutKind.Explicit, Size=24)]
    struct RawMouse {
        [FieldOffset(0)] public ushort flags;
        [FieldOffset(4)] public ushort buttons;
        [FieldOffset(6)] public ushort data;
        [FieldOffset(12)] public int x;
        [FieldOffset(16)] public int y;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct HookMouse { public int x, y; public uint data, flags, time; public IntPtr extra; }
    [StructLayout(LayoutKind.Sequential)]
    struct HookKey { public uint vk, scan, flags, time; public IntPtr extra; }
    delegate IntPtr HookProc(int code, IntPtr message, IntPtr data);
    [DllImport("user32.dll", SetLastError=true)] static extern bool RegisterRawInputDevices(RawDevice[] devices, uint count, uint size);
    [DllImport("user32.dll", SetLastError=true)] static extern uint GetRawInputData(IntPtr raw, uint command, IntPtr data, ref uint size, uint headerSize);
    [DllImport("user32.dll", SetLastError=true)] static extern IntPtr SetWindowsHookEx(int id, HookProc hook, IntPtr module, uint thread);
    [DllImport("user32.dll", SetLastError=true)] static extern bool UnhookWindowsHookEx(IntPtr hook);
    [DllImport("user32.dll")] static extern IntPtr CallNextHookEx(IntPtr hook, int code, IntPtr message, IntPtr data);
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int key);
    [DllImport("user32.dll")] static extern bool GetCursorPos(out Point point);
    [DllImport("user32.dll", SetLastError=true)] static extern bool SetCursorPos(int x,int y);
    const int WmInput=0x00ff, WhKeyboardLl=13, WhMouseLl=14;
    const int WmKeyDown=0x0100, WmKeyUp=0x0101, WmSysKeyDown=0x0104, WmSysKeyUp=0x0105;
    const uint RidInput=0x10000003, RidevInputSink=0x100, RidevRemove=1;
    readonly Action<MouseProtocol.Event> enqueue;
    readonly Action<Exception> failure;
    readonly int owner = Thread.CurrentThread.ManagedThreadId;
    readonly HookProc hookCallback;
    readonly HookProc keyHookCallback;
    IntPtr hook;
    IntPtr keyHook;
    bool forwarding, registered, disposed;
    Func<Point,int,int,Point?> edgeProbe;
    Action onActivated;
    Action onReturned;
    List<DisplayLayout.Display> layout;
    SharedVirtualPointer virtualPointer;
    readonly HashSet<int> forwardedButtons=new HashSet<int>();
    readonly HashSet<int> forwardedKeys=new HashSet<int>();
    long lastTransitionTicks;
    const long HandoffGraceMs=150;
    static bool ElapsedMs(long sinceTicks,long thresholdMs) {
        if(sinceTicks==0)return true;
        return (System.Diagnostics.Stopwatch.GetTimestamp()-sinceTicks)*1000L/System.Diagnostics.Stopwatch.Frequency>=thresholdMs;
    }

    public WindowsMouseCapture(Action<MouseProtocol.Event> enqueueEvent, Action<Exception> onFailure) {
        if(enqueueEvent==null || onFailure==null)throw new ArgumentNullException();
        enqueue=enqueueEvent;failure=onFailure;hookCallback=Hook;keyHookCallback=KeyboardHook;
        try {
            CreateHandle(new CreateParams { Caption="ScreenWeave raw mouse", Parent=new IntPtr(-3) });
            var devices=new[]{new RawDevice { usagePage=1, usage=2, flags=RidevInputSink, target=Handle }};
            if(!RegisterRawInputDevices(devices,1,(uint)Marshal.SizeOf(typeof(RawDevice)))) throw new Win32Exception(Marshal.GetLastWin32Error());
            registered=true;
            hook=SetWindowsHookEx(WhMouseLl,hookCallback,IntPtr.Zero,0);
            if(hook==IntPtr.Zero)throw new Win32Exception(Marshal.GetLastWin32Error());
            keyHook=SetWindowsHookEx(WhKeyboardLl,keyHookCallback,IntPtr.Zero,0);
            if(keyHook==IntPtr.Zero)throw new Win32Exception(Marshal.GetLastWin32Error());
        } catch { Dispose();throw; }
    }
    void CheckThread() { if(Thread.CurrentThread.ManagedThreadId!=owner)throw new InvalidOperationException("Fare yakalama aynı UI iş parçacığında yönetilmelidir."); }
    public void BeginForwarding() {
        CheckThread();
        if(disposed)throw new ObjectDisposedException("WindowsMouseCapture");
        if(!ButtonsReleased())throw new InvalidOperationException("Önce basılı fare düğmelerini bırakın.");
        forwarding=true;
    }
    static bool ButtonsReleased() {
        foreach(int key in new[]{1,2,4,5,6})if((GetAsyncKeyState(key)&0x8000)!=0)return false;
        return true;
    }
    public void Arm(Func<Point,int,int,Point?> probe,Action activated,Action returned,List<DisplayLayout.Display> screenLayout) {
        CheckThread();
        if(disposed)throw new ObjectDisposedException("WindowsMouseCapture");
        if(probe==null || activated==null || returned==null || screenLayout==null)throw new ArgumentNullException();
        edgeProbe=probe;onActivated=activated;onReturned=returned;layout=screenLayout;
    }
    public void EndForwarding() {
        CheckThread();
        if(!forwarding)return;
        forwarding=false;
        forwardedButtons.Clear();
        forwardedKeys.Clear();
        enqueue(new MouseProtocol.Event(MouseProtocol.ReleaseAll,0,0,0));
    }
    IntPtr KeyboardHook(int code, IntPtr message, IntPtr data) {
        if(code>=0 && forwarding){
            var key=(HookKey)Marshal.PtrToStructure(data,typeof(HookKey));
            // Do not intercept events injected by ScreenWeave or other apps.
            if((key.flags&0x10)==0){
                int msg=message.ToInt32();
                bool isDown=(msg==WmKeyDown || msg==WmSysKeyDown);
                bool isUp=(msg==WmKeyUp || msg==WmSysKeyUp);
                if(isDown || isUp){
                    bool extended=(key.flags&0x01)!=0;
                    int evdev;
                    if(KeyMap.TryToEvdev(key.scan,extended,out evdev)){
                        if(isDown)forwardedKeys.Add(evdev);else forwardedKeys.Remove(evdev);
                        try {
                            enqueue(new MouseProtocol.Event(MouseProtocol.Key,evdev,isDown?1:0,0));
                        } catch(Exception error) {
                            WallpaperServer.Log("capture-key-error "+error.GetType().Name+": "+error.Message);
                            forwarding=false;edgeProbe=null;try{failure(error);}catch{}
                        }
                        return new IntPtr(1);
                    }
                }
            }
        }
        return CallNextHookEx(keyHook,code,message,data);
    }
    IntPtr Hook(int code, IntPtr message, IntPtr data) {
        if(code>=0 && forwarding){
            var input=(HookMouse)Marshal.PtrToStructure(data,typeof(HookMouse));
            // Do not intercept events injected by ScreenWeave or other apps.
            if((input.flags&1)==0)return new IntPtr(1);
        }
        return CallNextHookEx(hook,code,message,data);
    }
    public static List<MouseProtocol.Event> Translate(ushort flags,ushort buttons,ushort data,int x,int y) {
        if((flags&1)!=0)throw new NotSupportedException("Mutlak giriş aygıtları henüz desteklenmiyor.");
        if(Math.Abs((long)x)>1000000 || Math.Abs((long)y)>1000000)throw new ArgumentOutOfRangeException("x", "Fare hareketi sınır dışında.");
        var events=new List<MouseProtocol.Event>();
        while(x!=0 || y!=0){
            int dx=Math.Max(-32767,Math.Min(32767,x)), dy=Math.Max(-32767,Math.Min(32767,y));
            events.Add(new MouseProtocol.Event(MouseProtocol.Relative,dx,dy,0)); x-=dx;y-=dy;
        }
        for(int button=1;button<=5;button++){
            int down=1<<((button-1)*2), up=down<<1;
            if((buttons&down)!=0)events.Add(new MouseProtocol.Event(MouseProtocol.Button,button,1,0));
            if((buttons&up)!=0)events.Add(new MouseProtocol.Event(MouseProtocol.Button,button,0,0));
        }
        int delta=unchecked((short)data);
        while(delta!=0 && (buttons&0xc00)!=0){
            int part=Math.Max(-12000,Math.Min(12000,delta));
            if((buttons&0x400)!=0)events.Add(new MouseProtocol.Event(MouseProtocol.Wheel,0,part,0));
            if((buttons&0x800)!=0)events.Add(new MouseProtocol.Event(MouseProtocol.Wheel,part,0,0));
            delta-=part;
        }
        foreach(var item in events)MouseProtocol.Validate(item);
        return events;
    }
    protected override void WndProc(ref Message message) {
        if(message.Msg==WmInput && (forwarding || edgeProbe!=null)){
            try {
                uint size=0, headerSize=(uint)Marshal.SizeOf(typeof(RawHeader));
                if(GetRawInputData(message.LParam,RidInput,IntPtr.Zero,ref size,headerSize)==uint.MaxValue || size<headerSize || size>4096)
                    throw new Win32Exception(Marshal.GetLastWin32Error());
                IntPtr buffer=Marshal.AllocHGlobal((int)size);
                try {
                    uint read=GetRawInputData(message.LParam,RidInput,buffer,ref size,headerSize);
                    if(read==uint.MaxValue)throw new Win32Exception(Marshal.GetLastWin32Error());
                    var header=(RawHeader)Marshal.PtrToStructure(buffer,typeof(RawHeader));
                    if(header.type==0 && read>=headerSize+24){
                        var mouse=(RawMouse)Marshal.PtrToStructure(IntPtr.Add(buffer,(int)headerSize),typeof(RawMouse));
                        if(!forwarding && edgeProbe!=null && (mouse.flags&1)==0 && ButtonsReleased() && ElapsedMs(lastTransitionTicks,HandoffGraceMs)){
                            Point cursor;
                            if(GetCursorPos(out cursor)){
                                Point? destination=edgeProbe(cursor,mouse.x,mouse.y);
                                if(destination.HasValue){
                                    virtualPointer=new SharedVirtualPointer(layout,destination.Value);
                                    Point ignored;
                                    // Carry initial crossing motion inward so we do not sit on the
                                    // 0px return boundary and immediately bounce back to Windows.
                                    int nudgeX=mouse.x==0?0:(mouse.x>0?Math.Max(mouse.x,4):Math.Min(mouse.x,-4));
                                    int nudgeY=mouse.y==0?0:(mouse.y>0?Math.Max(mouse.y,4):Math.Min(mouse.y,-4));
                                    if(nudgeX!=0 || nudgeY!=0)virtualPointer.Move(nudgeX,nudgeY,false,out ignored);
                                    Point entry=virtualPointer.LinuxPoint;
                                    BeginForwarding();
                                    lastTransitionTicks=System.Diagnostics.Stopwatch.GetTimestamp();
                                    WallpaperServer.Log("edge-enter cursor="+cursor.X+","+cursor.Y+" d="+mouse.x+","+mouse.y+" dest="+destination.Value.X+","+destination.Value.Y+" entry="+entry.X+","+entry.Y);
                                    enqueue(new MouseProtocol.Event(MouseProtocol.LogicalAbsolute,entry.X,entry.Y,0));
                                    onActivated();
                                }
                            }
                        }else if(forwarding){
                            foreach(var e in Translate(mouse.flags,mouse.buttons,mouse.data,mouse.x,mouse.y)){
                                if(virtualPointer!=null && e.Kind==MouseProtocol.Relative){
                                    Point local;
                                    bool allowReturn=forwardedButtons.Count==0 && ElapsedMs(lastTransitionTicks,HandoffGraceMs);
                                    if(virtualPointer.Move(e.X,e.Y,allowReturn,out local)){
                                        EndForwarding();
                                        virtualPointer=null;
                                        lastTransitionTicks=System.Diagnostics.Stopwatch.GetTimestamp();
                                        WallpaperServer.Log("edge-return local="+local.X+","+local.Y);
                                        if(!SetCursorPos(local.X,local.Y))throw new Win32Exception(Marshal.GetLastWin32Error());
                                        onReturned();
                                        break;
                                    }
                                    var point=virtualPointer.LinuxPoint;
                                    enqueue(new MouseProtocol.Event(MouseProtocol.LogicalAbsolute,point.X,point.Y,0));
                                }else{
                                    enqueue(e);
                                    if(e.Kind==MouseProtocol.Button){if(e.Y==1)forwardedButtons.Add(e.X);else forwardedButtons.Remove(e.X);}
                                }
                            }
                        }
                    }
                } finally { Marshal.FreeHGlobal(buffer); }
            } catch(Exception error) { WallpaperServer.Log("capture-wndproc-error "+error.GetType().Name+": "+error.Message); forwarding=false;edgeProbe=null;try{failure(error);}catch{} }
        }
        base.WndProc(ref message);
    }
    public void Dispose() {
        CheckThread();
        if(disposed)return;
        try { if(forwarding)EndForwarding(); }
        finally {
            disposed=true;forwarding=false;
            if(keyHook!=IntPtr.Zero){UnhookWindowsHookEx(keyHook);keyHook=IntPtr.Zero;}
            if(hook!=IntPtr.Zero){UnhookWindowsHookEx(hook);hook=IntPtr.Zero;}
            if(registered){RegisterRawInputDevices(new[]{new RawDevice { usagePage=1, usage=2, flags=RidevRemove }},1,(uint)Marshal.SizeOf(typeof(RawDevice)));registered=false;}
            if(Handle!=IntPtr.Zero)DestroyHandle();
        }
    }
}
