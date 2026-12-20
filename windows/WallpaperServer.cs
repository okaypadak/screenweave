using System;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Net.Security;
using System.Security.Authentication;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Threading;
using System.Text;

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
    public static void Package(string address,string peer,string folder){
        var ip=IPAddress.Parse(address);
        var client=IPAddress.Parse(peer);
        if(ip.AddressFamily!=AddressFamily.InterNetwork || client.AddressFamily!=AddressFamily.InterNetwork ||
           ip.Equals(IPAddress.Any) || client.Equals(IPAddress.Any))throw new ArgumentException("IPv4 adreslerini kontrol et.");
        Directory.CreateDirectory(folder);
        using(var cert=Certificate())
        using(var hash=SHA256.Create()){
            File.WriteAllLines(Path.Combine(folder,"pair.txt"),new[]{ip.ToString(),Port.ToString(),
                Convert.ToBase64String(hash.ComputeHash(cert.RawData)),Convert.ToBase64String(Token())});
        }
        foreach(var file in new[]{"kde.py","screenweave.png","idle-dim-tray.py","fedora-setup-idle-dim-tray.desktop"})
            File.Copy(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,file),Path.Combine(folder,file),true);
        File.WriteAllText(PathFor("peer.txt"),client.ToString());
        File.WriteAllText(PathFor("bind.txt"),ip.ToString());
    }
    IPAddress allowed;
    TcpListener listener;
    volatile bool stopping;
    Thread thread;
    X509Certificate2 certificate;
    byte[] token;
    public void Start(){
        if(!File.Exists(PathFor("peer.txt"))) throw new InvalidOperationException("Önce KDE eşleştirme paketi oluştur.");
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
        byte[] supplied=Read(stream,32);
        int diff=0;for(int i=0;i<32;i++)diff|=supplied[i]^secret[i];
        if(diff!=0)return "invalid-token";
        var previous=Read(stream,32);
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
                    using(var client=listener.AcceptTcpClient()){
                        if(!((IPEndPoint)client.Client.RemoteEndPoint).Address.Equals(allowed)) continue;
                        client.ReceiveTimeout=4000;client.SendTimeout=4000;
                        using(var ssl=new SslStream(client.GetStream(),false)){
                            ssl.AuthenticateAsServer(certificate,false,SslProtocols.Tls12,false);
                            Status(Reply(ssl,token,Panorama.Laptop));
                        }
                    }
                }catch(Exception ex){
                    if(!stopping){Status(ex.GetType().Name);System.Diagnostics.Debug.WriteLine(ex);Thread.Sleep(100);}
                }
            }
        }finally{certificate.Dispose();}
    }
    public void Dispose(){
        stopping=true;if(listener!=null)listener.Stop();
        if(thread==null && certificate!=null)certificate.Dispose();
    }
}
