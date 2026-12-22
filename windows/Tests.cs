class Tests {
    sealed class DuplexStream : System.IO.Stream {
        readonly System.IO.MemoryStream input;
        public readonly System.IO.MemoryStream Output = new System.IO.MemoryStream();
        public DuplexStream(byte[] data) { input=new System.IO.MemoryStream(data); }
        public override bool CanRead { get { return true; } }
        public override bool CanSeek { get { return false; } }
        public override bool CanWrite { get { return true; } }
        public override long Length { get { throw new System.NotSupportedException(); } }
        public override long Position { get { throw new System.NotSupportedException(); } set { throw new System.NotSupportedException(); } }
        public override void Flush() {}
        public override int Read(byte[] b,int o,int c) { return input.Read(b,o,c); }
        public override void Write(byte[] b,int o,int c) { Output.Write(b,o,c); }
        public override long Seek(long o,System.IO.SeekOrigin s) { throw new System.NotSupportedException(); }
        public override void SetLength(long v) { throw new System.NotSupportedException(); }
    }
    sealed class TestSink : System.IDisposable {
        public bool Closed;
        public void Dispose() { Closed = true; }
    }
    static void Check(double value, double expected) {
        if (System.Math.Abs(value-expected)>0.00001) throw new System.Exception("Unexpected opacity");
    }
    static void Main(string[] args) {
        var layout=new System.Collections.Generic.List<DisplayLayout.Display>{
            new DisplayLayout.Display{device="windows",id="win",x=0,y=0,width=100,height=100,native_x=-100,native_y=0},
            new DisplayLayout.Display{device="linux",id="linux",x=100,y=25,width=80,height=50,native_x=0,native_y=0}
        };
        var serialized=DisplayLayout.Serialize(layout);
        if(args.Length==1 && args[0]=="--layout-json"){
            System.Console.WriteLine(System.Convert.ToBase64String(System.Text.Encoding.UTF8.GetBytes(serialized)));return;
        }
        var restored=DisplayLayout.Deserialize(serialized);
        var transitions=DisplayLayout.Transitions(restored);
        if(transitions.Count!=1 || transitions[0].edge!="right" || transitions[0].start!=25 || transitions[0].end!=75)
            throw new System.Exception("Display layout transition failed");
        var vptr=new SharedVirtualPointer(restored,new System.Drawing.Point(5,10));
        System.Drawing.Point winReturn;
        if(vptr.Move(-10,0,false,out winReturn) || vptr.LinuxPoint.X!=0 || vptr.LinuxPoint.Y!=10)
            throw new System.Exception("Virtual pointer returned while button held or did not clamp");
        if(!vptr.Move(-1,0,true,out winReturn) || winReturn.X!=-2 || winReturn.Y!=35)
            throw new System.Exception("Virtual pointer return coordinate mismatch");
        var multiLinux=new System.Collections.Generic.List<DisplayLayout.Display>{
            new DisplayLayout.Display{device="windows",id="win",x=0,y=0,width=100,height=100,native_x=0,native_y=0},
            new DisplayLayout.Display{device="linux",id="l1",x=100,y=0,width=100,height=100,native_x=0,native_y=0},
            new DisplayLayout.Display{device="linux",id="l2",x=200,y=0,width=100,height=100,native_x=100,native_y=0}
        };
        var multiPtr=new SharedVirtualPointer(multiLinux,new System.Drawing.Point(95,40));
        if(multiPtr.Move(15,0,true,out winReturn) || multiPtr.LinuxPoint.X!=110 || multiPtr.LinuxPoint.Y!=40)
            throw new System.Exception("Virtual pointer failed to cross between Linux monitors");
        if(!multiPtr.Move(-120,0,true,out winReturn) || winReturn.X!=98 || winReturn.Y!=40)
            throw new System.Exception("Virtual pointer failed to return across Linux monitors");
        restored[1].x=99;
        try { DisplayLayout.Validate(restored);throw new System.Exception("Overlapping screens accepted"); }
        catch(System.ArgumentException){}
        if(args.Length==1 && args[0]=="--linux-displays-stdin") {
            byte[] data=System.Convert.FromBase64String(System.Console.In.ReadToEnd().Trim());
            using(var input=new System.IO.MemoryStream(data)) {
                var screens=PairedConnection.ReadDisplays(input);
                if(screens.Count!=1 || screens[0].Id!="Ekran" || screens[0].X!=-20 || screens[0].Width!=1920)
                    throw new System.Exception("Linux display packet mismatch");
            }
            return;
        }
        var mouseEvent = new MouseProtocol.Event(MouseProtocol.Relative,-32767,1234,0);
        var mouseBytes = MouseProtocol.Encode(mouseEvent);
        var decodedMouse = MouseProtocol.Decode(mouseBytes);
        if (decodedMouse.Kind != mouseEvent.Kind || decodedMouse.X != mouseEvent.X || decodedMouse.Y != mouseEvent.Y)
            throw new System.Exception("Mouse protocol round trip failed");
        if (args.Length == 1 && args[0] == "--mouse-protocol") {
            System.Console.WriteLine(System.Convert.ToBase64String(mouseBytes));
            return;
        }
        try { MouseProtocol.Decode(new byte[13]); throw new System.Exception("Invalid mouse event accepted"); }
        catch (System.ArgumentException) { }
        var keyEvent = new MouseProtocol.Event(MouseProtocol.Key, 30, 1, 0);
        var keyBytes = MouseProtocol.Encode(keyEvent);
        var decodedKey = MouseProtocol.Decode(keyBytes);
        if (decodedKey.Kind != MouseProtocol.Key || decodedKey.X != 30 || decodedKey.Y != 1 || decodedKey.Value != 0)
            throw new System.Exception("Key protocol round trip failed");
        try { MouseProtocol.Encode(new MouseProtocol.Event(MouseProtocol.Key, 0, 1, 0)); throw new System.Exception("Invalid keycode accepted"); }
        catch (System.ArgumentException) { }
        try { MouseProtocol.Encode(new MouseProtocol.Event(MouseProtocol.Key, 30, 2, 0)); throw new System.Exception("Invalid key state accepted"); }
        catch (System.ArgumentException) { }
        int evdevOut;
        KeyMap.ScanCode scanOut;
        if (!KeyMap.TryToEvdev(0x1E, false, out evdevOut) || evdevOut != 30 ||
            !KeyMap.TryToScanCode(30, out scanOut) || scanOut.Code != 0x1E || scanOut.Extended)
            throw new System.Exception("KeyMap regular key round trip failed");
        if (!KeyMap.TryToEvdev(0x4B, true, out evdevOut) || evdevOut != 105 ||
            !KeyMap.TryToScanCode(105, out scanOut) || scanOut.Code != 0x4B || !scanOut.Extended)
            throw new System.Exception("KeyMap extended key round trip failed");
        if (!KeyMap.TryToEvdev(0x38, true, out evdevOut) || evdevOut != 100 ||
            KeyMap.TryToEvdev(0x21D, false, out evdevOut))
            throw new System.Exception("KeyMap AltGr handling failed");
        System.Drawing.Point crossing;
        var bounds=new System.Drawing.Rectangle(-100,10,100,50);
        if(!MouseInput.Crosses(bounds,new System.Drawing.Point(-98,35),-5,2,1,-100,10,59,out crossing) || crossing.X!=-100 || crossing.Y!=37)
            throw new System.Exception("Mouse return transition failed");
        if(MouseInput.Crosses(bounds,new System.Drawing.Point(-98,35),5,0,1,-100,10,59,out crossing) ||
           MouseInput.Crosses(bounds,new System.Drawing.Point(-98,35),-5,0,1,-100,40,59,out crossing))
            throw new System.Exception("Invalid mouse return transition");
        var captured=WindowsMouseCapture.Translate(0,0x0401,unchecked((ushort)(short)-120),40000,-2);
        if(captured.Count!=4 || captured[0].X!=32767 || captured[1].X!=7233 || captured[2].Kind!=MouseProtocol.Button ||
           captured[2].X!=1 || captured[2].Y!=1 || captured[3].Kind!=MouseProtocol.Wheel || captured[3].Y!=-120)
            throw new System.Exception("Raw mouse conversion failed");
        try { WindowsMouseCapture.Translate(1,0,0,0,0); throw new System.Exception("Absolute raw input accepted"); }
        catch(System.NotSupportedException) { }
        var secretMouse = new byte[32]; secretMouse[0]=99;
        var invalidLayoutRequest=System.Text.Encoding.ASCII.GetBytes("ScreenWeave.LayoutPut.v1........");
        var invalidLayoutPacket=new byte[68];System.Buffer.BlockCopy(secretMouse,0,invalidLayoutPacket,0,32);System.Buffer.BlockCopy(invalidLayoutRequest,0,invalidLayoutPacket,32,32);
        using(var duplex=new DuplexStream(invalidLayoutPacket)){
            if(WallpaperServer.Reply(duplex,secretMouse,"unused")!="layout-rejected" || duplex.Output.ToArray()[0]!=0)
                throw new System.Exception("Invalid layout was not rejected");
        }
        var logPushRequest=System.Text.Encoding.ASCII.GetBytes("ScreenWeave.LogPush.v1..........");
        var logText=System.Text.Encoding.UTF8.GetBytes("test-linux-log");
        var logPacket=new byte[68+logText.Length];
        System.Buffer.BlockCopy(secretMouse,0,logPacket,0,32);
        System.Buffer.BlockCopy(logPushRequest,0,logPacket,32,32);
        System.Buffer.BlockCopy(System.BitConverter.GetBytes(System.Net.IPAddress.HostToNetworkOrder(logText.Length)),0,logPacket,64,4);
        System.Buffer.BlockCopy(logText,0,logPacket,68,logText.Length);
        using(var duplex=new DuplexStream(logPacket)){
            if(WallpaperServer.Reply(duplex,secretMouse,"unused")!="log-received" || duplex.Output.ToArray()[0]!=7)
                throw new System.Exception("Log push request failed");
        }
        var clipSample="Merhaba dünya çğıöşü";
        var clipBytes=ClipboardSync.EncodePayload(clipSample);
        if(ClipboardSync.DecodePayload(clipBytes)!=clipSample)
            throw new System.Exception("Clipboard payload round trip failed");
        ClipboardSync.RememberHash(clipSample);
        if(ClipboardSync.RememberHashIfNew(clipSample))
            throw new System.Exception("Clipboard echo suppression failed");
        if(!ClipboardSync.RememberHashIfNew("Yeni metin"))
            throw new System.Exception("Clipboard change detection failed");
        var clipPacket=new byte[68+clipBytes.Length];
        System.Buffer.BlockCopy(secretMouse,0,clipPacket,0,32);
        System.Buffer.BlockCopy(ClipboardSync.PutRequest,0,clipPacket,32,32);
        System.Buffer.BlockCopy(System.BitConverter.GetBytes(System.Net.IPAddress.HostToNetworkOrder(clipBytes.Length)),0,clipPacket,64,4);
        System.Buffer.BlockCopy(clipBytes,0,clipPacket,68,clipBytes.Length);
        using(var duplex=new DuplexStream(clipPacket)){
            string gotClip=null;
            var status=WallpaperServer.Reply(duplex,secretMouse,"unused",null,null,null,delegate(string t){gotClip=t;});
            if(status!="clipboard-received" || gotClip!=clipSample || duplex.Output.ToArray()[0]!=ClipboardSync.AckByte)
                throw new System.Exception("Clipboard push request failed");
        }
        var badClipPacket=new byte[68];
        System.Buffer.BlockCopy(secretMouse,0,badClipPacket,0,32);
        System.Buffer.BlockCopy(ClipboardSync.PutRequest,0,badClipPacket,32,32);
        using(var duplex=new DuplexStream(badClipPacket)){
            if(WallpaperServer.Reply(duplex,secretMouse,"unused")!="clipboard-rejected" || duplex.Output.ToArray()[0]!=0)
                throw new System.Exception("Invalid clipboard push was not rejected");
        }
        var captureRequest=System.Text.Encoding.ASCII.GetBytes("ScreenWeave.Capture.v1..........");
        var capturePacket=new byte[64];System.Buffer.BlockCopy(secretMouse,0,capturePacket,0,32);System.Buffer.BlockCopy(captureRequest,0,capturePacket,32,32);
        using(var duplex=new DuplexStream(capturePacket)){
            if(WallpaperServer.Reply(duplex,secretMouse,"unused")!="capture-disabled" || duplex.Output.ToArray()[0]!=0)
                throw new System.Exception("Capture opt-in failed");
        }
        var captureV2Request=System.Text.Encoding.ASCII.GetBytes("ScreenWeave.Capture.v2..........");
        var badJson=System.Text.Encoding.UTF8.GetBytes("{invalid");
        var badV2Packet=new byte[68+badJson.Length];
        System.Buffer.BlockCopy(secretMouse,0,badV2Packet,0,32);
        System.Buffer.BlockCopy(captureV2Request,0,badV2Packet,32,32);
        System.Buffer.BlockCopy(System.BitConverter.GetBytes(System.Net.IPAddress.HostToNetworkOrder(badJson.Length)),0,badV2Packet,64,4);
        System.Buffer.BlockCopy(badJson,0,badV2Packet,68,badJson.Length);
        using(var duplex=new DuplexStream(badV2Packet)){
            bool invoked=false;
            var status=WallpaperServer.Reply(duplex,secretMouse,"unused",null,null,delegate(System.IO.Stream s,System.Collections.Generic.List<DisplayLayout.Display> l){invoked=true;});
            if(invoked || status!="capture-invalid-layout" || duplex.Output.ToArray()[0]!=0)
                throw new System.Exception("Malformed Capture.v2 layout was not rejected");
        }
        using(var duplex=new DuplexStream(capturePacket)){
            bool invoked=false;
            if(WallpaperServer.Reply(duplex,secretMouse,"unused",null,delegate(System.IO.Stream s){invoked=true;s.WriteByte(4);})!="capture-ended" || !invoked)
                throw new System.Exception("Capture request failed");
        }
        var displayRequest = System.Text.Encoding.ASCII.GetBytes("ScreenWeave.Displays.v1.........");
        var displayPacket = new byte[64]; System.Buffer.BlockCopy(secretMouse,0,displayPacket,0,32); System.Buffer.BlockCopy(displayRequest,0,displayPacket,32,32);
        using(var duplex = new DuplexStream(displayPacket)) {
            if(WallpaperServer.Reply(duplex,secretMouse,"unused")!="displays-sent")throw new System.Exception("Display request failed");
            var response=duplex.Output.ToArray();
            if(response.Length<7 || response[0]!=3)throw new System.Exception("Display packet malformed");
            if(args.Length==1 && args[0]=="--display-packet") { System.Console.WriteLine(System.Convert.ToBase64String(response));return; }
        }
        var requestMouse = System.Text.Encoding.ASCII.GetBytes("ScreenWeave.Mouse.v1............");
        var request = new byte[64]; System.Buffer.BlockCopy(secretMouse,0,request,0,32); System.Buffer.BlockCopy(requestMouse,0,request,32,32);
        using(var duplex = new DuplexStream(request)) {
            bool invoked=false;
            var status=WallpaperServer.Reply(duplex,secretMouse,"unused",delegate(System.IO.Stream s) { invoked=true;s.WriteByte(2); });
            if(!invoked || status!="mouse-ended" || duplex.Output.ToArray()[0]!=2)throw new System.Exception("Mouse request rejected");
        }
        using(var duplex = new DuplexStream(request)) {
            var status=WallpaperServer.Reply(duplex,secretMouse,"unused");
            if(status!="mouse-disabled" || duplex.Output.ToArray()[0]!=0)throw new System.Exception("Mouse opt-in failed");
        }
        request[0]=0;
        using(var duplex = new DuplexStream(request)) {
            bool invoked=false;
            var status=WallpaperServer.Reply(duplex,secretMouse,"unused",delegate(System.IO.Stream s){invoked=true;});
            if(invoked || status!="invalid-token")throw new System.Exception("Unauthenticated mouse request accepted");
        }
        var sink = new TestSink(); int received = 0;
        using (var stream = new System.IO.MemoryStream(mouseBytes))
            MouseSession.Receive(stream, delegate(MouseProtocol.Event e) { received++; Check(e.X,-32767); }, sink);
        if (!sink.Closed || received != 1) throw new System.Exception("Mouse session cleanup failed");
        sink = new TestSink();
        try {
            using (var stream = new System.IO.MemoryStream(new byte[3]))
                MouseSession.Receive(stream, delegate(MouseProtocol.Event e) {}, sink);
            throw new System.Exception("Truncated mouse packet accepted");
        } catch (System.IO.EndOfStreamException) {
            if (!sink.Closed) throw new System.Exception("Mouse sink not closed");
        }
        Check(System.Runtime.InteropServices.Marshal.SizeOf(typeof(DisplayModes.Mode)),220);
        foreach (var screen in System.Windows.Forms.Screen.AllScreens) {
            var current = DisplayModes.Current(screen.DeviceName);
            if (current.width <= 0 || current.height <= 0 || DisplayModes.Available(screen.DeviceName).Count == 0)
                throw new System.Exception("Unable to enumerate display modes");
        }
        var pin=new byte[32];pin[0]=1;
        var token=new byte[32];token[31]=255;
        var pairing=WallpaperServer.FormatPairing(System.Net.IPAddress.Loopback,pin,token);
        if(pairing!="127.0.0.1\r\n47831\r\n"+System.Convert.ToBase64String(pin)+"\r\n"+
            System.Convert.ToBase64String(token)+"\r\n")throw new System.Exception("Invalid pair.txt format");
        var parsed=PairedConnection.Parse(pairing);
        if(!parsed.Address.Equals(System.Net.IPAddress.Loopback) || parsed.Port!=47831 ||
           !PairedConnection.MatchesPin(parsed.Pin,pin) || parsed.Token[31]!=255)
            throw new System.Exception("Paired connection parsing failed");
        pin[0]=2;
        if(PairedConnection.MatchesPin(parsed.Pin,pin))throw new System.Exception("Mismatched certificate pin accepted");
        try {PairedConnection.Parse("0.0.0.0\n47831\nx\ny\n");throw new System.Exception("Invalid pairing accepted");}
        catch(System.ArgumentException){}
        string roleDir = System.IO.Path.Combine(System.IO.Path.GetTempPath(), "sw-role-" + System.Guid.NewGuid().ToString("N"));
        try {
            if (SetupConfig.LoadRole(roleDir) != "") throw new System.Exception("Expected empty role");
            SetupConfig.SaveRole("SERVER", roleDir);
            if (SetupConfig.LoadRole(roleDir) != "server") throw new System.Exception("Server role round trip failed");
            SetupConfig.SaveRole("client", roleDir);
            if (SetupConfig.LoadRole(roleDir) != "client") throw new System.Exception("Client role round trip failed");
            SetupConfig.SaveRole("", roleDir);
            if (SetupConfig.LoadRole(roleDir) != "") throw new System.Exception("Clearing role failed");
            try { SetupConfig.SaveRole("invalid", roleDir); throw new System.Exception("Invalid role accepted"); }
            catch (System.ArgumentException) { }
            string messy = "\r\n  127.0.0.1 \n 47831 \r\n " + System.Convert.ToBase64String(pin) + " \n" + System.Convert.ToBase64String(token) + "\n\n";
            var cleanedParsed = PairedConnection.Parse(SetupConfig.CleanPairingInput(messy));
            if (!cleanedParsed.Address.Equals(System.Net.IPAddress.Loopback) || cleanedParsed.Port != 47831)
                throw new System.Exception("Pairing input cleanup failed");
            foreach (var detectedIp in SetupConfig.DetectLocalIPv4s()) {
                var parsedIp = System.Net.IPAddress.Parse(detectedIp);
                if (parsedIp.AddressFamily != System.Net.Sockets.AddressFamily.InterNetwork || System.Net.IPAddress.IsLoopback(parsedIp))
                    throw new System.Exception("Invalid detected local IPv4: " + detectedIp);
            }
        } finally {
            if (System.IO.Directory.Exists(roleDir)) System.IO.Directory.Delete(roleDir, true);
        }
        Check(DimPolicy.Opacity(59999,0,true,false),0);
        Check(DimPolicy.Opacity(60000,0,true,false),0);
        Check(DimPolicy.Opacity(60500,0,true,false),0.40);
        Check(DimPolicy.Opacity(61000,0,true,false),0.80);
        Check(DimPolicy.Opacity(90000,0,true,false),0.80);
        Check(DimPolicy.Opacity(90000,89999,true,false),0);
        Check(DimPolicy.Opacity(90000,0,false,false),0);
        Check(DimPolicy.Opacity(90000,0,true,true),0);
        Check(DimPolicy.Opacity(60000,uint.MaxValue-999,true,false),0.80);
        Check(DimPolicy.PreviewSeconds(new string[0]),0);
        Check(DimPolicy.PreviewSeconds(new[]{"--test"}),5);
        Check(DimPolicy.PreviewSeconds(new[]{"--test","2"}),2);
        Check(DimPolicy.PreviewSeconds(new[]{"--test","30"}),30);
        Check(DimPolicy.PreviewSeconds(new[]{"--test","31"}),-1);
        Check(DimPolicy.PreviewSeconds(new[]{"--test","1"}),-1);
        Check(DimPolicy.PreviewSeconds(new[]{"--test","abc"}),-1);
        Check(DimPolicy.PreviewSeconds(new[]{"--other"}),-1);
        Check(DimPolicy.Preview(100,5,true),0.08);
        Check(DimPolicy.Preview(500,5,true),-1);
        Check(DimPolicy.Preview(1000,5,false),0.80);
        Check(DimPolicy.Preview(5000,5,false),-1);
        using(var sample=new System.Drawing.Bitmap(448,216)){
            using(var g=System.Drawing.Graphics.FromImage(sample)){
                g.Clear(System.Drawing.Color.Red);
                g.FillRectangle(System.Drawing.Brushes.Blue,256,0,192,216);
                g.FillRectangle(System.Drawing.Brushes.Lime,0,108,256,108);
            }
            using(var map=Panorama.Render(sample,50,50))
            using(var top=map.Clone(Panorama.Top,map.PixelFormat))
            using(var laptop=map.Clone(Panorama.Bottom,map.PixelFormat)){
                Check(top.Width,4480);Check(laptop.Width,1920);Check(laptop.Height,1080);
                Check(top.GetPixel(3000,1079).B,255);
                Check(laptop.GetPixel(440,0).B,255);
                Check(top.GetPixel(1200,900).R,255);
                Check(laptop.GetPixel(10,100).G,0);
                string tmp=System.IO.Path.GetTempFileName();
                try{
                    laptop.Save(tmp,System.Drawing.Imaging.ImageFormat.Png);
                    byte[] data=System.IO.File.ReadAllBytes(tmp);
                    var key=new byte[32];key[0]=99;
                    using(var stream=new System.IO.MemoryStream()){
                        stream.Write(new byte[64],0,64);stream.Position=0;
                        WallpaperServer.Reply(stream,key,tmp);Check(stream.Length,64);
                        stream.Position=0;stream.Write(key,0,32);stream.Position=0;
                        WallpaperServer.Reply(stream,key,tmp);Check(stream.Length,data.Length+69);
                        Check(stream.ToArray()[64],1);
                        stream.Position=32;
                        using(var hash=System.Security.Cryptography.SHA256.Create())stream.Write(hash.ComputeHash(data),0,32);
                        stream.Position=0;WallpaperServer.Reply(stream,key,tmp);Check(stream.ToArray()[64],0);
                    }
                }finally{System.IO.File.Delete(tmp);}
            }
        }
        if(WallpaperMenu.External(System.IO.Path.Combine(Panorama.Root,"A.bmp")) ||
           WallpaperMenu.External(System.IO.Path.Combine(Panorama.Root,"B.bmp")) ||
           !WallpaperMenu.External(WallpaperMenu.Asset("japan")))throw new System.Exception("Wallpaper feedback loop");
        Check(WallpaperMenu.Gallery.Count,10);
        foreach(var name in WallpaperMenu.Gallery.Keys){
            using(var img=System.Drawing.Image.FromFile(WallpaperMenu.Asset(name)))
            using(var map=Panorama.Render(img,50,50))
            using(var laptop=map.Clone(Panorama.Bottom,map.PixelFormat)){
                Check(img.Width,4480);Check(img.Height,2160);
                Check(laptop.GetPixel(30,0).ToArgb(),map.GetPixel(2590,1080).ToArgb());
                Check(laptop.GetPixel(1919,1079).ToArgb(),map.GetPixel(4479,2159).ToArgb());
                if(args.Length==1){
                    string file=System.IO.Path.Combine(args[0],name+".png");
                    laptop.Save(file,System.Drawing.Imaging.ImageFormat.Png);
                    using(var packet=new System.IO.MemoryStream()){
                        packet.Write(new byte[64],0,64);packet.Position=0;
                        WallpaperServer.Reply(packet,new byte[32],file);
                        packet.Position=64;
                        using(var output=System.IO.File.Create(file+".packet"))packet.CopyTo(output);
                    }
                }
            }
        }
        System.Console.WriteLine("Dimmer, panorama, gallery and protocol checks passed");
    }
}
