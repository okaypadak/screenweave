using System;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;

static class SetupConfig {
    public const string RoleServer = "server";
    public const string RoleClient = "client";

    static string PathFor(string name) {
        return Path.Combine(Panorama.Root, name);
    }

    static void WriteAtomic(string path, byte[] data) {
        string temp = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try {
            File.WriteAllBytes(temp, data);
            if (File.Exists(path)) File.Replace(temp, path, null);
            else File.Move(temp, path);
        } finally {
            if (File.Exists(temp)) File.Delete(temp);
        }
    }

    public static string NormalizeRole(string role) {
        if (string.IsNullOrWhiteSpace(role)) return "";
        string value = role.Trim().ToLowerInvariant();
        if (value == RoleServer || value == RoleClient) return value;
        throw new ArgumentException("Geçersiz rol.");
    }

    public static string LoadRole(string root = null) {
        string path = Path.Combine(root ?? Panorama.Root, "role.txt");
        if (!File.Exists(path)) return "";
        try {
            return NormalizeRole(File.ReadAllText(path, Encoding.UTF8));
        } catch (ArgumentException) {
            return "";
        } catch (IOException) {
            return "";
        }
    }

    public static void SaveRole(string role, string root = null) {
        string normalized = NormalizeRole(role);
        string dir = root ?? Panorama.Root;
        Directory.CreateDirectory(dir);
        string path = Path.Combine(dir, "role.txt");
        if (string.IsNullOrEmpty(normalized)) {
            if (File.Exists(path)) File.Delete(path);
            return;
        }
        WriteAtomic(path, new UTF8Encoding(false).GetBytes(normalized));
    }

    public static string SavedLocalIPv4() {
        string path = PathFor("bind.txt");
        if (!File.Exists(path)) return "";
        try { return File.ReadAllText(path).Trim(); }
        catch (IOException) { return ""; }
    }

    public static string SavedPeerIPv4() {
        string path = PathFor("peer.txt");
        if (!File.Exists(path)) return "";
        try { return File.ReadAllText(path).Trim(); }
        catch (IOException) { return ""; }
    }

    static bool IsUsableLanIPv4(IPAddress ip) {
        if (ip == null || ip.AddressFamily != AddressFamily.InterNetwork) return false;
        if (IPAddress.IsLoopback(ip) || ip.Equals(IPAddress.Any)) return false;
        byte[] b = ip.GetAddressBytes();
        if (b[0] == 169 && b[1] == 254) return false; // APIPA
        return true;
    }

    public static List<string> DetectLocalIPv4s() {
        var ranked = new List<KeyValuePair<int, string>>();
        var seen = new HashSet<string>(StringComparer.Ordinal);
        try {
            foreach (var nic in NetworkInterface.GetAllNetworkInterfaces()) {
                if (nic.OperationalStatus != OperationalStatus.Up) continue;
                if (nic.NetworkInterfaceType == NetworkInterfaceType.Loopback ||
                    nic.NetworkInterfaceType == NetworkInterfaceType.Tunnel) continue;
                IPInterfaceProperties props;
                try { props = nic.GetIPProperties(); }
                catch (NetworkInformationException) { continue; }

                bool hasGateway = false;
                foreach (var gw in props.GatewayAddresses) {
                    if (gw.Address != null && gw.Address.AddressFamily == AddressFamily.InterNetwork &&
                        !gw.Address.Equals(IPAddress.Any)) {
                        hasGateway = true;
                        break;
                    }
                }
                int score = hasGateway ? 0 : 10;
                if (nic.NetworkInterfaceType == NetworkInterfaceType.Wireless80211 ||
                    nic.NetworkInterfaceType == NetworkInterfaceType.Ethernet) {
                    score += 0;
                } else {
                    score += 5;
                }
                string desc = (nic.Description ?? "") + " " + (nic.Name ?? "");
                if (desc.IndexOf("virtual", StringComparison.OrdinalIgnoreCase) >= 0 ||
                    desc.IndexOf("vethernet", StringComparison.OrdinalIgnoreCase) >= 0 ||
                    desc.IndexOf("vmware", StringComparison.OrdinalIgnoreCase) >= 0 ||
                    desc.IndexOf("virtualbox", StringComparison.OrdinalIgnoreCase) >= 0 ||
                    desc.IndexOf("wsl", StringComparison.OrdinalIgnoreCase) >= 0 ||
                    desc.IndexOf("hyper-v", StringComparison.OrdinalIgnoreCase) >= 0) {
                    score += 20;
                }
                foreach (var uni in props.UnicastAddresses) {
                    if (!IsUsableLanIPv4(uni.Address)) continue;
                    string text = uni.Address.ToString();
                    if (seen.Add(text)) ranked.Add(new KeyValuePair<int, string>(score, text));
                }
            }
        } catch (NetworkInformationException) { }

        ranked.Sort(delegate(KeyValuePair<int, string> a, KeyValuePair<int, string> b) {
            int cmp = a.Key.CompareTo(b.Key);
            return cmp != 0 ? cmp : StringComparer.Ordinal.Compare(a.Value, b.Value);
        });
        var result = new List<string>(ranked.Count);
        foreach (var pair in ranked) result.Add(pair.Value);
        return result;
    }

