using System;
using System.IO;
using System.Drawing;
using System.Windows.Forms;
using Microsoft.Win32;

sealed class WallpaperMenu : IDisposable {
    readonly Timer poll=new Timer { Interval=2500 };
    readonly string flag=Path.Combine(Panorama.Root,"watch.enabled");
    readonly NotifyIcon tray;
    string previous;
    bool busy;

    public static readonly System.Collections.Generic.Dictionary<string,string> Gallery =
        new System.Collections.Generic.Dictionary<string,string> {
            {"aurora","Kuzey Işıkları"}, {"japan","Japon Vadisi"}, {"mars","Kızıl Gezegen"},
            {"forest","Sisli Şelale"}, {"coast","Akdeniz Kıyısı"}, {"city","Neon Yağmuru"},
            {"terminal","Boğaz’da Gece Mesaisi"}, {"silicon","Silikon Çekirdek"}, {"fiber","Fiber Akışı"},
            {"hearth","Şömine Başında"}
        };

    public static string Asset(string name){
        return Path.Combine(Application.StartupPath,"wallpapers",name+".png");
    }
    public readonly ToolStripMenuItem GalleryItem;
    public readonly ToolStripMenuItem WatchItem;
    public readonly ToolStripMenuItem PairItem;
    public readonly ToolStripMenuItem NetworkItem;

    public WallpaperMenu(NotifyIcon icon,Func<bool> sharing){
        tray=icon;
        GalleryItem=new ToolStripMenuItem("Panorama galerisi");
        GalleryItem.DropDown.ImageScalingSize=new Size(120,58);
        foreach(string name in Gallery.Keys){
            string file=Asset(name);
            if(!File.Exists(file))continue;
            string label=Gallery[name];
            using(var img=Image.FromFile(file)){
                GalleryItem.DropDownItems.Add(label,new Bitmap(img,120,58),delegate{Choose(file);});
            }
        }
        GalleryItem.DropDownItems.Add(new ToolStripSeparator());
        GalleryItem.DropDownItems.Add("Bilgisayardan seç…",null,delegate{Choose(null);});
        WatchItem=new ToolStripMenuItem("Windows arka planını izle"){Checked=File.Exists(flag)};
        WatchItem.Click+=delegate{
            if(WatchItem.Checked){
                File.Delete(flag);poll.Stop();WatchItem.Checked=false;return;
            }
            if(MessageBox.Show("Windows'ta seçeceğin yeni sabit resimler panoramaya dönüştürülecek. Paylaşım açıkken sağ alt bölüm KDE cihazına gönderilecek. Devam edilsin mi?",
                "ScreenWeave",MessageBoxButtons.YesNo)!=DialogResult.Yes)return;
            File.WriteAllText(flag,"1");previous=Current();WatchItem.Checked=true;poll.Start();
        };
        previous=Current();
        poll.Tick+=Check;
        if(WatchItem.Checked)poll.Start();
        PairItem=new ToolStripMenuItem("Eşleştirme bilgilerini kopyala",null,delegate{
            try{
                if(!WallpaperServer.Configured && !Configure())return;
                Clipboard.SetText(WallpaperServer.PairingText(),TextDataFormat.UnicodeText);
                tray.ShowBalloonTip(3000,"ScreenWeave","Eşleştirme bilgileri kopyalandı. Yalnızca kendi KDE cihazına yapıştır.",ToolTipIcon.Info);
            }catch(Exception e){MessageBox.Show("Kopyalanamadı. "+e.Message,"ScreenWeave");}
        });
        NetworkItem=new ToolStripMenuItem("Ağ ayarları…",null,delegate{
            if(sharing()){MessageBox.Show("Adresleri değiştirmek için önce KDE paylaşımını kapat.","ScreenWeave");return;}
            try{Configure();}catch(Exception e){MessageBox.Show(e.Message,"ScreenWeave");}
        });
    }
    void Choose(string file){
        busy=true;
        try{Panorama.Choose(file);}finally{busy=false;}
    }
    static string Current(){
        return Registry.GetValue(@"HKEY_CURRENT_USER\Control Panel\Desktop","WallPaper","") as string;
    }
    public static bool External(string path){
        if(String.IsNullOrEmpty(path)||!Path.IsPathRooted(path)||path.StartsWith(@"\\")||
           path.StartsWith(Panorama.Root+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))return false;
        string ext=Path.GetExtension(path).ToLowerInvariant();
        return ext==".jpg"||ext==".jpeg"||ext==".png"||ext==".bmp"||
            Path.GetFileName(path).Equals("TranscodedWallpaper",StringComparison.OrdinalIgnoreCase);
    }
    void Check(object sender,EventArgs args){
        if(busy)return;
        try{
            string path=Current();
            if(path==previous)return;
            previous=path;
            if(!External(path)||!File.Exists(path))return;
            using(var img=Image.FromFile(path))
            using(var map=Panorama.Render(img,50,50))Panorama.Apply(map);
            previous=Current();
        }catch(Exception e){tray.ShowBalloonTip(5000,"Panorama uygulanamadı",e.Message,ToolTipIcon.Warning);}
    }
    static TextBox Address(Form f,string title,string filename,string fallback,int y){
        string path=Path.Combine(Panorama.Root,filename);
        var box=new TextBox{Left=130,Top=y,Width=180,Text=File.Exists(path)?File.ReadAllText(path).Trim():fallback};
        f.Controls.Add(new Label{Text=title,Left=16,Top=y+3,Width=110});
        f.Controls.Add(box);return box;
    }
    static bool Configure(){
        using(var form=new Form{Text="Ağ ayarları",ClientSize=new Size(330,146),StartPosition=FormStartPosition.CenterScreen,FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false}){
            var detected=SetupConfig.DefaultLocalIPv4();
            var local=Address(form,"Windows IPv4","bind.txt",string.IsNullOrEmpty(detected)?"192.168.1.2":detected,18);
            var peer=Address(form,"Linux IPv4","peer.txt","192.168.1.5",55);
            var ok=new Button{Text="Kaydet",Bounds=new Rectangle(130,94,180,32),DialogResult=DialogResult.OK};
            form.Controls.Add(ok);form.AcceptButton=ok;
            if(form.ShowDialog()!=DialogResult.OK)return false;
            WallpaperServer.Configure(local.Text.Trim(),peer.Text.Trim());
            return true;
        }
    }
    public void Dispose(){poll.Dispose();}
}
