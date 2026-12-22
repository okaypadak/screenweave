using System.Collections.Generic;

// Maps Windows PS/2 Set 1 (scancode, extended) pairs to Linux evdev keycodes
// and back. Physical keycodes avoid layout mismatches across Turkish/US setups.
static class KeyMap {
    public struct ScanCode {
        public readonly ushort Code;
        public readonly bool Extended;
        public ScanCode(ushort code, bool extended) { Code = code; Extended = extended; }
    }

    static readonly Dictionary<int, int> ToEvdevMap = new Dictionary<int, int>();
    static readonly Dictionary<int, ScanCode> ToScanMap = new Dictionary<int, ScanCode>();

    static int Key(ushort scan, bool extended) { return (extended ? 0x10000 : 0) | scan; }

    static void Add(ushort scan, bool extended, int evdev) {
        int key = Key(scan, extended);
        if (!ToEvdevMap.ContainsKey(key)) ToEvdevMap[key] = evdev;
        if (!ToScanMap.ContainsKey(evdev)) ToScanMap[evdev] = new ScanCode(scan, extended);
    }

    static KeyMap() {
        // Main non-extended block (0x01..0x53 matches Linux evdev 1..83 directly)
        for (ushort code = 0x01; code <= 0x53; code++) Add(code, false, code);

        // ISO / extra keys & F11/F12
        Add(0x56, false, 86);   // KEY_102ND (< > |)
        Add(0x57, false, 87);   // KEY_F11
        Add(0x58, false, 88);   // KEY_F12

        // Extended keys (0xE0 prefix)
        Add(0x1C, true, 96);    // KEY_KPENTER
        Add(0x1D, true, 97);    // KEY_RIGHTCTRL
        Add(0x35, true, 98);    // KEY_KPSLASH
        Add(0x37, true, 99);    // KEY_SYSRQ (PrintScreen)
        Add(0x38, true, 100);   // KEY_RIGHTALT (AltGr)
        Add(0x47, true, 102);   // KEY_HOME
        Add(0x48, true, 103);   // KEY_UP
        Add(0x49, true, 104);   // KEY_PAGEUP
        Add(0x4B, true, 105);   // KEY_LEFT
        Add(0x4D, true, 106);   // KEY_RIGHT
        Add(0x4F, true, 107);   // KEY_END
        Add(0x50, true, 108);   // KEY_DOWN
        Add(0x51, true, 109);   // KEY_PAGEDOWN
        Add(0x52, true, 110);   // KEY_INSERT
        Add(0x53, true, 111);   // KEY_DELETE
        Add(0x5B, true, 125);   // KEY_LEFTMETA (Left Win)
        Add(0x5C, true, 126);   // KEY_RIGHTMETA (Right Win)
        Add(0x5D, true, 127);   // KEY_COMPOSE (Menu/Apps)

        // Common special cases
        Add(0x54, false, 99);   // SysRq fallback -> KEY_SYSRQ
        Add(0x45, false, 69);   // NumLock (already covered by loop, explicit for clarity)
    }

    public static bool TryToEvdev(uint scanCode, bool extended, out int evdev) {
        // Windows emits a fake LeftCtrl (scan 0x21D) before RightAlt for AltGr on
        // Turkish and other European layouts; skip it so AltGr behaves properly.
        if (scanCode == 0x21D) { evdev = 0; return false; }
        return ToEvdevMap.TryGetValue(Key((ushort)(scanCode & 0xFFFF), extended), out evdev);
    }

    public static bool TryToScanCode(int evdev, out ScanCode scanCode) {
        return ToScanMap.TryGetValue(evdev, out scanCode);
    }
}
