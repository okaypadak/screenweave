using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Windows.Forms;

static class MouseSharing {
    public static void Open() {
        using (var window = new Form()) {
            window.Text = "ScreenWeave - Fare paylaşımı";
            window.StartPosition = FormStartPosition.CenterScreen;
            window.ClientSize = new Size(660, 515);
            window.MinimumSize = new Size(676, 554);
            var title = new Label { Text = "Yerel monitörler", Font = new Font(SystemFonts.MessageBoxFont.FontFamily, 15, FontStyle.Bold), AutoSize = true, Location = new Point(20, 18) };
            var linuxDisplays=new System.Collections.Generic.List<PairedConnection.Display>();
            var list = new ListView { Location = new Point(24, 55), Size = new Size(610, 205), Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right, View = View.Details, FullRowSelect = true, MultiSelect = false };
            list.Columns.Add("Ekran", 200); list.Columns.Add("Çözünürlük", 140); list.Columns.Add("Konum", 140); list.Columns.Add("Ana ekran", 100);
            Action refresh = delegate {
                list.Items.Clear();
                foreach (Screen screen in Screen.AllScreens) {
                    var item = new ListViewItem(screen.DeviceName);
                    item.SubItems.Add(screen.Bounds.Width + " × " + screen.Bounds.Height);
                    item.SubItems.Add(screen.Bounds.X + ", " + screen.Bounds.Y);
                    item.SubItems.Add(screen.Primary ? "Evet" : "Hayır");
                    list.Items.Add(item);
                }
                foreach(var screen in linuxDisplays) {
                    var item=new ListViewItem("Linux · "+screen.Id) { Tag="remote" };
                    item.SubItems.Add(screen.Width+" × "+screen.Height);
                    item.SubItems.Add(screen.X+", "+screen.Y);
                    item.SubItems.Add("—");
                    list.Items.Add(item);
                }
            };
            var modes = new ComboBox { Location = new Point(24, 275), Size = new Size(390, 28), DropDownStyle = ComboBoxStyle.DropDownList, Anchor = AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right };
            var apply = new Button { Text = "Çözünürlüğü uygula", Location = new Point(430, 272), Size = new Size(175, 32), Anchor = AnchorStyles.Bottom | AnchorStyles.Right, Enabled = false };
            list.SelectedIndexChanged += delegate {
                modes.Items.Clear(); apply.Enabled = false;
                if (list.SelectedItems.Count == 0 || list.SelectedItems[0].Tag != null) return;
                try {
                    string device = list.SelectedItems[0].Text;
                    var current = DisplayModes.Current(device);
                    foreach (var mode in DisplayModes.Available(device)) {
                        int index = modes.Items.Add(mode);
                        if (mode.width == current.width && mode.height == current.height && mode.frequency == current.frequency && mode.bitsPerPixel == current.bitsPerPixel) modes.SelectedIndex = index;
                    }
                    if (modes.SelectedIndex < 0 && modes.Items.Count > 0) modes.SelectedIndex = 0;
                    apply.Enabled = modes.Items.Count > 0;
                } catch (Exception e) { MessageBox.Show(window, e.Message, "Ekran ayarları"); }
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
                        if (ConfirmDisplayChange(window)) {
                            DisplayModes.Apply(device, selected, true);
                            kept = true;
                        }
                    } finally {
                        if (!kept) DisplayModes.Apply(device, previous, false);
                    }
                    refresh();
                } catch (Exception e) { MessageBox.Show(window, e.Message, "Ekran ayarları"); }
            };
            var note = new Label { Text = "Ekranları getirip düzeni kaydederek iki yönlü fare paylaşımını kullanabilirsiniz. Gerçek cihazda doğrulama önerilir.", Location = new Point(24, 320), Size = new Size(600, 45), Anchor = AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right };
            var autoEdge=new CheckBox { Text="Windows faresini kayıtlı düzen kenarında Linux'a geçir (deneysel)", Checked=true, Location=new Point(24,370), Size=new Size(600,24), Anchor=AnchorStyles.Bottom|AnchorStyles.Left|AnchorStyles.Right };
            var layoutButton=new Button { Text="Ekran düzeni", Location=new Point(300,16), Size=new Size(145,32), Anchor=AnchorStyles.Top|AnchorStyles.Right, Enabled=false };
            layoutButton.Click+=delegate { try{DisplayLayout.Open(window,linuxDisplays);}catch(Exception e){MessageBox.Show(window,e.Message,"Ekran düzeni");} };
            var fetchLinux=new Button { Text="Linux ekranlarını getir", Location=new Point(455,16), Size=new Size(175,32), Anchor=AnchorStyles.Top|AnchorStyles.Right };
            fetchLinux.Click+=delegate {
                fetchLinux.Enabled=false;
                System.Threading.ThreadPool.QueueUserWorkItem(delegate {
                    string error=null;System.Collections.Generic.List<PairedConnection.Display> displays=null;
                    try {
                        string path=Path.Combine(Panorama.Root,"linux-server.dpapi");
                        byte[] raw=System.Security.Cryptography.ProtectedData.Unprotect(File.ReadAllBytes(path),null,System.Security.Cryptography.DataProtectionScope.CurrentUser);
                        var info=PairedConnection.Parse(System.Text.Encoding.UTF8.GetString(raw));
                        using(var connection=PairedConnection.Connect(info,System.Text.Encoding.ASCII.GetBytes("ScreenWeave.Displays.v1.........")))
                            displays=PairedConnection.ReadDisplays(connection.Stream);
                    } catch(Exception e) { error=e.Message; }
                    if(window.IsDisposed || !window.IsHandleCreated)return;
                    try { window.BeginInvoke((Action)delegate {
                        fetchLinux.Enabled=true;
                        if(error!=null){MessageBox.Show(window,error,"Linux ekranları");return;}
                        linuxDisplays=displays;layoutButton.Enabled=displays.Count>0;refresh();
                        note.Text="Windows ve eşleştirilmiş Linux ekranları gösteriliyor. Linux boyutları oturumun mantıksal koordinatlarıdır.";
                    }); } catch(InvalidOperationException) { }
                });
            };
            var update = new Button { Text = "Yenile", Location = new Point(24, 405), Size = new Size(110, 32), Anchor = AnchorStyles.Bottom | AnchorStyles.Left };
            update.Click += delegate { refresh(); };
            var deskflow = new Button { Text = "Deskflow'u aç", Location = new Point(145, 405), Size = new Size(130, 32), Anchor = AnchorStyles.Bottom | AnchorStyles.Left };
            deskflow.Click += delegate { OpenDeskflow(); };
            var pair = new Button { Text = "Linux eşleştirme", Location = new Point(286, 405), Size = new Size(150, 32), Anchor = AnchorStyles.Bottom | AnchorStyles.Left };
            pair.Click += delegate { PairLinux(window); };
            var connect = new Button { Text = "Linux sunucusuna bağlan", Location = new Point(445, 405), Size = new Size(185, 32), Anchor = AnchorStyles.Bottom | AnchorStyles.Left };
            var receiveLinux = new Button { Text = "Linux faresini al", Location = new Point(24, 465), Size = new Size(180, 32), Anchor = AnchorStyles.Bottom | AnchorStyles.Left };
            object gate=new object(); PairedConnection active=null; bool running=false; bool receivingLinux=false; int generation=0;
            connect.Click += delegate {
                lock(gate) {
                    if(running) {
                        if(receivingLinux){MessageBox.Show(window,"Önce Linux faresini almayı durdurun.");return;}
                        generation++;running=false;
                        if(active!=null){active.Dispose();active=null;}
                        connect.Text="Linux sunucusuna bağlan";
                        return;
                    }
                    running=true;generation++;connect.Text="Fare gönderimini durdur";
                }
                int current=generation;
                bool useLayout=autoEdge.Checked;
                var windowsScreens=Screen.AllScreens;
                System.Threading.ThreadPool.QueueUserWorkItem(delegate {
                    string error=null;PairedConnection connection=null;
                    try {
                        string path=Path.Combine(Panorama.Root,"linux-server.dpapi");
                        byte[] data=System.Security.Cryptography.ProtectedData.Unprotect(File.ReadAllBytes(path),null,System.Security.Cryptography.DataProtectionScope.CurrentUser);
                        var info=PairedConnection.Parse(System.Text.Encoding.UTF8.GetString(data));
                        System.Collections.Generic.List<DisplayLayout.Display> layout=null;
                        if(useLayout){
                            System.Collections.Generic.List<PairedConnection.Display> live;
                            using(var query=PairedConnection.Connect(info,System.Text.Encoding.ASCII.GetBytes("ScreenWeave.Displays.v1.........")))
                                live=PairedConnection.ReadDisplays(query.Stream);
                            layout=DisplayLayout.Load();
                            if(!DisplayLayout.SameTopology(layout,DisplayLayout.Defaults(windowsScreens,live)))
                                throw new InvalidOperationException("Ekranlar değişti; düzeni yeniden kaydedin.");
                        }
                        connection=PairedConnection.Connect(info,System.Text.Encoding.ASCII.GetBytes("ScreenWeave.Mouse.v1............"));
                        lock(gate) {
                            if(current!=generation || !running)return;
                            active=connection;
                        }
                        int acknowledgement=connection.Stream.ReadByte();
                        if(acknowledgement!=2 && acknowledgement!=6)throw new IOException("Linux fare sunucusu bağlantıyı kabul etmedi.");
                        if(useLayout && acknowledgement!=6)throw new InvalidOperationException("Linux'ta monitör seçimi iznini etkinleştirip tüm hedef ekranları seçin.");
                        WindowsCaptureSession.Run(connection.Stream,window,false,layout);
                    } catch(Exception ex) { error=ex.Message; }
                    finally {
                        if(connection!=null)connection.Dispose();
                        lock(gate){if(active==connection)active=null;}
                        if(!window.IsDisposed && window.IsHandleCreated) {
                            try { window.BeginInvoke((Action)delegate {
                                lock(gate){if(current!=generation)return;running=false;}
                                connect.Text="Linux sunucusuna bağlan";
                                if(error!=null)MessageBox.Show(window,error,"Linux fare bağlantısı");
                            }); } catch(InvalidOperationException) { }
                        }
                    }
                });
            };
            receiveLinux.Click+=delegate {
                lock(gate) {
                    if(running) {
                        if(!receivingLinux){MessageBox.Show(window,"Önce fare gönderimini durdurun.");return;}
                        generation++;running=false;receivingLinux=false;
                        if(active!=null){active.Dispose();active=null;}
                        receiveLinux.Text="Linux faresini al";return;
                    }
                    running=true;receivingLinux=true;generation++;receiveLinux.Text="Fare alımını durdur";
                }
                int current=generation;
                var screens=Screen.AllScreens;
                System.Threading.ThreadPool.QueueUserWorkItem(delegate {
                    string error=null;PairedConnection connection=null;
                    try {
                        string path=Path.Combine(Panorama.Root,"linux-server.dpapi");
                        byte[] raw=System.Security.Cryptography.ProtectedData.Unprotect(File.ReadAllBytes(path),null,System.Security.Cryptography.DataProtectionScope.CurrentUser);
                        var info=PairedConnection.Parse(System.Text.Encoding.UTF8.GetString(raw));
                        connection=PairedConnection.Connect(info,System.Text.Encoding.ASCII.GetBytes("ScreenWeave.Capture.v2.........."));
                        lock(gate){if(current!=generation || !running)return;active=connection;}
                        var displays=new System.Collections.Generic.List<object>();
                        foreach(var screen in screens){var bounds=screen.Bounds;displays.Add(new {id=screen.DeviceName,x=bounds.X,y=bounds.Y,width=bounds.Width,height=bounds.Height,primary=screen.Primary});}
                        byte[] payload=System.Text.Encoding.UTF8.GetBytes(new System.Web.Script.Serialization.JavaScriptSerializer().Serialize(displays));
                        if(payload.Length>65536)throw new InvalidDataException("Windows ekran listesi çok büyük.");
                        byte[] length=BitConverter.GetBytes(System.Net.IPAddress.HostToNetworkOrder(payload.Length));
                        connection.Stream.Write(length,0,length.Length);connection.Stream.Write(payload,0,payload.Length);connection.Stream.Flush();
                        if(connection.Stream.ReadByte()!=4)throw new IOException("Linux fare gönderimini kabul etmedi.");
                        using(var sink=new MouseInput(delegate(int x,int y){
                            connection.Stream.WriteByte((byte)'R');
                            byte[] xb=BitConverter.GetBytes(System.Net.IPAddress.HostToNetworkOrder(x));
                            byte[] yb=BitConverter.GetBytes(System.Net.IPAddress.HostToNetworkOrder(y));
                            connection.Stream.Write(xb,0,4);connection.Stream.Write(yb,0,4);connection.Stream.Flush();
                        })) MouseSession.Receive(connection.Stream,sink.Apply,sink);
                    } catch(Exception ex){error=ex.Message;}
                    finally {
                        if(connection!=null)connection.Dispose();
                        lock(gate){if(active==connection)active=null;}
                        if(!window.IsDisposed && window.IsHandleCreated)try{window.BeginInvoke((Action)delegate {
                            lock(gate){if(current!=generation)return;running=false;receivingLinux=false;}
                            receiveLinux.Text="Linux faresini al";
                            if(error!=null)MessageBox.Show(window,error,"Linux fare bağlantısı");
                        });}catch(InvalidOperationException){}
                    }
                });
            };
            window.FormClosing += delegate { lock(gate){generation++;running=false;if(active!=null){active.Dispose();active=null;}} };
            window.Controls.AddRange(new Control[] { title, layoutButton, fetchLinux, list, modes, apply, note, autoEdge, update, deskflow, pair, connect, receiveLinux });
            refresh();
            window.ShowDialog();
        }
    }

    static void PairLinux(Form owner) {
        using(var dialog=new Form()) {
            dialog.Text="Linux eşleştirme";dialog.StartPosition=FormStartPosition.CenterParent;
            dialog.ClientSize=new Size(540,280);dialog.MinimumSize=new Size(440,260);
            var label=new Label { Text="Linux'ta oluşturulan dört satırı yapıştırın. Bilgi gizli eşleştirme anahtarı içerir.", Location=new Point(20,15), Size=new Size(490,35), Anchor=AnchorStyles.Top|AnchorStyles.Left|AnchorStyles.Right };
            var value=new TextBox { Multiline=true, ScrollBars=ScrollBars.Vertical, Location=new Point(20,55), Size=new Size(500,145), Anchor=AnchorStyles.Top|AnchorStyles.Bottom|AnchorStyles.Left|AnchorStyles.Right };
            var save=new Button { Text="Eşleştirmeyi kaydet", Location=new Point(20,220), Size=new Size(170,32), Anchor=AnchorStyles.Bottom|AnchorStyles.Left };
            save.Click+=delegate {
                try {
                    PairedConnection.Parse(value.Text);
                    byte[] raw=System.Text.Encoding.UTF8.GetBytes(value.Text);
                    byte[] protectedData=System.Security.Cryptography.ProtectedData.Protect(raw,null,System.Security.Cryptography.DataProtectionScope.CurrentUser);
                    string path=Path.Combine(Panorama.Root,"linux-server.dpapi");
                    string temp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
                    try {
                        File.WriteAllBytes(temp,protectedData);
                        if(File.Exists(path))File.Replace(temp,path,null);else File.Move(temp,path);
                    } finally { if(File.Exists(temp))File.Delete(temp); }
                    value.Clear();dialog.DialogResult=DialogResult.OK;dialog.Close();
                } catch(Exception error) { MessageBox.Show(dialog,error.Message,"Eşleştirme kaydedilemedi"); }
            };
            dialog.Controls.AddRange(new Control[]{label,value,save});
            dialog.ShowDialog(owner);
        }
    }

    static bool ConfirmDisplayChange(Form owner) {
        using (var dialog = new Form())
        using (var timer = new Timer()) {
            dialog.Text = "Ekran ayarları"; dialog.StartPosition = FormStartPosition.CenterScreen;
            dialog.ClientSize = new Size(390, 135); dialog.FormBorderStyle = FormBorderStyle.FixedDialog;
            dialog.ControlBox = false; dialog.ShowInTaskbar = false;
            var message = new Label { Location = new Point(20, 20), Size = new Size(350, 45) };
            var keep = new Button { Text = "Değişikliği koru", DialogResult = DialogResult.Yes, Location = new Point(75, 78), Size = new Size(130, 32) };
            var revert = new Button { Text = "Geri al", DialogResult = DialogResult.No, Location = new Point(215, 78), Size = new Size(100, 32) };
            dialog.Controls.AddRange(new Control[] { message, keep, revert });
            dialog.AcceptButton = keep; dialog.CancelButton = revert;
            var watch = Stopwatch.StartNew();
            Action tick = delegate {
                int remaining = Math.Max(0, 15 - (int)watch.Elapsed.TotalSeconds);
                message.Text = "Yeni ayarları korumak istiyor musunuz?\n" + remaining + " saniye içinde otomatik geri alınır.";
                if (remaining == 0) { dialog.DialogResult = DialogResult.No; dialog.Close(); }
            };
            timer.Interval = 250; timer.Tick += delegate { tick(); }; tick(); timer.Start();
            return dialog.ShowDialog(owner) == DialogResult.Yes;
        }
    }

    static void OpenDeskflow() {
        string[] candidates = {
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "Deskflow", "deskflow.exe"),
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86), "Deskflow", "deskflow.exe")
        };
        foreach (string path in candidates) {
            if (!File.Exists(path)) continue;
            try { Process.Start(path); }
            catch (Exception e) { MessageBox.Show(e.Message, "Fare paylaşımı"); }
            return;
        }
        MessageBox.Show("Deskflow bulunamadı. Fare paylaşımı için Deskflow'u kurun ve tekrar deneyin.", "Fare paylaşımı");
    }
}
