using System;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Net.Security;
using System.Security.Authentication;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Threading;
using System.Collections.Generic;

sealed class WallpaperServer : IDisposable {
    const int Port=47831;
    static string PathFor(string name){ return Path.Combine(Panorama.Root,name); }
    static byte[] Key(string name,Func<byte[]> create) {
        string file=PathFor(name);
        if(!File.Exists(file)) File.WriteAllBytes(file,ProtectedData.Protect(create(),null,DataProtectionScope.CurrentUser));
        return ProtectedData.Unprotect(File.ReadAllBytes(file),null,DataProtectionScope.CurrentUser);
    }
    static X509Certificate2 Certificate(){
        byte[] raw=Key("server.dpapi",delegate{
            using(var rsa=new RSACryptoServiceProvider(2048)){
                rsa.PersistKeyInCsp=false;
                var req=new CertificateRequest("CN=ScreenWeave",rsa,HashAlgorithmName.SHA256,RSASignaturePadding.Pkcs1);
                using(var cert=req.CreateSelfSigned(DateTimeOffset.UtcNow.AddDays(-1),DateTimeOffset.UtcNow.AddYears(5)))
                    return cert.Export(X509ContentType.Pfx);
            }
        });
        return new X509Certificate2(raw,"",X509KeyStorageFlags.UserKeySet);
    }
    static byte[] Token(){
        return Key("pair.dpapi",delegate{var b=new byte[32];using(var rng=RandomNumberGenerator.Create())rng.GetBytes(b);return b;});
    }
    public static void Configure(string address,string peer){
        var ip=IPAddress.Parse(address);
        var client=IPAddress.Parse(peer);
        if(ip.AddressFamily!=AddressFamily.InterNetwork || client.AddressFamily!=AddressFamily.InterNetwork ||
           ip.Equals(IPAddress.Any) || client.Equals(IPAddress.Any))throw new ArgumentException("IPv4 adreslerini kontrol et.");
        File.WriteAllText(PathFor("peer.txt"),client.ToString());
        File.WriteAllText(PathFor("bind.txt"),ip.ToString());
    }
    public static bool Configured {
        get { return File.Exists(PathFor("bind.txt")) && File.Exists(PathFor("peer.txt")); }
    }
    public static string FormatPairing(IPAddress ip, byte[] fingerprint, byte[] secret){
        return String.Join("\r\n",new[]{ip.ToString(),Port.ToString(System.Globalization.CultureInfo.InvariantCulture),
            Convert.ToBase64String(fingerprint),Convert.ToBase64String(secret)})+"\r\n";
    }
    public static string PairingText(){
        var ip=IPAddress.Parse(File.ReadAllText(PathFor("bind.txt")).Trim());
        using(var cert=Certificate())
        using(var hash=SHA256.Create()){
            return FormatPairing(ip,hash.ComputeHash(cert.RawData),Token());
        }
    }
    IPAddress allowed;
    TcpListener listener;
    volatile bool stopping;
    Thread thread;
    X509Certificate2 certificate;
    byte[] token;
    readonly object clientsLock = new object();
    readonly List<TcpClient> clients = new List<TcpClient>();
    TcpClient mouseClient;
    bool captureActive;
    bool mouseEnabled;
    bool captureEnabled;
    readonly System.Windows.Forms.Control dispatcher;
    public WallpaperServer() {}
    public WallpaperServer(System.Windows.Forms.Control uiDispatcher){dispatcher=uiDispatcher;}
    public bool CaptureEnabled {
        get { lock(clientsLock) return captureEnabled; }
        set { lock(clientsLock) { captureEnabled=value; if(!value && captureActive && mouseClient!=null)mouseClient.Close(); } }
    }
    public bool MouseEnabled {
        get { lock(clientsLock) return mouseEnabled; }
        set {
            lock(clientsLock) {
                mouseEnabled=value;
                if(!value && !captureActive && mouseClient!=null) mouseClient.Close();
            }
        }
    }
    static readonly byte[] MouseRequest = System.Text.Encoding.ASCII.GetBytes("ScreenWeave.Mouse.v1............");
    static readonly byte[] DisplaysRequest = System.Text.Encoding.ASCII.GetBytes("ScreenWeave.Displays.v1.........");
    static readonly byte[] CaptureRequest = System.Text.Encoding.ASCII.GetBytes("ScreenWeave.Capture.v1..........");
    static readonly byte[] CaptureLayoutRequest = System.Text.Encoding.ASCII.GetBytes("ScreenWeave.Capture.v2..........");
    static readonly byte[] LayoutPut = System.Text.Encoding.ASCII.GetBytes("ScreenWeave.LayoutPut.v1........");
    static readonly byte[] LogPushRequest = System.Text.Encoding.ASCII.GetBytes("ScreenWeave.LogPush.v1..........");
    public void Start(){
        if(!Configured) throw new InvalidOperationException("Önce KDE ağ ayarlarından adresleri kaydet.");
        allowed=IPAddress.Parse(File.ReadAllText(PathFor("peer.txt")).Trim());
        certificate=Certificate();token=Token();
        listener=new TcpListener(IPAddress.Parse(File.ReadAllText(PathFor("bind.txt")).Trim()),Port);
        listener.Start(4);
        thread=new Thread(Serve){IsBackground=true};thread.Start();
    }
    static byte[] Read(Stream s,int count){
        byte[] b=new byte[count];
        for(int n=0;n<count;){int got=s.Read(b,n,count-n);if(got==0)throw new EndOfStreamException();n+=got;}
        return b;
    }
    public static string Reply(Stream stream,byte[] secret,string file){
        return Reply(stream,secret,file,null);
    }
    public static string Reply(Stream stream,byte[] secret,string file,Action<Stream> mouse){
        return Reply(stream,secret,file,mouse,null);
    }
    public static string Reply(Stream stream,byte[] secret,string file,Action<Stream> mouse,Action<Stream> capture){
        return Reply(stream,secret,file,mouse,capture,null);
    }
    public static string Reply(Stream stream,byte[] secret,string file,Action<Stream> mouse,Action<Stream> capture,Action<Stream,List<DisplayLayout.Display>> captureLayout){
        return Reply(stream,secret,file,mouse,capture,captureLayout,null);
    }
    public static string Reply(Stream stream,byte[] secret,string file,Action<Stream> mouse,Action<Stream> capture,Action<Stream,List<DisplayLayout.Display>> captureLayout,Action<string> clipboardPut){
        byte[] supplied=Read(stream,32);
        int diff=0;for(int i=0;i<32;i++)diff|=supplied[i]^secret[i];
        if(diff!=0)return "invalid-token";
        var previous=Read(stream,32);
        bool captureLayoutRequest=true;
        for(int i=0;i<32;i++)if(previous[i]!=CaptureLayoutRequest[i])captureLayoutRequest=false;
        if(captureLayoutRequest){
            if(captureLayout==null){stream.WriteByte(0);stream.Flush();return "capture-disabled";}
            List<DisplayLayout.Display> layout;
            try {
                int length=IPAddress.NetworkToHostOrder(BitConverter.ToInt32(Read(stream,4),0));
                if(length<=0 || length>65536)throw new InvalidDataException("Düzen boyutu geçersiz.");
                string json=new System.Text.UTF8Encoding(false,true).GetString(Read(stream,length));
                layout=DisplayLayout.Deserialize(json);
                if(!DisplayLayout.MatchesLocalWindows(layout))throw new InvalidDataException("Windows ekranları değişti.");
            }catch(ArgumentException ex){Log("capture-invalid-layout: "+ex.Message);stream.WriteByte(0);stream.Flush();return "capture-invalid-layout";}
            catch(InvalidDataException ex){Log("capture-invalid-layout: "+ex.Message);stream.WriteByte(0);stream.Flush();return "capture-invalid-layout";}
            catch(InvalidOperationException ex){Log("capture-invalid-layout: "+ex.Message);stream.WriteByte(0);stream.Flush();return "capture-invalid-layout";}
            catch(IOException ex){Log("capture-invalid-layout: "+ex.Message);stream.WriteByte(0);stream.Flush();return "capture-invalid-layout";}
            Log("capture-v2-accepted displays="+layout.Count);
            captureLayout(stream,layout);return "capture-ended";
        }
        bool clipboardPutRequest=true;
        for(int i=0;i<32;i++)if(previous[i]!=ClipboardSync.PutRequest[i])clipboardPutRequest=false;
        if(clipboardPutRequest){
            try{
                int length=IPAddress.NetworkToHostOrder(BitConverter.ToInt32(Read(stream,4),0));
                if(length<=0 || length>ClipboardSync.MaxBytes)throw new InvalidDataException("Pano metni boyutu geçersiz.");
                string text=ClipboardSync.DecodePayload(Read(stream,length));
                if(clipboardPut!=null)clipboardPut(text);
                stream.WriteByte(ClipboardSync.AckByte);stream.Flush();return "clipboard-received";
            }catch(Exception ex){
                if(!(ex is ArgumentException) && !(ex is IOException) && !(ex is InvalidDataException))throw;
                stream.WriteByte(0);stream.Flush();return "clipboard-rejected";
            }
        }
        bool logPushRequest=true;
        for(int i=0;i<32;i++)if(previous[i]!=LogPushRequest[i])logPushRequest=false;
        if(logPushRequest){
            try{
                int length=IPAddress.NetworkToHostOrder(BitConverter.ToInt32(Read(stream,4),0));
                if(length<=0 || length>65536)throw new InvalidDataException("Log boyutu geçersiz.");
                string text=new System.Text.UTF8Encoding(false,true).GetString(Read(stream,length));
                foreach(string rawLine in text.Replace("\r\n","\n").Split('\n')){
                    string line=rawLine.Trim();
                    if(line.Length>0)Log("[linux] "+line);
                }
                stream.WriteByte(7);stream.Flush();return "log-received";
            }catch(Exception ex){
                if(!(ex is ArgumentException) && !(ex is IOException) && !(ex is InvalidDataException))throw;
                stream.WriteByte(0);stream.Flush();return "log-rejected";
            }
        }
        bool layoutRequest=true;
        for(int i=0;i<32;i++)if(previous[i]!=LayoutPut[i])layoutRequest=false;
        if(layoutRequest){
            try{
                int length=IPAddress.NetworkToHostOrder(BitConverter.ToInt32(Read(stream,4),0));
                if(length<=0 || length>65536)throw new InvalidDataException("Düzen boyutu geçersiz.");
                string json=new System.Text.UTF8Encoding(false,true).GetString(Read(stream,length));
                var layout=DisplayLayout.Deserialize(json);
                if(!DisplayLayout.MatchesLocalWindows(layout))throw new InvalidDataException("Windows ekranları değişti.");
                DisplayLayout.Save(layout);
                stream.WriteByte(5);stream.Flush();return "layout-saved";
            }catch(Exception ex){
                if(!(ex is ArgumentException) && !(ex is IOException) && !(ex is InvalidDataException) && !(ex is UnauthorizedAccessException) && !(ex is InvalidOperationException))throw;
                stream.WriteByte(0);stream.Flush();return "layout-rejected";
            }
        }
        bool captureRequest=true;
        for(int i=0;i<32;i++) if(previous[i]!=CaptureRequest[i]) captureRequest=false;
        if(captureRequest){
            if(capture==null){stream.WriteByte(0);return "capture-disabled";}
            capture(stream);return "capture-ended";
        }
        bool displaysRequest=true;
        for(int i=0;i<32;i++) if(previous[i]!=DisplaysRequest[i]) displaysRequest=false;
        if(displaysRequest){
            var displays=new List<object>();
            foreach(var screen in System.Windows.Forms.Screen.AllScreens){
                var bounds=screen.Bounds;
                displays.Add(new { id=screen.DeviceName, x=bounds.X, y=bounds.Y,
                    width=bounds.Width, height=bounds.Height, primary=screen.Primary });
            }
            byte[] payload=System.Text.Encoding.UTF8.GetBytes(new System.Web.Script.Serialization.JavaScriptSerializer().Serialize(displays));
            if(payload.Length>65536)throw new InvalidOperationException("Ekran listesi çok büyük.");
            stream.WriteByte(3);
            byte[] length=BitConverter.GetBytes(IPAddress.HostToNetworkOrder(payload.Length));
            stream.Write(length,0,length.Length);stream.Write(payload,0,payload.Length);
            return "displays-sent";
        }
        bool mouseRequest=true;
        for(int i=0;i<32;i++) if(previous[i]!=MouseRequest[i]) mouseRequest=false;
        if(mouseRequest){
            if(mouse==null){stream.WriteByte(0);return "mouse-disabled";}
            mouse(stream);return "mouse-ended";
        }
        if(!File.Exists(file)){stream.WriteByte(0);return "no-image";}
        var data=File.ReadAllBytes(file);
        using(var sha=SHA256.Create()){
            if(Convert.ToBase64String(previous)==Convert.ToBase64String(sha.ComputeHash(data))){
                stream.WriteByte(0);return "up-to-date";
            }
        }
        stream.WriteByte(1);
        var size=BitConverter.GetBytes(IPAddress.HostToNetworkOrder(data.Length));
        stream.Write(size,0,4);stream.Write(data,0,data.Length);
        return "sent";
    }
    static readonly object logLock = new object();
    public static string ReadRecentLogs(int maxLines) {
        try {
            string path = PathFor("mouse-debug.log");
            lock (logLock) {
                if (!File.Exists(path)) return "Henüz tanı kaydı yok.";
                var lines = File.ReadAllLines(path);
                if (lines.Length == 0) return "Henüz tanı kaydı yok.";
                int start = Math.Max(0, lines.Length - maxLines);
                return string.Join(Environment.NewLine, lines, start, lines.Length - start);
            }
        } catch (IOException ex) { return "Günlük okunamadı: " + ex.Message; }
    }
    public static void ClearLogs() {
        try {
            string path = PathFor("mouse-debug.log");
            lock (logLock) {
                if (File.Exists(path)) File.WriteAllText(path, "");
            }
        } catch (IOException) { } catch (UnauthorizedAccessException) { }
    }
    public static void Log(string message) {
        try {
            string path = PathFor("mouse-debug.log");
            lock (logLock) {
                if (File.Exists(path) && new FileInfo(path).Length > 262144) {
                    File.WriteAllText(path, "");
                }
                File.AppendAllText(path, DateTime.UtcNow.ToString("o") + " " + message + Environment.NewLine);
            }
        } catch (IOException) { } catch (UnauthorizedAccessException) { }
    }
    string lastStatus;
    DateTime lastUpdate;
    void Status(string status){
        var now=DateTime.UtcNow;
        if(lastStatus==status && (now-lastUpdate).TotalMinutes<1)return;
        lastStatus=status;lastUpdate=now;
        try{File.WriteAllText(PathFor("kde-status.txt"),now.ToString("o")+" "+status);}
        catch(IOException){}catch(UnauthorizedAccessException){}
    }
    void Serve(){
        Status("listening");
        try{
            while(!stopping){
                try{
                    var client=listener.AcceptTcpClient();
                    if(!((IPEndPoint)client.Client.RemoteEndPoint).Address.Equals(allowed)){client.Close();continue;}
                    lock(clientsLock){
                        if(stopping || clients.Count>=4){client.Close();continue;}
                        clients.Add(client);
                    }
                    ThreadPool.QueueUserWorkItem(delegate { Handle(client); });
                }catch(Exception ex){
                    if(!stopping){Status(ex.GetType().Name);System.Diagnostics.Debug.WriteLine(ex);Thread.Sleep(100);}
                }
            }
        }finally{
            lock(clientsLock){while(clients.Count>0)Monitor.Wait(clientsLock);}
            certificate.Dispose();
        }
    }
    void Handle(TcpClient client){
        try{
            using(client){
                client.ReceiveTimeout=4000;client.SendTimeout=4000;
                using(var ssl=new SslStream(client.GetStream(),false)){
                    ssl.AuthenticateAsServer(certificate,false,SslProtocols.Tls12,false);
                    Action<Stream> mouse=null;
                    Action<Stream> capture=null;
                    Action<Stream,List<DisplayLayout.Display>> captureLayout=null;
                    lock(clientsLock){
                        if(mouseEnabled && mouseClient==null){
                            mouse=delegate(Stream input){
                                bool accepted;
                                lock(clientsLock){
                                    accepted=mouseEnabled && mouseClient==null;
                                    if(accepted)mouseClient=client;
                                }
                                if(!accepted){input.WriteByte(0);input.Flush();return;}
                                try{
                                    input.WriteByte(2);input.Flush();
                                    using(var sink=new MouseInput(delegate(int x,int y){
                                        input.WriteByte((byte)'R');
                                        var xb=BitConverter.GetBytes(IPAddress.HostToNetworkOrder(x));
                                        var yb=BitConverter.GetBytes(IPAddress.HostToNetworkOrder(y));
                                        input.Write(xb,0,4);input.Write(yb,0,4);input.Flush();
                                    })) MouseSession.Receive(input,sink.Apply,sink);
                                }finally{lock(clientsLock){if(mouseClient==client)mouseClient=null;}}
                            };
                        }
                        if(captureEnabled && mouseClient==null && dispatcher!=null){
                            capture=delegate(Stream output){
                                bool accepted;
                                lock(clientsLock){accepted=captureEnabled && mouseClient==null;if(accepted){mouseClient=client;captureActive=true;}}
                                if(!accepted){output.WriteByte(0);output.Flush();return;}
                                try{WindowsCaptureSession.Run(output,dispatcher);}
                                finally{lock(clientsLock){if(mouseClient==client){mouseClient=null;captureActive=false;}}}
                            };
                            captureLayout=delegate(Stream output,List<DisplayLayout.Display> layout){
                                bool accepted;
                                lock(clientsLock){accepted=captureEnabled && mouseClient==null;if(accepted){mouseClient=client;captureActive=true;}}
                                if(!accepted){output.WriteByte(0);output.Flush();return;}
                                try{WindowsCaptureSession.Run(output,dispatcher,true,layout);}
                                finally{lock(clientsLock){if(mouseClient==client){mouseClient=null;captureActive=false;}}}
                            };
                        }
                    }
                    Action<string> clipboardPut=delegate(string text){ ClipboardSync.ApplyRemote(dispatcher,text); };
                    Status(Reply(ssl,token,Panorama.Laptop,mouse,capture,captureLayout,clipboardPut));
                }
            }
        }catch(Exception ex){if(!stopping){Status(ex.GetType().Name);Log("server-error "+ex.GetType().Name+": "+ex.Message);System.Diagnostics.Debug.WriteLine(ex);}}
        finally{lock(clientsLock){clients.Remove(client);Monitor.PulseAll(clientsLock);}}
    }
    public void Dispose(){
        stopping=true;if(listener!=null)listener.Stop();
        lock(clientsLock){mouseEnabled=false;captureEnabled=false;foreach(var client in clients)client.Close();}
        if(thread==null && certificate!=null)certificate.Dispose();
    }
}
