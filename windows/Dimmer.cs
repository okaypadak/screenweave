using System;
using System.Drawing;
using System.Windows.Forms;
using System.Runtime.InteropServices;
using System.Threading;
using Microsoft.Win32;

[assembly: System.Reflection.AssemblyTitle("ScreenWeave")]
[assembly: System.Reflection.AssemblyProduct("ScreenWeave")]
[assembly: System.Reflection.AssemblyDescription("ScreenWeave")]

static class DimPolicy {
    public const double Target = 0.80;
    public static int PreviewSeconds(string[] args) {
        if (args.Length == 0) return 0;
        if (args.Length > 2 || args[0] != "--test") return -1;
        if (args.Length == 1) return 5;
        int seconds;
        return int.TryParse(args[1], out seconds) && seconds >= 2 && seconds <= 30 ? seconds : -1;
    }
    public static double Preview(long elapsed, int seconds, bool inputChanged) {
        if (elapsed >= seconds * 1000 || (elapsed >= 500 && inputChanged)) return -1;
        return DimPolicy.Target * Math.Min(1.0, elapsed / 1000.0);
    }
    public static double Opacity(uint now, uint last, bool plugged, bool paused) {
        uint idle = unchecked(now - last);
        if (!plugged || paused || idle < 60000 || idle > int.MaxValue) return 0;
        return DimPolicy.Target * Math.Min(1.0, (idle - 60000) / 1000.0);
    }
}

sealed class Shade : Form {
    public Shade(Rectangle area) {
        FormBorderStyle = FormBorderStyle.None;
        ShowInTaskbar = false;
        StartPosition = FormStartPosition.Manual;
        BackColor = Color.Black;
        TopMost = true;
        Opacity = 0;
        Bounds = area;
    }
    protected override bool ShowWithoutActivation { get { return true; } }
    protected override CreateParams CreateParams {
        get {
            var p = base.CreateParams;
            // Layered, click-through, tool window, no activation.
            p.ExStyle |= 0x80000 | 0x20 | 0x80 | 0x08000000;
            return p;
        }
    }
}

