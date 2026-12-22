using System;
using System.IO;
using System.Net;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Windows.Forms;

// Bidirectional plain-text clipboard sync over the paired TLS endpoint.
// Echo loops are prevented by tracking the SHA-256 hash of the last synced text.
sealed class ClipboardSync : NativeWindow, IDisposable {
    public static readonly byte[] PutRequest = Encoding.ASCII.GetBytes("ScreenWeave.ClipboardPut.v1.....");
    public const int MaxBytes = 1048576;
    public const byte AckByte = 8;

    const int WmClipboardUpdate = 0x031D;

    [DllImport("user32.dll", SetLastError = true)]
    static extern bool AddClipboardFormatListener(IntPtr hwnd);
    [DllImport("user32.dll", SetLastError = true)]
    static extern bool RemoveClipboardFormatListener(IntPtr hwnd);

    static readonly object HashGate = new object();
    static byte[] lastHash;

    readonly Action<string> onLocalCopy;
    readonly int owner = Thread.CurrentThread.ManagedThreadId;
    bool listening;
    bool disposed;

    public static byte[] HashText(string text) {
        using (var sha = SHA256.Create()) {
            return sha.ComputeHash(Encoding.UTF8.GetBytes(text ?? ""));
        }
    }

    public static bool IsSameHash(byte[] a, byte[] b) {
        if (a == null || b == null || a.Length != b.Length) return false;
        int diff = 0;
        for (int i = 0; i < a.Length; i++) diff |= a[i] ^ b[i];
        return diff == 0;
    }

    public static bool RememberHashIfNew(string text) {
        byte[] hash = HashText(text);
        lock (HashGate) {
            if (IsSameHash(lastHash, hash)) return false;
            lastHash = hash;
            return true;
        }
    }

    public static void RememberHash(string text) {
        byte[] hash = HashText(text);
        lock (HashGate) {
            lastHash = hash;
        }
    }

    public static byte[] EncodePayload(string text) {
        if (text == null) throw new ArgumentNullException("text");
        byte[] utf8 = Encoding.UTF8.GetBytes(text);
        if (utf8.Length == 0 || utf8.Length > MaxBytes)
            throw new InvalidDataException("Pano metni boyutu geçersiz.");
        return utf8;
    }

    public static string DecodePayload(byte[] data) {
        if (data == null || data.Length == 0 || data.Length > MaxBytes)
            throw new InvalidDataException("Pano metni boyutu geçersiz.");
        return new UTF8Encoding(false, true).GetString(data);
    }

    public static void ApplyRemote(Control dispatcher, string text) {
        if (string.IsNullOrEmpty(text)) return;
        RememberHash(text);
        if (dispatcher == null || dispatcher.IsDisposed || !dispatcher.IsHandleCreated) return;
        try {
            dispatcher.BeginInvoke((Action)delegate {
                try {
                    Clipboard.SetText(text, TextDataFormat.UnicodeText);
                } catch (Exception) { }
            });
        } catch (InvalidOperationException) { }
    }

    public static void SendAsync(string text) {
        if (string.IsNullOrEmpty(text)) return;
        byte[] payload;
        try { payload = EncodePayload(text); }
        catch (Exception) { return; }
        var pairing = SetupConfig.LoadLinuxPairing();
        if (pairing == null) return;
        ThreadPool.QueueUserWorkItem(delegate {
            try {
                using (var conn = PairedConnection.Connect(pairing, PutRequest)) {
                    byte[] len = BitConverter.GetBytes(IPAddress.HostToNetworkOrder(payload.Length));
                    conn.Stream.Write(len, 0, 4);
                    conn.Stream.Write(payload, 0, payload.Length);
                    conn.Stream.Flush();
                    conn.Stream.ReadByte();
                }
            } catch (Exception) { }
        });
    }

    public ClipboardSync(Action<string> sendCallback) {
        onLocalCopy = sendCallback ?? SendAsync;
        CreateHandle(new CreateParams { Caption = "ScreenWeave clipboard", Parent = new IntPtr(-3) });
        listening = AddClipboardFormatListener(Handle);
    }

    protected override void WndProc(ref Message m) {
        if (m.Msg == WmClipboardUpdate && !disposed) {
            try {
                if (Clipboard.ContainsText()) {
                    string text = Clipboard.GetText(TextDataFormat.UnicodeText);
                    if (!string.IsNullOrEmpty(text) && RememberHashIfNew(text)) {
                        onLocalCopy(text);
                    }
                }
            } catch (Exception) { }
        }
        base.WndProc(ref m);
    }

    public void Dispose() {
        if (disposed || Thread.CurrentThread.ManagedThreadId != owner) return;
        disposed = true;
        if (listening && Handle != IntPtr.Zero) {
            RemoveClipboardFormatListener(Handle);
            listening = false;
        }
        if (Handle != IntPtr.Zero) DestroyHandle();
    }
}
