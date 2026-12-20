using System;
using System.IO;
using System.IO.Compression;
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
    public WallpaperMenu(ContextMenuStrip menu, NotifyIcon icon,Func<bool> sharing){
        tray=icon;
        var gallery=new ToolStripMenuItem("Panorama galerisi");
        gallery.DropDown.ImageScalingSize=new Size(120,58);
        foreach(string name in Gallery.Keys){
            string file=Asset(name);
            if(!File.Exists(file))continue;
            string label=Gallery[name];
            using(var img=Image.FromFile(file)){
                gallery.DropDownItems.Add(label,new Bitmap(img,120,58),delegate{Choose(file);});
            }
        }
        gallery.DropDownItems.Add(new ToolStripSeparator());
        gallery.DropDownItems.Add("Bilgisayardan seç…",null,delegate{Choose(null);});
        menu.Items.Add(gallery);
        var watch=new ToolStripMenuItem("Windows arka planını izle"){Checked=File.Exists(flag)};
        watch.Click+=delegate{
            if(watch.Checked){
                File.Delete(flag);poll.Stop();watch.Checked=false;return;
            }
            if(MessageBox.Show("Windows'ta seçeceğin yeni sabit resimler panoramaya dönüştürülecek. Paylaşım açıkken sağ alt bölüm KDE cihazına gönderilecek. Devam edilsin mi?",
                "ScreenWeave",MessageBoxButtons.YesNo)!=DialogResult.Yes)return;
            File.WriteAllText(flag,"1");previous=Current();watch.Checked=true;poll.Start();
        };
        menu.Items.Add(watch);
        previous=Current();
        poll.Tick+=Check;
        if(watch.Checked)poll.Start();
        menu.Items.Add("KDE eşleştirme paketi oluştur…",null,delegate{
            if(sharing()){MessageBox.Show("Önce KDE paylaşımını kapat.");return;}
            try{Pair();}catch(Exception e){MessageBox.Show(e.Message,"ScreenWeave");}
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
    static void Pair(){
        using(var form=new Form{Text="KDE eşleştirme",ClientSize=new Size(330,146),StartPosition=FormStartPosition.CenterScreen,FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false})
        using(var save=new SaveFileDialog{Filter="ZIP|*.zip",FileName="ScreenWeave-KDE.zip"}){
            var local=Address(form,"Windows IPv4","bind.txt","192.168.1.2",18);
            var peer=Address(form,"Linux IPv4","peer.txt","192.168.1.5",55);
            var ok=new Button{Text="Paketi kaydet…",Bounds=new Rectangle(130,94,180,32),DialogResult=DialogResult.OK};
            form.Controls.Add(ok);form.AcceptButton=ok;
            if(form.ShowDialog()!=DialogResult.OK||save.ShowDialog()!=DialogResult.OK)return;
            Export(local.Text.Trim(),peer.Text.Trim(),save.FileName);
            MessageBox.Show("ZIP dosyasını yalnızca kendi dizüstüne aktar. İçinde özel eşleştirme anahtarı var.\nKDE'de klasöre çıkarıp python3 kde.py --install çalıştır.","ScreenWeave");
        }
    }
    public static void Export(string local,string peer,string target){
        string folder=Path.Combine(Panorama.Root,Guid.NewGuid().ToString("N"));
        string zip=folder+".zip";
        try{
            WallpaperServer.Package(local,peer,folder);
            ZipFile.CreateFromDirectory(folder,zip);
            File.Copy(zip,target,true);
        }finally{
            if(Directory.Exists(folder))Directory.Delete(folder,true);
            File.Delete(zip);
        }
    }
    public void Dispose(){poll.Dispose();}
}