sealed class Dimmer : ApplicationContext {
    [StructLayout(LayoutKind.Sequential)]
    struct InputInfo { public uint size, last; }
    [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref InputInfo info);
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr mode);
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();

    readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
    readonly ContextMenuStrip menu = new ContextMenuStrip();
    readonly NotifyIcon tray = new NotifyIcon();
    readonly Control dispatcher = new Control();
    readonly ToolStripMenuItem pause = new ToolStripMenuItem("Karartmayı duraklat");
    readonly ToolStripMenuItem startup = new ToolStripMenuItem("Oturum açınca başlat");
    const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
    const string Name = "ScreenWeave";
    Shade[] shades = new Shade[0];
    WallpaperServer server;
    WallpaperMenu wallpaper;
    volatile bool changed;
    double level;

    readonly int previewSeconds;
    readonly System.Diagnostics.Stopwatch clock = new System.Diagnostics.Stopwatch();
    uint previousInput;
    public Dimmer(int seconds) {
        previewSeconds = seconds;
        timer.Tick += Update;
        if (seconds > 0) {
            timer.Interval = 32;
            clock.Start();
            timer.Start();
            return;
        }
        var openSetup = new ToolStripMenuItem("Kurulum ve paylaşım (Sunucu / İstemci)");
        openSetup.Font = new Font(openSetup.Font, FontStyle.Bold);
        menu.Items.Add(openSetup);
        menu.Items.Add(new ToolStripSeparator());
        pause.CheckOnClick = true;
        pause.Click += delegate { Update(null, EventArgs.Empty); };
        menu.Items.Add(pause);
        var share=new ToolStripMenuItem("Sunucu paylaşımı (KDE)");
        menu.Items.Add(share);
        menu.Items.Add(new ToolStripSeparator());
        wallpaper=new WallpaperMenu(tray,delegate{return server!=null;});
        menu.Items.Add(wallpaper.GalleryItem);
        menu.Items.Add(new ToolStripSeparator());
        var dimMenu=new ToolStripMenuItem("Karartma");
        dimMenu.DropDownItems.Add("Prizde · 60 sn · %80").Enabled = false;
        dimMenu.DropDownItems.Add("Karartmayı dene (5 sn)", null, delegate {
            System.Diagnostics.Process.Start(Application.ExecutablePath, "--test");
        });
        menu.Items.Add(dimMenu);
        var mouseReceive=new ToolStripMenuItem("Linux'tan fare kontrolü (deneysel)");
        var mouseSend=new ToolStripMenuItem("Linux'a fare gönderimi (deneysel)");
        dispatcher.CreateControl();
        var dispatcherHandle=dispatcher.Handle;
        string active=System.IO.Path.Combine(Panorama.Root,"share.enabled");
        var serverController = new ServerController();
        Func<bool> enable=delegate{
            if(server!=null)return true;
            var candidate=new WallpaperServer(dispatcher);
            try{
                candidate.Start();
                server=candidate;
                share.Checked=true;
                System.IO.File.WriteAllText(active,"1");
                serverController.NotifyChanged();
                return true;
            }catch(Exception ex){
                candidate.Dispose();
                MessageBox.Show(ex.Message,"Sunucu başlatılamadı");
                return false;
            }
        };
        Action disable=delegate{
            if(System.IO.File.Exists(active))System.IO.File.Delete(active);
            if(server!=null){server.Dispose();server=null;}
            share.Checked=false;mouseReceive.Checked=false;mouseSend.Checked=false;
            serverController.NotifyChanged();
        };
        serverController.IsRunning = delegate { return server != null; };
        serverController.MouseReceiveEnabled = delegate { return server != null && server.MouseEnabled; };
        serverController.MouseSendEnabled = delegate { return server != null && server.CaptureEnabled; };
        serverController.Start = enable;
        serverController.Stop = disable;
        serverController.SetMouseReceive = delegate(bool on) {
            if(server==null)return;
            server.MouseEnabled=on;
            mouseReceive.Checked=server.MouseEnabled;
            serverController.NotifyChanged();
        };
        serverController.SetMouseSend = delegate(bool on) {
            if(server==null)return;
            server.CaptureEnabled=on;
            mouseSend.Checked=server.CaptureEnabled;
            serverController.NotifyChanged();
        };
        openSetup.Click += delegate { MouseSharing.Open(serverController); };
        mouseReceive.Click+=delegate {
            if(server==null){MessageBox.Show("Önce sunucu paylaşımını başlatın.",Name);return;}
            serverController.SetMouseReceive(!server.MouseEnabled);
        };
        mouseSend.Click+=delegate {
            if(server==null){MessageBox.Show("Önce sunucu paylaşımını başlatın.",Name);return;}
            serverController.SetMouseSend(!server.CaptureEnabled);
        };
        share.Click+=delegate{
            if(server==null)enable();
            else disable();
        };
        if(System.IO.File.Exists(active))enable();
        using (var key = Registry.CurrentUser.OpenSubKey(RunKey))
            startup.Checked = key != null && (string)key.GetValue(Name) == Command;
        startup.Click += delegate {
            try {
                using (var key = Registry.CurrentUser.CreateSubKey(RunKey)) {
                    if (startup.Checked) key.DeleteValue(Name, false);
                    else key.SetValue(Name, Command);
                    startup.Checked = !startup.Checked;
                }
            } catch (Exception e) { MessageBox.Show(e.Message, Name); }
        };
        var settingsMenu=new ToolStripMenuItem("Ayarlar");
        settingsMenu.DropDownItems.Add(startup);
        settingsMenu.DropDownItems.Add(wallpaper.WatchItem);
        settingsMenu.DropDownItems.Add(new ToolStripSeparator());
        settingsMenu.DropDownItems.Add(mouseReceive);
        settingsMenu.DropDownItems.Add(mouseSend);
        settingsMenu.DropDownItems.Add(new ToolStripSeparator());
        settingsMenu.DropDownItems.Add(wallpaper.PairItem);
        settingsMenu.DropDownItems.Add(wallpaper.NetworkItem);
        menu.Items.Add(settingsMenu);
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add("Çıkış", null, delegate { ExitThread(); });
        tray.Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        tray.Text = "ScreenWeave (Kurulum için tıklayın)";
        tray.ContextMenuStrip = menu;
        tray.MouseClick += delegate(object sender, MouseEventArgs e) {
            if (e.Button == MouseButtons.Left) MouseSharing.Open(serverController);
        };
        tray.Visible = true;
        if (string.IsNullOrEmpty(SetupConfig.LoadRole())) {
            dispatcher.BeginInvoke((Action)delegate { MouseSharing.Open(serverController); });
        }
        SystemEvents.DisplaySettingsChanged += DisplayChanged;
        timer.Interval = 150;
        timer.Start();
    }
    static string Command { get { return "\"" + Application.ExecutablePath + "\""; } }
    void DisplayChanged(object sender, EventArgs args) { changed = true; }
    void Clear() {
        foreach (var s in shades) if (s != null) s.Dispose();
        shades = new Shade[0];
        level = 0;
    }
    void Update(object sender, EventArgs args) {
        if (changed) { changed = false; Clear(); }
        var input = new InputInfo { size = (uint)Marshal.SizeOf(typeof(InputInfo)) };
        bool valid = GetLastInputInfo(ref input);
        double next;
        if (previewSeconds > 0) {
            next = DimPolicy.Preview(clock.ElapsedMilliseconds, previewSeconds, input.last != previousInput);
            previousInput = input.last;
            if (!valid || next < 0) { timer.Stop(); Clear(); ExitThread(); return; }
        } else {
            next = valid ? DimPolicy.Opacity(unchecked((uint)Environment.TickCount), input.last,
                SystemInformation.PowerStatus.PowerLineStatus == PowerLineStatus.Online, pause.Checked) : 0;
        }
        if (next == level) return;
        if (next == 0) { Clear(); timer.Interval = 150; return; }
        if (shades.Length == 0) {
            var screens = Screen.AllScreens;
            shades = new Shade[screens.Length];
            for (int i = 0; i < screens.Length; i++) {
                shades[i] = new Shade(screens[i].Bounds);
                shades[i].Show();
                shades[i].Bounds = screens[i].Bounds;
            }
        }
        foreach (var s in shades) s.Opacity = next;
        level = next;
        timer.Interval = next < DimPolicy.Target ? 32 : 80;
    }
    protected override void Dispose(bool disposing) {
        if (disposing) {
            if(server!=null)server.Dispose();
            timer.Dispose();
            SystemEvents.DisplaySettingsChanged -= DisplayChanged;
            Clear();
            if(wallpaper!=null)wallpaper.Dispose();
            tray.Dispose();
            menu.Dispose();
            dispatcher.Dispose();
        }
        base.Dispose(disposing);
    }
    [STAThread] static void Main(string[] args) {
        int seconds = DimPolicy.PreviewSeconds(args);
        if (seconds < 0) {
            MessageBox.Show("Kullanım: ScreenWeave.exe --test [2-30 saniye]", Name);
            return;
        }
        bool first;
        using (var mutex = new Mutex(false, @"Local\EkranKarart_54e7" + (seconds > 0 ? "_preview" : ""), out first)) {
            if (!first) return;
            try { if (!SetProcessDpiAwarenessContext(new IntPtr(-4))) SetProcessDPIAware(); }
            catch (EntryPointNotFoundException) { SetProcessDPIAware(); }
            Application.EnableVisualStyles();
            using (var context = new Dimmer(seconds)) Application.Run(context);
        }
    }
}
