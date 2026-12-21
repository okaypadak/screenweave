using System;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Security.Cryptography;
using System.Text;

static class LayoutSync {
    static readonly byte[] PutRequest=Encoding.ASCII.GetBytes("ScreenWeave.LayoutPut.v1........");
    public static void SendToLinux(List<DisplayLayout.Display> layout) {
        byte[] protectedData=File.ReadAllBytes(Path.Combine(Panorama.Root,"linux-server.dpapi"));
        byte[] raw=ProtectedData.Unprotect(protectedData,null,DataProtectionScope.CurrentUser);
        var pairing=PairedConnection.Parse(Encoding.UTF8.GetString(raw));
        byte[] payload=Encoding.UTF8.GetBytes(DisplayLayout.Serialize(layout));
        if(payload.Length>65536)throw new InvalidDataException("Ekran düzeni çok büyük.");
        using(var connection=PairedConnection.Connect(pairing,PutRequest)) {
            byte[] length=BitConverter.GetBytes(IPAddress.HostToNetworkOrder(payload.Length));
            connection.Stream.Write(length,0,length.Length);
            connection.Stream.Write(payload,0,payload.Length);
            connection.Stream.Flush();
            if(connection.Stream.ReadByte()!=5)throw new InvalidDataException("Linux düzeni reddetti; ekran listesini yenileyin.");
        }
    }
}