    public static string DefaultLocalIPv4() {
        string saved = SavedLocalIPv4();
        if (!string.IsNullOrEmpty(saved)) return saved;
        var detected = DetectLocalIPv4s();
        return detected.Count > 0 ? detected[0] : "";
    }

    public static string LinuxPairingPath {
        get { return PathFor("linux-server.dpapi"); }
    }

    public static PairedConnection.Pairing LoadLinuxPairing() {
        if (!File.Exists(LinuxPairingPath)) return null;
        try {
            byte[] raw = ProtectedData.Unprotect(File.ReadAllBytes(LinuxPairingPath), null, DataProtectionScope.CurrentUser);
            return PairedConnection.Parse(Encoding.UTF8.GetString(raw));
        } catch (Exception ex) {
            if (ex is IOException || ex is CryptographicException || ex is ArgumentException || ex is FormatException) return null;
            throw;
        }
    }

    public static string CleanPairingInput(string text) {
        if (string.IsNullOrWhiteSpace(text)) return "";
        var cleaned = new List<string>();
        foreach (string rawLine in text.Replace("\r\n", "\n").Split('\n')) {
            string trimmed = rawLine.Trim();
            if (trimmed.Length > 0) cleaned.Add(trimmed);
        }
        return string.Join("\n", cleaned.ToArray());
    }

    public static PairedConnection.Pairing SaveLinuxPairing(string text) {
        var parsed = PairedConnection.Parse(CleanPairingInput(text));
        string normalized = parsed.Address + "\r\n" + parsed.Port + "\r\n" +
            Convert.ToBase64String(parsed.Pin) + "\r\n" +
            Convert.ToBase64String(parsed.Token) + "\r\n";
        byte[] protectedData = ProtectedData.Protect(Encoding.UTF8.GetBytes(normalized), null, DataProtectionScope.CurrentUser);
        WriteAtomic(LinuxPairingPath, protectedData);
        return parsed;
    }

    public static bool HasSavedLayout() {
        if (!File.Exists(DisplayLayout.FilePath)) return false;
        try {
            DisplayLayout.Load();
            return true;
        } catch (Exception ex) {
            if (ex is IOException || ex is ArgumentException || ex is InvalidOperationException) return false;
            throw;
        }
    }

    public static bool IsFirstRun() {
        return string.IsNullOrEmpty(LoadRole()) &&
               !WallpaperServer.Configured &&
               LoadLinuxPairing() == null;
    }
}

sealed class ServerController {
    public Func<bool> IsRunning;
    public Func<bool> MouseReceiveEnabled;
    public Func<bool> MouseSendEnabled;
    public Func<bool> Start;
    public Action Stop;
    public Action<bool> SetMouseReceive;
    public Action<bool> SetMouseSend;
    public event Action StateChanged;

    public void NotifyChanged() {
        var handler = StateChanged;
        if (handler != null) handler();
    }
}
