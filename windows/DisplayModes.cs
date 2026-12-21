using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

// DEVMODE values are kept as returned by the display driver, including rotation
// and position. A test call precedes every change.
static class DisplayModes {
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    public struct Mode {
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string deviceName;
        public short specVersion, driverVersion, size, driverExtra;
        public int fields, x, y, orientation, fixedOutput;
        public short color, duplex, yResolution, ttOption, collate;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string formName;
        public short logPixels;
        public int bitsPerPixel, width, height, displayFlags, frequency;
        public int icmMethod, icmIntent, mediaType, ditherType, reserved1, reserved2;
        public int panningWidth, panningHeight;
        public override string ToString() {
            return width + " × " + height + " · " + frequency + " Hz · " + bitsPerPixel + " bit";
        }
    }
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern bool EnumDisplaySettings(string device, int number, ref Mode mode);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern int ChangeDisplaySettingsEx(string device, ref Mode mode, IntPtr window, int flags, IntPtr param);
    static Mode NewMode() { return new Mode { size = (short)Marshal.SizeOf(typeof(Mode)) }; }
    public static Mode Current(string device) {
        var mode = NewMode();
        if (!EnumDisplaySettings(device, -1, ref mode)) throw new InvalidOperationException("Ekran ayarları okunamadı.");
        return mode;
    }
    public static List<Mode> Available(string device) {
        var modes = new List<Mode>();
        for (int i = 0; ; i++) {
            var mode = NewMode();
            if (!EnumDisplaySettings(device, i, ref mode)) break;
            if (mode.width > 0 && mode.height > 0 && mode.bitsPerPixel >= 16) modes.Add(mode);
        }
        return modes;
    }
    public static void Apply(string device, Mode requested, bool persist) {
        // Preserve the current desktop position and orientation, not the values
        // returned while enumerating the target resolution.
        var current = Current(device);
        requested.x = current.x; requested.y = current.y;
        requested.orientation = current.orientation;
        requested.fields = 0x20 | 0x80 | 0x40000 | 0x80000 | 0x100000 | 0x400000;
        int result = ChangeDisplaySettingsEx(device, ref requested, IntPtr.Zero, 2, IntPtr.Zero); // CDS_TEST
        if (result != 0) throw new InvalidOperationException("Bu ekran modu desteklenmiyor (" + result + ").");
        result = ChangeDisplaySettingsEx(device, ref requested, IntPtr.Zero, persist ? 1 : 0, IntPtr.Zero);
        if (result != 0) throw new InvalidOperationException("Ekran ayarı değiştirilemedi (" + result + ").");
    }
}
