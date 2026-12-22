using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;

static class MouseSharing {
    static readonly Color SurfaceColor = Color.FromArgb(245, 247, 251);
    static readonly Color CardColor = Color.White;
    static readonly Color BorderColor = Color.FromArgb(216, 222, 233);
    static readonly Color TextPrimary = Color.FromArgb(24, 32, 48);
    static readonly Color TextMuted = Color.FromArgb(92, 104, 124);
    static readonly Color AccentBlue = Color.FromArgb(37, 99, 235);
    static readonly Color AccentDanger = Color.FromArgb(185, 28, 28);
    static readonly Color BadgeReadyBg = Color.FromArgb(220, 252, 231);
    static readonly Color BadgeReadyFg = Color.FromArgb(21, 128, 61);
    static readonly Color BadgePendingBg = Color.FromArgb(254, 243, 199);
    static readonly Color BadgePendingFg = Color.FromArgb(180, 83, 9);
    static readonly Color BadgeNeutralBg = Color.FromArgb(238, 242, 248);
    static readonly Color BadgeNeutralFg = Color.FromArgb(71, 85, 105);

    static Form activeWindow;

    public static void Open() {
        Open(null);
    }

    public static void Open(ServerController controller) {
        if (activeWindow != null && !activeWindow.IsDisposed) {
            if (activeWindow.WindowState == FormWindowState.Minimized) {
                activeWindow.WindowState = FormWindowState.Normal;
            }
            activeWindow.BringToFront();
            activeWindow.Activate();
            return;
        }

        var window = BuildWindow(controller);
        activeWindow = window;
        window.FormClosed += delegate {
            if (activeWindow == window) activeWindow = null;
        };
        window.Show();
        window.BringToFront();
        window.Activate();
    }

    static Panel CreateCard(int width) {
        var card = new Panel {
            BackColor = CardColor,
            Width = width,
            Padding = new Padding(16, 14, 16, 14),
            Margin = new Padding(0, 0, 0, 12)
        };
        card.Paint += delegate(object sender, PaintEventArgs e) {
            var p = (Panel)sender;
            using (var pen = new Pen(BorderColor)) {
                e.Graphics.DrawRectangle(pen, 0, 0, p.Width - 1, p.Height - 1);
            }
        };
        return card;
    }

    static Button StylePrimary(Button button) {
        button.BackColor = AccentBlue;
        button.ForeColor = Color.White;
        button.FlatStyle = FlatStyle.Flat;
        button.FlatAppearance.BorderSize = 0;
        button.Cursor = Cursors.Hand;
        return button;
    }

    static Button StyleSecondary(Button button) {
        button.BackColor = Color.FromArgb(241, 245, 249);
        button.ForeColor = TextPrimary;
        button.FlatStyle = FlatStyle.Flat;
        button.FlatAppearance.BorderColor = BorderColor;
        button.FlatAppearance.BorderSize = 1;
        button.Cursor = Cursors.Hand;
        return button;
    }

    static void SetBadge(Label badge, string text, Color bg, Color fg) {
        badge.Text = text;
        badge.BackColor = bg;
        badge.ForeColor = fg;
        if (badge.Parent != null && badge.Tag as string == "right") {
            badge.Left = badge.Parent.Width - badge.Width - 16;
        }
    }

    static Form BuildWindow(ServerController controller) {
        var window = new Form {
            Text = "ScreenWeave — Kurulum ve Bağlantı",
            StartPosition = FormStartPosition.CenterScreen,
            ClientSize = new Size(650, 620),
            MinimumSize = new Size(620, 560),
            BackColor = SurfaceColor,
            ForeColor = TextPrimary,
            Font = new Font("Segoe UI", 9.5f),
            AutoScaleMode = AutoScaleMode.Font
        };
        try { window.Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); }
        catch (Exception) { }

        var fontTitle = new Font("Segoe UI", 15f, FontStyle.Bold);
        var fontSection = new Font("Segoe UI", 11f, FontStyle.Bold);
        var fontBold = new Font("Segoe UI", 9.5f, FontStyle.Bold);
        var fontSmall = new Font("Segoe UI", 8.5f);
        var fontMono = new Font("Consolas", 9f);

        // Shared client session state
        object gate = new object();
        PairedConnection activeConnection = null;
        bool runningClient = false;
        bool receivingLinux = false;
        int generation = 0;
        var linuxDisplays = new List<PairedConnection.Display>();

        Action stopClientSessions = delegate {
            lock (gate) {
                generation++;
                runningClient = false;
                receivingLinux = false;
                if (activeConnection != null) {
                    try { activeConnection.Dispose(); } catch (Exception) { }
                    activeConnection = null;
                }
            }
        };

        // Views
        var chooseView = new Panel { Dock = DockStyle.Fill, BackColor = SurfaceColor, AutoScroll = true, Visible = false };
        var serverView = new Panel { Dock = DockStyle.Fill, BackColor = SurfaceColor, AutoScroll = true, Visible = false };
        var clientView = new Panel { Dock = DockStyle.Fill, BackColor = SurfaceColor, AutoScroll = true, Visible = false };
        window.Controls.Add(chooseView);
        window.Controls.Add(serverView);
        window.Controls.Add(clientView);

        Action refreshServerView = null;
        Action refreshClientView = null;

        Action<string> showView = delegate(string role) {
            chooseView.Visible = string.IsNullOrEmpty(role);
            serverView.Visible = role == SetupConfig.RoleServer;
            clientView.Visible = role == SetupConfig.RoleClient;
            if (role == SetupConfig.RoleServer && refreshServerView != null) refreshServerView();
            if (role == SetupConfig.RoleClient && refreshClientView != null) refreshClientView();
        };

        // ======================== VIEW 1: ROLE SELECTION ========================
        var chooseFlow = new FlowLayoutPanel {
            FlowDirection = FlowDirection.TopDown,
            WrapContents = false,
            AutoSize = true,
            Location = new Point(24, 22),
            Width = 590,
            BackColor = SurfaceColor
        };
        chooseView.Controls.Add(chooseFlow);

        chooseFlow.Controls.Add(new Label {
            Text = "Bu bilgisayar nasıl çalışacak?",
            Font = fontTitle,
            ForeColor = TextPrimary,
            AutoSize = true,
            Margin = new Padding(0, 0, 0, 6)
        });
        chooseFlow.Controls.Add(new Label {
            Text = "Görevinizi seçin. Sonraki ekranda yalnızca seçtiğiniz rol için gereken adımlar sorulur.",
            ForeColor = TextMuted,
            MaximumSize = new Size(580, 0),
            AutoSize = true,
            Margin = new Padding(0, 0, 0, 20)
        });

