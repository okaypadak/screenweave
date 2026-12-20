class Tests {
    static void Check(double value, double expected) {
        if (System.Math.Abs(value-expected)>0.00001) throw new System.Exception("Unexpected opacity");
    }
    static void Main(string[] args) {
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
