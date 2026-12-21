using System;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Net.Security;
using System.Security.Authentication;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Collections.Generic;

// The four-line pairing data is transferred by the user over a trusted
// channel. The certificate pin is checked before the token is transmitted.
sealed class PairedConnection : IDisposable {
    public sealed class Pairing {
        public IPAddress Address; public int Port; public byte[] Pin, Token;
    }
    public sealed class Display {
        public string Id; public int X,Y,Width,Height; public bool Primary;
    }
    static byte[] ReadExact(Stream stream,int count){
        var result=new byte[count];int offset=0;
        while(offset<count){int n=stream.Read(result,offset,count-offset);if(n==0)throw new EndOfStreamException("Ekran listesi eksik geldi.");offset+=n;}
        return result;
    }
    static int Number(Dictionary<string,object> row,string key){
        object value;if(!row.TryGetValue(key,out value) || !(value is int))throw new InvalidDataException("Ekran koordinatı geçersiz.");
        int number=(int)value;if(number < -100000 || number > 100000)throw new InvalidDataException("Ekran koordinatı sınır dışında.");return number;
    }
    public static List<Display> ReadDisplays(Stream stream){
        if(stream.ReadByte()!=3)throw new InvalidDataException("Linux sunucusu ekran listesini desteklemiyor.");
        var length=ReadExact(stream,4);
        int size=IPAddress.NetworkToHostOrder(BitConverter.ToInt32(length,0));
        if(size<=0 || size>65536)throw new InvalidDataException("Ekran listesi boyutu geçersiz.");
        string text=new System.Text.UTF8Encoding(false,true).GetString(ReadExact(stream,size));
        var array=new System.Web.Script.Serialization.JavaScriptSerializer().DeserializeObject(text) as object[];
        if(array==null || array.Length>64)throw new InvalidDataException("Ekran listesi geçersiz.");
        var result=new List<Display>();var ids=new HashSet<string>(StringComparer.Ordinal);
        foreach(var value in array){
            var row=value as Dictionary<string,object>;object id,primary;
            if(row==null || !row.TryGetValue("id",out id) || !(id is string) || ((string)id).Length==0 || ((string)id).Length>128 ||
               !ids.Add((string)id) || !row.TryGetValue("primary",out primary) || !(primary is bool))
                throw new InvalidDataException("Ekran kimliği geçersiz.");
            var display=new Display {Id=(string)id,X=Number(row,"x"),Y=Number(row,"y"),Width=Number(row,"width"),Height=Number(row,"height"),Primary=(bool)primary};
            if(display.Width<=0 || display.Height<=0)throw new InvalidDataException("Ekran boyutu geçersiz.");
            result.Add(display);
        }
        return result;
    }
    public static Pairing Parse(string value) {
        var lines=value.Replace("\r\n","\n").TrimEnd('\n').Split('\n');
        IPAddress address;int port;
        if(lines.Length!=4 || !IPAddress.TryParse(lines[0],out address) || address.AddressFamily!=AddressFamily.InterNetwork ||
           address.Equals(IPAddress.Any) || !int.TryParse(lines[1],out port) || port<1 || port>65535)
            throw new ArgumentException("Eşleştirme adresi veya portu geçersiz.");
        var pin=Convert.FromBase64String(lines[2]);var token=Convert.FromBase64String(lines[3]);
        if(pin.Length!=32 || token.Length!=32)throw new ArgumentException("Eşleştirme bilgisi geçersiz.");
        return new Pairing { Address=address,Port=port,Pin=pin,Token=token };
    }
    public static bool MatchesPin(byte[] actual,byte[] expected) {
        if(actual==null || expected==null || actual.Length!=32 || expected.Length!=32)return false;
        int different=0;for(int i=0;i<32;i++)different|=actual[i]^expected[i];return different==0;
    }
    readonly TcpClient client;
    public readonly SslStream Stream;
    PairedConnection(TcpClient client,SslStream stream){this.client=client;Stream=stream;}
    public static PairedConnection Connect(Pairing pairing,byte[] request) {
        if(pairing==null || request==null || request.Length!=32)throw new ArgumentException("Geçersiz bağlantı isteği.");
        var client=new TcpClient();
        try {
            var pending=client.BeginConnect(pairing.Address,pairing.Port,null,null);
            try { if(!pending.AsyncWaitHandle.WaitOne(6000))throw new TimeoutException("Sunucu bağlantısı zaman aşımına uğradı.");client.EndConnect(pending); }
            finally { pending.AsyncWaitHandle.Close(); }
            client.ReceiveTimeout=6000;client.SendTimeout=6000;
            var stream=new SslStream(client.GetStream(),false,delegate(object sender,X509Certificate certificate,X509Chain chain,SslPolicyErrors errors){
                if(certificate==null)return false;
                using(var hash=SHA256.Create())return MatchesPin(hash.ComputeHash(certificate.GetRawCertData()),pairing.Pin);
            });
            try {
                stream.AuthenticateAsClient(pairing.Address.ToString(),null,SslProtocols.Tls12,false);
                stream.Write(pairing.Token,0,pairing.Token.Length);stream.Write(request,0,request.Length);stream.Flush();
                return new PairedConnection(client,stream);
            } catch { stream.Dispose();throw; }
        } catch { client.Close();throw; }
    }
    public void Dispose(){Stream.Dispose();client.Close();}
}