        var roleGrid = new TableLayoutPanel {
            ColumnCount = 2,
            RowCount = 1,
            Width = 588,
            Height = 290,
            BackColor = SurfaceColor,
            Margin = new Padding(0, 0, 0, 18)
        };
        roleGrid.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 50f));
        roleGrid.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 50f));
        roleGrid.RowStyles.Add(new RowStyle(SizeType.Percent, 100f));

        // Server Role Card
        var serverRoleCard = new Panel {
            Dock = DockStyle.Fill,
            BackColor = CardColor,
            Padding = new Padding(18, 16, 18, 16),
            Margin = new Padding(0, 0, 8, 0)
        };
        serverRoleCard.Paint += delegate(object s, PaintEventArgs e) {
            var p = (Panel)s;
            using (var pen = new Pen(BorderColor)) e.Graphics.DrawRectangle(pen, 0, 0, p.Width - 1, p.Height - 1);
        };
        var serverTag = new Label {
            Text = "SUNUCU (SERVER)",
            Font = fontSmall,
            BackColor = Color.FromArgb(219, 234, 254),
            ForeColor = AccentBlue,
            AutoSize = true,
            Padding = new Padding(6, 3, 6, 3),
            Location = new Point(18, 16)
        };
        var serverCardTitle = new Label {
            Text = "Ana bilgisayar / Sunucu",
            Font = fontSection,
            AutoSize = true,
            Location = new Point(18, 48)
        };
        var serverCardDesc = new Label {
            Text = "• Eşleştirme kodunu burada oluşturursunuz.\n\n• Diğer bilgisayar (Linux) bu bilgisayara bağlanır.\n\n• Panorama duvar kâğıdı ve fare paylaşımını bu taraftan sunarsınız.",
            ForeColor = TextMuted,
            Location = new Point(18, 82),
            Size = new Size(248, 138)
        };
        var pickServerBtn = StylePrimary(new Button {
            Text = "Sunucu olarak devam et",
            Location = new Point(18, 228),
            Size = new Size(246, 38),
            Font = fontBold
        });
        pickServerBtn.Click += delegate {
            stopClientSessions();
            SetupConfig.SaveRole(SetupConfig.RoleServer);
            showView(SetupConfig.RoleServer);
        };
        serverRoleCard.Controls.AddRange(new Control[] { serverTag, serverCardTitle, serverCardDesc, pickServerBtn });

        // Client Role Card
        var clientRoleCard = new Panel {
            Dock = DockStyle.Fill,
            BackColor = CardColor,
            Padding = new Padding(18, 16, 18, 16),
            Margin = new Padding(8, 0, 0, 0)
        };
        clientRoleCard.Paint += delegate(object s, PaintEventArgs e) {
            var p = (Panel)s;
            using (var pen = new Pen(BorderColor)) e.Graphics.DrawRectangle(pen, 0, 0, p.Width - 1, p.Height - 1);
        };
        var clientTag = new Label {
            Text = "İSTEMCİ (CLIENT)",
            Font = fontSmall,
            BackColor = Color.FromArgb(224, 242, 254),
            ForeColor = Color.FromArgb(3, 105, 161),
            AutoSize = true,
            Padding = new Padding(6, 3, 6, 3),
            Location = new Point(18, 16)
        };
        var clientCardTitle = new Label {
            Text = "Bağlanan bilgisayar / İstemci",
            Font = fontSection,
            AutoSize = true,
            Location = new Point(18, 48)
        };
        var clientCardDesc = new Label {
            Text = "• Linux sunucusundan aldığınız eşleştirme kodunu buraya yapıştırırsınız.\n\n• Ekran düzenini sürükleyip yerleştirirsiniz.\n\n• İki yönlü fare paylaşımını buradan başlatırsınız.",
            ForeColor = TextMuted,
            Location = new Point(18, 82),
            Size = new Size(248, 138)
        };
        var pickClientBtn = StylePrimary(new Button {
            Text = "İstemci olarak devam et",
            Location = new Point(18, 228),
            Size = new Size(246, 38),
            Font = fontBold
        });
        pickClientBtn.Click += delegate {
            if (controller != null && controller.IsRunning != null && controller.IsRunning()) {
                if (controller.Stop != null) controller.Stop();
            }
            SetupConfig.SaveRole(SetupConfig.RoleClient);
            showView(SetupConfig.RoleClient);
        };
        clientRoleCard.Controls.AddRange(new Control[] { clientTag, clientCardTitle, clientCardDesc, pickClientBtn });

        roleGrid.Controls.Add(serverRoleCard, 0, 0);
        roleGrid.Controls.Add(clientRoleCard, 1, 0);
        chooseFlow.Controls.Add(roleGrid);

        var chooseFooter = new Panel { Width = 588, Height = 40, BackColor = SurfaceColor };
        var chooseDisplayBtn = StyleSecondary(new Button {
            Text = "Yerel ekran çözünürlüğü…",
            Location = new Point(0, 4),
            Size = new Size(200, 32)
        });
        chooseDisplayBtn.Click += delegate { OpenDisplayModesDialog(window); };
        var chooseTip = new Label {
            Text = "İpucu: Bir bilgisayarı Sunucu, diğerini İstemci seçin.",
            ForeColor = TextMuted,
            Location = new Point(214, 11),
            AutoSize = true
        };
        chooseFooter.Controls.AddRange(new Control[] { chooseDisplayBtn, chooseTip });
        chooseFlow.Controls.Add(chooseFooter);

        // ======================== VIEW 2: WINDOWS SERVER ========================
        var serverFlow = new FlowLayoutPanel {
            FlowDirection = FlowDirection.TopDown,
            WrapContents = false,
            AutoSize = true,
            Location = new Point(22, 16),
            Width = 592,
            BackColor = SurfaceColor
        };
        serverView.Controls.Add(serverFlow);

        var serverHeader = new Panel { Width = 588, Height = 40, BackColor = SurfaceColor, Margin = new Padding(0, 0, 0, 12) };
        var serverBackBtn = StyleSecondary(new Button { Text = "← Rolü değiştir", Location = new Point(0, 4), Size = new Size(124, 32) });
        serverBackBtn.Click += delegate { showView(""); };
        var serverTitleLbl = new Label { Text = "Sunucu · Windows", Font = fontSection, AutoSize = true, Location = new Point(136, 9) };
        var serverStatusPill = new Label {
            Text = "○ Kapalı",
            Font = fontSmall,
            AutoSize = true,
            Padding = new Padding(8, 4, 8, 4),
            Location = new Point(288, 8)
        };
        var serverDisplayBtn = StyleSecondary(new Button { Text = "Ekran ayarları…", Location = new Point(458, 4), Size = new Size(130, 32) });
        serverDisplayBtn.Click += delegate { OpenDisplayModesDialog(window); };
        serverHeader.Controls.AddRange(new Control[] { serverBackBtn, serverTitleLbl, serverStatusPill, serverDisplayBtn });
        serverFlow.Controls.Add(serverHeader);

        // Server Step 1 Card: Network IPs
        var s1Card = CreateCard(588);
        var s1Title = new Label { Text = "1. Ağ adresleri", Font = fontBold, AutoSize = true, Location = new Point(16, 14) };
        var s1Badge = new Label { Font = fontSmall, AutoSize = true, Padding = new Padding(6, 2, 6, 2), Location = new Point(500, 13), Tag = "right" };
        var s1LocalLbl = new Label { Text = "Bu bilgisayarın IPv4 adresi:", Location = new Point(16, 46), Size = new Size(195, 22) };
        var s1LocalBox = new ComboBox { Location = new Point(216, 43), Size = new Size(265, 26), DropDownStyle = ComboBoxStyle.DropDown };
        var s1RefreshIp = StyleSecondary(new Button { Text = "IP bul", Location = new Point(488, 42), Size = new Size(82, 27) });
        var s1PeerLbl = new Label { Text = "Linux (İstemci) IPv4 adresi:", Location = new Point(16, 80), Size = new Size(195, 22) };
        var s1PeerBox = new TextBox { Location = new Point(216, 77), Size = new Size(265, 25) };
        var s1PeerHint = new Label { Text = "Örn: 192.168.1.5", ForeColor = TextMuted, Font = fontSmall, Location = new Point(488, 81), AutoSize = true };
        var s1SaveBtn = StylePrimary(new Button { Text = "Kaydet ve kodu hazırla", Location = new Point(16, 114), Size = new Size(195, 32), Font = fontBold });
        var s1StatusLbl = new Label { ForeColor = TextMuted, Location = new Point(222, 121), Size = new Size(348, 22) };
        s1Card.Controls.AddRange(new Control[] { s1Title, s1Badge, s1LocalLbl, s1LocalBox, s1RefreshIp, s1PeerLbl, s1PeerBox, s1PeerHint, s1SaveBtn, s1StatusLbl });
        s1Card.Height = 160;
        serverFlow.Controls.Add(s1Card);

        Action populateLocalIps = delegate {
            string currentText = s1LocalBox.Text.Trim();
            s1LocalBox.Items.Clear();
            var detected = SetupConfig.DetectLocalIPv4s();
            foreach (string ip in detected) s1LocalBox.Items.Add(ip);
            string preferred = !string.IsNullOrEmpty(currentText) ? currentText : SetupConfig.DefaultLocalIPv4();
            if (!string.IsNullOrEmpty(preferred)) s1LocalBox.Text = preferred;
            else if (s1LocalBox.Items.Count > 0) s1LocalBox.SelectedIndex = 0;
        };
        s1RefreshIp.Click += delegate {
            var detected = SetupConfig.DetectLocalIPv4s();
            s1LocalBox.Items.Clear();
            foreach (string ip in detected) s1LocalBox.Items.Add(ip);
            if (detected.Count > 0) {
                s1LocalBox.Text = detected[0];
                s1StatusLbl.ForeColor = BadgeReadyFg;
                s1StatusLbl.Text = "Yerel IPv4 algılandı: " + detected[0];
            } else {
                s1StatusLbl.ForeColor = BadgePendingFg;
                s1StatusLbl.Text = "Aktif yerel IPv4 bulunamadı; elle girin.";
            }
        };

        // Server Step 2 Card: Pairing Code
        var s2Card = CreateCard(588);
        var s2Title = new Label { Text = "2. Eşleştirme kodunu Linux'a aktar", Font = fontBold, AutoSize = true, Location = new Point(16, 14) };
        var s2Badge = new Label { Font = fontSmall, AutoSize = true, Padding = new Padding(6, 2, 6, 2), Location = new Point(500, 13), Tag = "right" };
        var s2Desc = new Label {
            Text = "Kodu kopyalayıp Linux bilgisayardaki İstemci ekranına yapıştırın. Kod gizli anahtar içerir.",
            ForeColor = TextMuted,
            Location = new Point(16, 38),
            Size = new Size(554, 22)
        };
        var s2CodeBox = new TextBox {
            Multiline = true,
            ReadOnly = true,
            Font = fontMono,
            BackColor = Color.FromArgb(248, 250, 252),
            Location = new Point(16, 64),
            Size = new Size(554, 68),
            ScrollBars = ScrollBars.None
        };
        var s2CopyBtn = StylePrimary(new Button { Text = "Eşleştirme kodunu kopyala", Location = new Point(16, 140), Size = new Size(205, 32), Font = fontBold });
        var s2FwBtn = StyleSecondary(new Button { Text = "Güvenlik duvarı izni…", Location = new Point(230, 140), Size = new Size(165, 32) });
        var s2Feedback = new Label { ForeColor = BadgeReadyFg, Location = new Point(404, 147), Size = new Size(168, 22) };
        s2Card.Controls.AddRange(new Control[] { s2Title, s2Badge, s2Desc, s2CodeBox, s2CopyBtn, s2FwBtn, s2Feedback });
        s2Card.Height = 186;
        serverFlow.Controls.Add(s2Card);

        // Server Step 3 Card: Start/Stop & Permissions
        var s3Card = CreateCard(588);
        var s3Title = new Label { Text = "3. Sunucuyu başlat ve izinleri seç", Font = fontBold, AutoSize = true, Location = new Point(16, 14) };
        var s3Badge = new Label { Font = fontSmall, AutoSize = true, Padding = new Padding(6, 2, 6, 2), Location = new Point(500, 13), Tag = "right" };
        var s3MouseRecv = new CheckBox { Text = "Linux'tan bu bilgisayara fare kontrolüne izin ver", Location = new Point(16, 44), Size = new Size(550, 24) };
        var s3MouseSend = new CheckBox { Text = "Windows faresinin Linux'a gönderilmesine izin ver", Location = new Point(16, 70), Size = new Size(550, 24) };
        var s3ToggleBtn = StylePrimary(new Button { Text = "Sunucuyu başlat", Location = new Point(16, 102), Size = new Size(185, 36), Font = fontBold });
        var s3LogBtn = StyleSecondary(new Button { Text = "Günlük…", Location = new Point(484, 104), Size = new Size(86, 32) });
        var s3InfoLbl = new Label { ForeColor = TextMuted, Location = new Point(212, 104), Size = new Size(264, 36) };
        s3Card.Controls.AddRange(new Control[] { s3Title, s3Badge, s3MouseRecv, s3MouseSend, s3ToggleBtn, s3InfoLbl, s3LogBtn });
        s3LogBtn.Click += delegate { OpenLogDialog(window); };
        s3Card.Height = 152;
        serverFlow.Controls.Add(s3Card);

        bool syncingServerUi = false;
        bool desiredMouseRecv = controller != null && controller.MouseReceiveEnabled != null && controller.MouseReceiveEnabled();
        bool desiredMouseSend = controller != null && controller.MouseSendEnabled != null && controller.MouseSendEnabled();

        refreshServerView = delegate {
            syncingServerUi = true;
            try {
                if (s1LocalBox.Items.Count == 0) populateLocalIps();
                string savedLocal = SetupConfig.SavedLocalIPv4();
                string savedPeer = SetupConfig.SavedPeerIPv4();
                if (!string.IsNullOrEmpty(savedLocal) && string.IsNullOrEmpty(s1LocalBox.Text.Trim())) s1LocalBox.Text = savedLocal;
                if (!string.IsNullOrEmpty(savedPeer) && string.IsNullOrEmpty(s1PeerBox.Text.Trim())) s1PeerBox.Text = savedPeer;

                bool configured = WallpaperServer.Configured;
                bool running = controller != null && controller.IsRunning != null && controller.IsRunning();

                if (configured) {
                    SetBadge(s1Badge, "Hazır", BadgeReadyBg, BadgeReadyFg);
                    SetBadge(s2Badge, "Hazır", BadgeReadyBg, BadgeReadyFg);
                    try {
                        s2CodeBox.Text = WallpaperServer.PairingText().Trim();
                        s2CopyBtn.Enabled = true;
                    } catch (Exception ex) {
                        s2CodeBox.Text = "Kod oluşturulamadı: " + ex.Message;
                        s2CopyBtn.Enabled = false;
                    }
                    s2FwBtn.Enabled = true;
                    s3ToggleBtn.Enabled = controller != null;
                } else {
                    SetBadge(s1Badge, "Gerekli", BadgePendingBg, BadgePendingFg);
                    SetBadge(s2Badge, "Bekleniyor", BadgeNeutralBg, BadgeNeutralFg);
                    s2CodeBox.Text = "Önce Adım 1'de iki bilgisayarın IPv4 adresini kaydedin.";
                    s2CopyBtn.Enabled = false;
                    s2FwBtn.Enabled = false;
                    s3ToggleBtn.Enabled = false;
                }

                if (running) {
                    SetBadge(serverStatusPill, "● Dinliyor", BadgeReadyBg, BadgeReadyFg);
                    SetBadge(s3Badge, "Açık", BadgeReadyBg, BadgeReadyFg);
                    s3ToggleBtn.Text = "Sunucuyu durdur";
                    s3ToggleBtn.BackColor = AccentDanger;
                    s3InfoLbl.ForeColor = BadgeReadyFg;
                    s3InfoLbl.Text = "Dinliyor: " + SetupConfig.SavedLocalIPv4() + ":47831\nLinux istemcisi artık bağlanabilir.";
                    if (controller.MouseReceiveEnabled != null) desiredMouseRecv = controller.MouseReceiveEnabled();
                    if (controller.MouseSendEnabled != null) desiredMouseSend = controller.MouseSendEnabled();
                } else {
                    SetBadge(serverStatusPill, "○ Kapalı", BadgeNeutralBg, BadgeNeutralFg);
                    SetBadge(s3Badge, configured ? "Başlatılabilir" : "Bekleniyor",
                        configured ? BadgePendingBg : BadgeNeutralBg,
                        configured ? BadgePendingFg : BadgeNeutralFg);
                    s3ToggleBtn.Text = "Sunucuyu başlat";
                    s3ToggleBtn.BackColor = AccentBlue;
                    s3InfoLbl.ForeColor = TextMuted;
                    s3InfoLbl.Text = configured
                        ? "Sunucu kapalı. Bağlantı kabul etmek için başlatın."
                        : "Önce Adım 1'de ağ adreslerini kaydedin.";
                }
                s3MouseRecv.Checked = desiredMouseRecv;
                s3MouseSend.Checked = desiredMouseSend;
            } finally {
                syncingServerUi = false;
            }
        };

        s1SaveBtn.Click += delegate {
            try {
                string localIp = s1LocalBox.Text.Trim();
                string peerIp = s1PeerBox.Text.Trim();
                WallpaperServer.Configure(localIp, peerIp);
                if (controller != null && controller.IsRunning != null && controller.IsRunning()) {
                    if (controller.Stop != null) controller.Stop();
                    if (controller.Start != null && controller.Start()) {
                        if (controller.SetMouseReceive != null) controller.SetMouseReceive(desiredMouseRecv);
                        if (controller.SetMouseSend != null) controller.SetMouseSend(desiredMouseSend);
                    }
                }
                s1StatusLbl.ForeColor = BadgeReadyFg;
                s1StatusLbl.Text = "Kaydedildi. Adım 2'deki kodu kopyalayabilirsiniz.";
                s2Feedback.Text = "";
                refreshServerView();
            } catch (Exception ex) {
                s1StatusLbl.ForeColor = AccentDanger;
                s1StatusLbl.Text = ex.Message;
            }
        };

        s2CopyBtn.Click += delegate {
            try {
                if (!WallpaperServer.Configured) return;
                Clipboard.SetText(WallpaperServer.PairingText(), TextDataFormat.UnicodeText);
                s2Feedback.ForeColor = BadgeReadyFg;
                s2Feedback.Text = "Panoya kopyalandı!";
            } catch (Exception ex) {
                s2Feedback.ForeColor = AccentDanger;
                s2Feedback.Text = "Kopyalanamadı: " + ex.Message;
            }
        };

        s2FwBtn.Click += delegate {
            string script = Path.Combine(Application.StartupPath, "KDE-Ag.ps1");
            if (!File.Exists(script)) {
                string parent = Directory.GetParent(Application.StartupPath) != null
                    ? Path.Combine(Directory.GetParent(Application.StartupPath).FullName, "KDE-Ag.ps1")
                    : "";
                if (!string.IsNullOrEmpty(parent) && File.Exists(parent)) script = parent;
            }
            if (!File.Exists(script)) {
                MessageBox.Show(window, "Güvenlik duvarı betiği bulunamadı. TCP 47831 portuna izin verdiğinizden emin olun.", "Güvenlik duvarı");
                return;
            }
            try {
                var psi = new ProcessStartInfo {
                    FileName = "powershell.exe",
                    Arguments = "-ExecutionPolicy Bypass -File \"" + script + "\"",
                    Verb = "runas",
                    UseShellExecute = true
                };
                Process.Start(psi);
                s2Feedback.ForeColor = TextMuted;
                s2Feedback.Text = "Kural betiği başlatıldı.";
            } catch (Exception ex) {
                MessageBox.Show(window, "Güvenlik duvarı kuralı uygulanamadı: " + ex.Message, "Güvenlik duvarı");
            }
        };

        s3MouseRecv.CheckedChanged += delegate {
            if (syncingServerUi) return;
            desiredMouseRecv = s3MouseRecv.Checked;
            if (controller != null && controller.IsRunning != null && controller.IsRunning() && controller.SetMouseReceive != null) {
                controller.SetMouseReceive(desiredMouseRecv);
            }
        };
        s3MouseSend.CheckedChanged += delegate {
            if (syncingServerUi) return;
            desiredMouseSend = s3MouseSend.Checked;
            if (controller != null && controller.IsRunning != null && controller.IsRunning() && controller.SetMouseSend != null) {
                controller.SetMouseSend(desiredMouseSend);
            }
        };

        s3ToggleBtn.Click += delegate {
            if (controller == null) return;
            if (controller.IsRunning != null && controller.IsRunning()) {
                if (controller.Stop != null) controller.Stop();
            } else {
                if (controller.Start != null && controller.Start()) {
                    if (controller.SetMouseReceive != null) controller.SetMouseReceive(desiredMouseRecv);
                    if (controller.SetMouseSend != null) controller.SetMouseSend(desiredMouseSend);
                }
            }
            refreshServerView();
        };

        Action onControllerChanged = delegate {
            if (window.IsDisposed || !window.IsHandleCreated) return;
            try {
                window.BeginInvoke((Action)delegate {
                    if (!window.IsDisposed && serverView.Visible && refreshServerView != null) refreshServerView();
                });
            } catch (InvalidOperationException) { }
        };
        if (controller != null) controller.StateChanged += onControllerChanged;

        // ======================== VIEW 3: WINDOWS CLIENT ========================
        var clientFlow = new FlowLayoutPanel {
            FlowDirection = FlowDirection.TopDown,
            WrapContents = false,
            AutoSize = true,
            Location = new Point(22, 16),
            Width = 592,
            BackColor = SurfaceColor
        };
        clientView.Controls.Add(clientFlow);

        var clientHeader = new Panel { Width = 588, Height = 40, BackColor = SurfaceColor, Margin = new Padding(0, 0, 0, 12) };
        var clientBackBtn = StyleSecondary(new Button { Text = "← Rolü değiştir", Location = new Point(0, 4), Size = new Size(124, 32) });
        clientBackBtn.Click += delegate {
            stopClientSessions();
            showView("");
        };
        var clientTitleLbl = new Label { Text = "İstemci · Windows", Font = fontSection, AutoSize = true, Location = new Point(136, 9) };
        var clientStatusPill = new Label {
            Text = "○ Kurulum gerekli",
            Font = fontSmall,
            AutoSize = true,
            Padding = new Padding(8, 4, 8, 4),
            Location = new Point(292, 8)
        };
        var clientDisplayBtn = StyleSecondary(new Button { Text = "Ekran ayarları…", Location = new Point(458, 4), Size = new Size(130, 32) });
        clientDisplayBtn.Click += delegate { OpenDisplayModesDialog(window); };
        clientHeader.Controls.AddRange(new Control[] { clientBackBtn, clientTitleLbl, clientStatusPill, clientDisplayBtn });
        clientFlow.Controls.Add(clientHeader);

        // Client Step 1 Card: Paste Linux Pairing Code
        var c1Card = CreateCard(588);
        var c1Title = new Label { Text = "1. Linux sunucu eşleştirme kodu", Font = fontBold, AutoSize = true, Location = new Point(16, 14) };
        var c1Badge = new Label { Font = fontSmall, AutoSize = true, Padding = new Padding(6, 2, 6, 2), Location = new Point(500, 13), Tag = "right" };
        var c1SummaryLbl = new Label { Location = new Point(16, 42), Size = new Size(410, 24), ForeColor = TextMuted };
        var c1EditToggle = StyleSecondary(new Button { Text = "Kodu güncelle", Location = new Point(442, 38), Size = new Size(128, 28) });
        var c1EditorPanel = new Panel { Location = new Point(16, 70), Size = new Size(554, 126), BackColor = CardColor };
        var c1PasteBox = new TextBox {
            Multiline = true,
            Font = fontMono,
            ScrollBars = ScrollBars.Vertical,
            Location = new Point(0, 0),
            Size = new Size(554, 78)
        };
        var c1ClipboardBtn = StylePrimary(new Button { Text = "Panodan yapıştır ve kaydet", Location = new Point(0, 88), Size = new Size(210, 32), Font = fontBold });
        var c1SaveBtn = StyleSecondary(new Button { Text = "Kutudakini kaydet", Location = new Point(220, 88), Size = new Size(145, 32) });
        var c1ErrLbl = new Label { ForeColor = AccentDanger, Location = new Point(374, 94), Size = new Size(180, 24) };
        c1EditorPanel.Controls.AddRange(new Control[] { c1PasteBox, c1ClipboardBtn, c1SaveBtn, c1ErrLbl });
        c1Card.Controls.AddRange(new Control[] { c1Title, c1Badge, c1SummaryLbl, c1EditToggle, c1EditorPanel });
        clientFlow.Controls.Add(c1Card);

        bool forceShowPairingEditor = false;

        // Client Step 2 Card: Fetch Linux Displays & Layout
        var c2Card = CreateCard(588);
        var c2Title = new Label { Text = "2. Ekran düzenini ayarla", Font = fontBold, AutoSize = true, Location = new Point(16, 14) };
        var c2Badge = new Label { Font = fontSmall, AutoSize = true, Padding = new Padding(6, 2, 6, 2), Location = new Point(500, 13), Tag = "right" };
        var c2Summary = new Label { ForeColor = TextMuted, Location = new Point(16, 40), Size = new Size(554, 38) };
        var c2FetchBtn = StylePrimary(new Button { Text = "Linux ekranlarını getir", Location = new Point(16, 84), Size = new Size(195, 32), Font = fontBold });
        var c2LayoutBtn = StyleSecondary(new Button { Text = "Ekran düzenini yerleştir", Location = new Point(222, 84), Size = new Size(195, 32), Enabled = false });
        c2Card.Controls.AddRange(new Control[] { c2Title, c2Badge, c2Summary, c2FetchBtn, c2LayoutBtn });
        c2Card.Height = 130;
        clientFlow.Controls.Add(c2Card);

        // Client Step 3 Card: Connect & Share Mouse
        var c3Card = CreateCard(588);
        var c3Title = new Label { Text = "3. Fare paylaşımını başlat", Font = fontBold, AutoSize = true, Location = new Point(16, 14) };
        var c3Badge = new Label { Font = fontSmall, AutoSize = true, Padding = new Padding(6, 2, 6, 2), Location = new Point(500, 13), Tag = "right" };
        var c3AutoEdge = new CheckBox {
            Text = "Kayıtlı ekran düzeni kenarından otomatik geçiş yap",
            Checked = true,
            Location = new Point(16, 42),
            Size = new Size(550, 24)
        };
        var c3SendBtn = StylePrimary(new Button { Text = "Windows faresini Linux'a gönder", Location = new Point(16, 74), Size = new Size(268, 36), Font = fontBold });
        var c3RecvBtn = StyleSecondary(new Button { Text = "Linux faresini bu bilgisayarda al", Location = new Point(298, 74), Size = new Size(272, 36), Font = fontBold });
        var c3StatusLbl = new Label { Text = "Bağlı değil.", ForeColor = TextMuted, Location = new Point(16, 118), Size = new Size(554, 36) };
        c3Card.Controls.AddRange(new Control[] { c3Title, c3Badge, c3AutoEdge, c3SendBtn, c3RecvBtn, c3StatusLbl });
        c3Card.Height = 166;
        clientFlow.Controls.Add(c3Card);

        refreshClientView = delegate {
            var pairing = SetupConfig.LoadLinuxPairing();
            bool paired = pairing != null;
            bool hasLayout = SetupConfig.HasSavedLayout();

            if (paired) {
                SetBadge(clientStatusPill, "● Eşleştirildi", BadgeReadyBg, BadgeReadyFg);
                SetBadge(c1Badge, "Hazır", BadgeReadyBg, BadgeReadyFg);
                c1SummaryLbl.ForeColor = BadgeReadyFg;
                c1SummaryLbl.Text = "Kayıtlı Linux sunucusu: " + pairing.Address + ":" + pairing.Port;
                c1EditToggle.Visible = true;
                c1EditToggle.Text = forceShowPairingEditor ? "Gizle" : "Kodu güncelle";
                c1EditorPanel.Visible = forceShowPairingEditor;
                c1Card.Height = forceShowPairingEditor ? 210 : 78;
            } else {
                SetBadge(clientStatusPill, "○ Kod gerekli", BadgePendingBg, BadgePendingFg);
                SetBadge(c1Badge, "Gerekli", BadgePendingBg, BadgePendingFg);
                c1SummaryLbl.ForeColor = TextMuted;
                c1SummaryLbl.Text = "Linux sunucusundan kopyaladığınız 4 satırlık kodu yapıştırın.";
                c1EditToggle.Visible = false;
                c1EditorPanel.Visible = true;
                c1Card.Height = 210;
            }

            c2FetchBtn.Enabled = paired;
            c2LayoutBtn.Enabled = paired && linuxDisplays.Count > 0;
            if (!paired) {
                SetBadge(c2Badge, "Bekleniyor", BadgeNeutralBg, BadgeNeutralFg);
                c2Summary.Text = "Önce Adım 1'de eşleştirme kodunu kaydedin.";
            } else if (linuxDisplays.Count > 0) {
                SetBadge(c2Badge, hasLayout ? "Kayıtlı" : "Düzenleyin",
                    hasLayout ? BadgeReadyBg : BadgePendingBg,
                    hasLayout ? BadgeReadyFg : BadgePendingFg);
                c2Summary.Text = "Windows: " + Screen.AllScreens.Length + " ekran · Linux: " + linuxDisplays.Count +
                    " ekran getirildi. Ekranları fiziksel yerlerine göre sürükleyip kaydedin.";
            } else {
                SetBadge(c2Badge, hasLayout ? "Kayıtlı" : "İsteğe bağlı",
                    hasLayout ? BadgeReadyBg : BadgePendingBg,
                    hasLayout ? BadgeReadyFg : BadgePendingFg);
                c2Summary.Text = hasLayout
                    ? "Kayıtlı ekran düzeni mevcut. Monitörler değiştiyse ekranları yeniden getirin."
                    : "Linux sunucusu açıkken ekranları getirip düzeni kaydedin.";
            }

            c3SendBtn.Enabled = paired;
            c3RecvBtn.Enabled = paired;
            c3AutoEdge.Enabled = paired;
            SetBadge(c3Badge, paired ? "Hazır" : "Bekleniyor",
                paired ? BadgeReadyBg : BadgeNeutralBg,
                paired ? BadgeReadyFg : BadgeNeutralFg);
        };

        Action<string> saveClientPairing = delegate(string rawText) {
            try {
                var saved = SetupConfig.SaveLinuxPairing(rawText);
                c1PasteBox.Clear();
                c1ErrLbl.Text = "";
                forceShowPairingEditor = false;
                linuxDisplays.Clear();
                c3StatusLbl.ForeColor = BadgeReadyFg;
                c3StatusLbl.Text = "Eşleştirme kaydedildi (" + saved.Address + ":" + saved.Port + ").";
                refreshClientView();
            } catch (Exception ex) {
                c1ErrLbl.ForeColor = AccentDanger;
                c1ErrLbl.Text = ex.Message;
            }
        };

        c1EditToggle.Click += delegate {
            forceShowPairingEditor = !forceShowPairingEditor;
            c1ErrLbl.Text = "";
            refreshClientView();
        };
        c1ClipboardBtn.Click += delegate {
            try {
                if (!Clipboard.ContainsText()) {
                    c1ErrLbl.ForeColor = AccentDanger;
                    c1ErrLbl.Text = "Panoda metin yok.";
                    return;
                }
                saveClientPairing(Clipboard.GetText());
            } catch (Exception ex) {
                c1ErrLbl.ForeColor = AccentDanger;
                c1ErrLbl.Text = ex.Message;
            }
        };
        c1SaveBtn.Click += delegate { saveClientPairing(c1PasteBox.Text); };

        c2FetchBtn.Click += delegate {
            c2FetchBtn.Enabled = false;
            c2Summary.Text = "Linux sunucusundan ekran listesi alınıyor…";
            ThreadPool.QueueUserWorkItem(delegate {
                string error = null;
                List<PairedConnection.Display> displays = null;
                try {
                    var info = SetupConfig.LoadLinuxPairing();
                    if (info == null) throw new InvalidOperationException("Önce Linux eşleştirme kodunu kaydedin.");
                    using (var connection = PairedConnection.Connect(info, Encoding.ASCII.GetBytes("ScreenWeave.Displays.v1........."))) {
                        displays = PairedConnection.ReadDisplays(connection.Stream);
                    }
                } catch (Exception ex) { error = ex.Message; }
                if (window.IsDisposed || !window.IsHandleCreated) return;
                try {
                    window.BeginInvoke((Action)delegate {
                        c2FetchBtn.Enabled = true;
                        if (error != null) {
                            c2Summary.ForeColor = AccentDanger;
                            c2Summary.Text = "Alınamadı: " + error;
                            return;
                        }
                        c2Summary.ForeColor = TextMuted;
                        linuxDisplays = displays;
                        refreshClientView();
                    });
                } catch (InvalidOperationException) { }
            });
        };

        c2LayoutBtn.Click += delegate {
            try {
                DisplayLayout.Open(window, linuxDisplays);
                refreshClientView();
            } catch (Exception ex) {
                MessageBox.Show(window, ex.Message, "Ekran düzeni");
            }
        };

        c3SendBtn.Click += delegate {
            lock (gate) {
                if (runningClient) {
                    if (receivingLinux) {
                        c3StatusLbl.ForeColor = BadgePendingFg;
                        c3StatusLbl.Text = "Önce fare alımını durdurun.";
                        return;
                    }
                    generation++;
                    runningClient = false;
                    if (activeConnection != null) { activeConnection.Dispose(); activeConnection = null; }
                    c3SendBtn.Text = "Windows faresini Linux'a gönder";
                    c3SendBtn.BackColor = AccentBlue;
                    c3StatusLbl.ForeColor = TextMuted;
                    c3StatusLbl.Text = "Bağlantı durduruldu.";
                    return;
                }
                runningClient = true;
                generation++;
                c3SendBtn.Text = "Fare gönderimini durdur";
                c3SendBtn.BackColor = AccentDanger;
                c3StatusLbl.ForeColor = AccentBlue;
                c3StatusLbl.Text = "Linux sunucusuna bağlanılıyor…";
            }
            int current = generation;
            bool useLayout = c3AutoEdge.Checked;
            var windowsScreens = Screen.AllScreens;
            ThreadPool.QueueUserWorkItem(delegate {
                string error = null;
                PairedConnection connection = null;
                try {
                    var info = SetupConfig.LoadLinuxPairing();
                    if (info == null) throw new InvalidOperationException("Önce Linux eşleştirme kodunu kaydedin.");
                    List<DisplayLayout.Display> layout = null;
                    if (useLayout) {
                        List<PairedConnection.Display> live;
                        using (var query = PairedConnection.Connect(info, Encoding.ASCII.GetBytes("ScreenWeave.Displays.v1........."))) {
                            live = PairedConnection.ReadDisplays(query.Stream);
                        }
                        layout = DisplayLayout.Load();
                        if (!DisplayLayout.SameTopology(layout, DisplayLayout.Defaults(windowsScreens, live))) {
                            throw new InvalidOperationException("Ekranlar değişti; Adım 2'de düzeni yeniden kaydedin.");
                        }
                    }
                    connection = PairedConnection.Connect(info, Encoding.ASCII.GetBytes("ScreenWeave.Mouse.v1............"));
                    lock (gate) {
                        if (current != generation || !runningClient) return;
                        activeConnection = connection;
                    }
                    int ack = connection.Stream.ReadByte();
                    if (ack != 2 && ack != 6) throw new IOException("Linux fare sunucusu bağlantıyı kabul etmedi.");
                    if (useLayout && ack != 6) throw new InvalidOperationException("Linux'ta monitör seçimi iznini etkinleştirip tüm hedef ekranları seçin.");
                    if (!window.IsDisposed && window.IsHandleCreated) {
                        try {
                            window.BeginInvoke((Action)delegate {
                                if (current == generation && runningClient) {
                                    c3StatusLbl.ForeColor = BadgeReadyFg;
                                    c3StatusLbl.Text = useLayout
                                        ? "Bağlandı. Kayıtlı kenardan geçerek Linux'a geçebilirsiniz."
                                        : "Bağlandı. Windows faresi Linux'a aktarılıyor.";
                                }
                            });
                        } catch (InvalidOperationException) { }
                    }
                    WindowsCaptureSession.Run(connection.Stream, window, false, layout);
                } catch (Exception ex) { error = ex.Message; }
                finally {
                    if (connection != null) connection.Dispose();
                    lock (gate) { if (activeConnection == connection) activeConnection = null; }
                    if (!window.IsDisposed && window.IsHandleCreated) {
                        try {
                            window.BeginInvoke((Action)delegate {
                                lock (gate) { if (current != generation) return; runningClient = false; }
                                c3SendBtn.Text = "Windows faresini Linux'a gönder";
                                c3SendBtn.BackColor = AccentBlue;
                                if (error != null) {
                                    c3StatusLbl.ForeColor = AccentDanger;
                                    c3StatusLbl.Text = "Hata: " + error;
                                } else {
                                    c3StatusLbl.ForeColor = TextMuted;
                                    c3StatusLbl.Text = "Fare oturumu sona erdi.";
                                }
                            });
                        } catch (InvalidOperationException) { }
                    }
                }
            });
        };

        c3RecvBtn.Click += delegate {
            lock (gate) {
                if (runningClient) {
                    if (!receivingLinux) {
                        c3StatusLbl.ForeColor = BadgePendingFg;
                        c3StatusLbl.Text = "Önce fare gönderimini durdurun.";
                        return;
                    }
                    generation++;
                    runningClient = false;
                    receivingLinux = false;
                    if (activeConnection != null) { activeConnection.Dispose(); activeConnection = null; }
                    c3RecvBtn.Text = "Linux faresini bu bilgisayarda al";
                    c3StatusLbl.ForeColor = TextMuted;
                    c3StatusLbl.Text = "Fare alımı durduruldu.";
                    return;
                }
                runningClient = true;
                receivingLinux = true;
                generation++;
                c3RecvBtn.Text = "Fare alımını durdur";
                c3StatusLbl.ForeColor = AccentBlue;
                c3StatusLbl.Text = "Linux faresine bağlanılıyor…";
            }
            int current = generation;
            var screens = Screen.AllScreens;
            ThreadPool.QueueUserWorkItem(delegate {
                string error = null;
                PairedConnection connection = null;
                try {
                    var info = SetupConfig.LoadLinuxPairing();
                    if (info == null) throw new InvalidOperationException("Önce Linux eşleştirme kodunu kaydedin.");
                    connection = PairedConnection.Connect(info, Encoding.ASCII.GetBytes("ScreenWeave.Capture.v2.........."));
                    lock (gate) {
                        if (current != generation || !runningClient) return;
                        activeConnection = connection;
                    }
                    var displays = new List<object>();
                    foreach (var screen in screens) {
                        var bounds = screen.Bounds;
                        displays.Add(new { id = screen.DeviceName, x = bounds.X, y = bounds.Y, width = bounds.Width, height = bounds.Height, primary = screen.Primary });
                    }
                    byte[] payload = Encoding.UTF8.GetBytes(new JavaScriptSerializer().Serialize(displays));
                    if (payload.Length > 65536) throw new InvalidDataException("Windows ekran listesi çok büyük.");
                    byte[] length = BitConverter.GetBytes(IPAddress.HostToNetworkOrder(payload.Length));
                    connection.Stream.Write(length, 0, length.Length);
                    connection.Stream.Write(payload, 0, payload.Length);
                    connection.Stream.Flush();
                    if (connection.Stream.ReadByte() != 4) throw new IOException("Linux fare gönderimini kabul etmedi.");
                    if (!window.IsDisposed && window.IsHandleCreated) {
                        try {
                            window.BeginInvoke((Action)delegate {
                                if (current == generation && runningClient) {
                                    c3StatusLbl.ForeColor = BadgeReadyFg;
                                    c3StatusLbl.Text = "Bağlandı. Linux faresi bu bilgisayara geçebilir.";
                                }
                            });
                        } catch (InvalidOperationException) { }
                    }
                    using (var sink = new MouseInput(delegate(int x, int y) {
                        connection.Stream.WriteByte((byte)'R');
                        byte[] xb = BitConverter.GetBytes(IPAddress.HostToNetworkOrder(x));
                        byte[] yb = BitConverter.GetBytes(IPAddress.HostToNetworkOrder(y));
                        connection.Stream.Write(xb, 0, 4);
                        connection.Stream.Write(yb, 0, 4);
                        connection.Stream.Flush();
                    })) {
                        MouseSession.Receive(connection.Stream, sink.Apply, sink);
                    }
                } catch (Exception ex) { error = ex.Message; }
                finally {
                    if (connection != null) connection.Dispose();
                    lock (gate) { if (activeConnection == connection) activeConnection = null; }
                    if (!window.IsDisposed && window.IsHandleCreated) {
                        try {
                            window.BeginInvoke((Action)delegate {
                                lock (gate) { if (current != generation) return; runningClient = false; receivingLinux = false; }
                                c3RecvBtn.Text = "Linux faresini bu bilgisayarda al";
                                if (error != null) {
                                    c3StatusLbl.ForeColor = AccentDanger;
                                    c3StatusLbl.Text = "Hata: " + error;
                                } else {
                                    c3StatusLbl.ForeColor = TextMuted;
                                    c3StatusLbl.Text = "Fare oturumu sona erdi.";
                                }
                            });
                        } catch (InvalidOperationException) { }
                    }
                }
            });
        };

        window.FormClosing += delegate {
            stopClientSessions();
            if (controller != null) controller.StateChanged -= onControllerChanged;
        };

        string savedRole = SetupConfig.LoadRole();
        showView(savedRole);
        return window;
    }

    static void OpenLogDialog(Form owner) {
        using (var dialog = new Form()) {
            dialog.Text = "ScreenWeave — Tanı günlüğü";
            dialog.StartPosition = FormStartPosition.CenterParent;
            dialog.ClientSize = new Size(760, 440);
            dialog.MinimumSize = new Size(560, 320);
            dialog.Font = new Font("Segoe UI", 9f);
            var box = new TextBox {
                Multiline = true,
                ReadOnly = true,
                ScrollBars = ScrollBars.Both,
                WordWrap = false,
                Font = new Font("Consolas", 8.5f),
                Location = new Point(12, 12),
                Size = new Size(736, 376),
                Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right,
                Text = WallpaperServer.ReadRecentLogs(400)
            };
            var refreshBtn = StylePrimary(new Button {
                Text = "Yenile",
                Location = new Point(12, 396),
                Size = new Size(100, 32),
                Anchor = AnchorStyles.Bottom | AnchorStyles.Left
            });
            var clearBtn = StyleSecondary(new Button {
                Text = "Temizle",
                Location = new Point(120, 396),
                Size = new Size(100, 32),
                Anchor = AnchorStyles.Bottom | AnchorStyles.Left
            });
            var closeBtn = StyleSecondary(new Button {
                Text = "Kapat",
                Location = new Point(648, 396),
                Size = new Size(100, 32),
                Anchor = AnchorStyles.Bottom | AnchorStyles.Right
            });
            refreshBtn.Click += delegate {
                box.Text = WallpaperServer.ReadRecentLogs(400);
                box.SelectionStart = box.TextLength;
                box.ScrollToCaret();
            };
            clearBtn.Click += delegate {
                WallpaperServer.ClearLogs();
                box.Text = WallpaperServer.ReadRecentLogs(400);
            };
            closeBtn.Click += delegate { dialog.Close(); };
            dialog.Controls.AddRange(new Control[] { box, refreshBtn, clearBtn, closeBtn });
            box.SelectionStart = box.TextLength;
            box.ScrollToCaret();
            dialog.ShowDialog(owner);
        }
    }

    static void OpenDisplayModesDialog(Form owner) {
        using (var dialog = new Form()) {
            dialog.Text = "ScreenWeave — Yerel ekran çözünürlüğü";
            dialog.StartPosition = FormStartPosition.CenterParent;
            dialog.ClientSize = new Size(620, 340);
            dialog.MinimumSize = new Size(560, 310);
            dialog.Font = new Font("Segoe UI", 9.5f);

            var title = new Label { Text = "Yerel monitörler", Font = new Font("Segoe UI", 12f, FontStyle.Bold), AutoSize = true, Location = new Point(20, 16) };
            var list = new ListView {
                Location = new Point(20, 50),
                Size = new Size(580, 195),
                Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right,
                View = View.Details,
                FullRowSelect = true,
                MultiSelect = false
            };
            list.Columns.Add("Ekran", 200);
            list.Columns.Add("Çözünürlük", 130);
            list.Columns.Add("Konum", 130);
            list.Columns.Add("Ana ekran", 95);

            Action refresh = delegate {
                list.Items.Clear();
                foreach (Screen screen in Screen.AllScreens) {
                    var item = new ListViewItem(screen.DeviceName);
                    item.SubItems.Add(screen.Bounds.Width + " × " + screen.Bounds.Height);
                    item.SubItems.Add(screen.Bounds.X + ", " + screen.Bounds.Y);
                    item.SubItems.Add(screen.Primary ? "Evet" : "Hayır");
                    list.Items.Add(item);
                }
            };

            var modes = new ComboBox {
                Location = new Point(20, 260),
                Size = new Size(340, 28),
                DropDownStyle = ComboBoxStyle.DropDownList,
                Anchor = AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right
            };
            var apply = new Button {
                Text = "Çözünürlüğü uygula",
                Location = new Point(372, 258),
                Size = new Size(150, 32),
                Anchor = AnchorStyles.Bottom | AnchorStyles.Right,
                Enabled = false
            };
            var updateBtn = new Button {
                Text = "Yenile",
                Location = new Point(530, 258),
                Size = new Size(70, 32),
                Anchor = AnchorStyles.Bottom | AnchorStyles.Right
            };

            list.SelectedIndexChanged += delegate {
                modes.Items.Clear();
                apply.Enabled = false;
                if (list.SelectedItems.Count == 0) return;
                try {
                    string device = list.SelectedItems[0].Text;
                    var current = DisplayModes.Current(device);
                    foreach (var mode in DisplayModes.Available(device)) {
                        int index = modes.Items.Add(mode);
                        if (mode.width == current.width && mode.height == current.height &&
                            mode.frequency == current.frequency && mode.bitsPerPixel == current.bitsPerPixel) {
                            modes.SelectedIndex = index;
                        }
                    }
                    if (modes.SelectedIndex < 0 && modes.Items.Count > 0) modes.SelectedIndex = 0;
                    apply.Enabled = modes.Items.Count > 0;
                } catch (Exception e) { MessageBox.Show(dialog, e.Message, "Ekran ayarları"); }
            };

            apply.Click += delegate {
                if (list.SelectedItems.Count == 0 || modes.SelectedItem == null) return;
                string device = list.SelectedItems[0].Text;
                try {
                    var previous = DisplayModes.Current(device);
                    var selected = (DisplayModes.Mode)modes.SelectedItem;
                    DisplayModes.Apply(device, selected, false);
                    bool kept = false;
                    try {
                        if (ConfirmDisplayChange(dialog)) {
                            DisplayModes.Apply(device, selected, true);
                            kept = true;
                        }
                    } finally {
                        if (!kept) DisplayModes.Apply(device, previous, false);
                    }
                    refresh();
                } catch (Exception e) { MessageBox.Show(dialog, e.Message, "Ekran ayarları"); }
            };
            updateBtn.Click += delegate { refresh(); };

            dialog.Controls.AddRange(new Control[] { title, list, modes, apply, updateBtn });
            refresh();
            dialog.ShowDialog(owner);
        }
    }

    static bool ConfirmDisplayChange(Form owner) {
        using (var dialog = new Form())
        using (var timer = new System.Windows.Forms.Timer()) {
            dialog.Text = "Ekran ayarları";
            dialog.StartPosition = FormStartPosition.CenterScreen;
            dialog.ClientSize = new Size(390, 135);
            dialog.FormBorderStyle = FormBorderStyle.FixedDialog;
            dialog.ControlBox = false;
            dialog.ShowInTaskbar = false;
            var message = new Label { Location = new Point(20, 20), Size = new Size(350, 45) };
            var keep = new Button { Text = "Değişikliği koru", DialogResult = DialogResult.Yes, Location = new Point(75, 78), Size = new Size(130, 32) };
            var revert = new Button { Text = "Geri al", DialogResult = DialogResult.No, Location = new Point(215, 78), Size = new Size(100, 32) };
            dialog.Controls.AddRange(new Control[] { message, keep, revert });
            dialog.AcceptButton = keep;
            dialog.CancelButton = revert;
            var watch = Stopwatch.StartNew();
            Action tick = delegate {
                int remaining = Math.Max(0, 15 - (int)watch.Elapsed.TotalSeconds);
                message.Text = "Yeni ayarları korumak istiyor musunuz?\n" + remaining + " saniye içinde otomatik geri alınır.";
                if (remaining == 0) { dialog.DialogResult = DialogResult.No; dialog.Close(); }
            };
            timer.Interval = 250;
            timer.Tick += delegate { tick(); };
            tick();
            timer.Start();
            return dialog.ShowDialog(owner) == DialogResult.Yes;
        }
    }
}
