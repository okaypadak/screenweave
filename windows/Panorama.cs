using System;
using System.IO;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Windows.Forms;
using System.Runtime.InteropServices;
using Microsoft.Win32;

static class Panorama {
    public static readonly string Root = Directory.CreateDirectory(Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"EkranKarart")).FullName;
    public static readonly string Laptop = Path.Combine(Root,"linux.png");
    public static readonly Rectangle Top = new Rectangle(0,0,4480,1080);
    public static readonly Rectangle Bottom = new Rectangle(2560,1080,1920,1080);
    [DllImport("user32.dll",CharSet=CharSet.Unicode,SetLastError=true)]
    static extern bool SystemParametersInfo(int action,int param,string path,int flags);

    public static Bitmap Render(Image img, int x, int y) {
        double scale = Math.Max(4480.0/img.Width,2160.0/img.Height);
        int w = (int)Math.Ceiling(img.Width*scale), h = (int)Math.Ceiling(img.Height*scale);
        Bitmap map = new Bitmap(4480,2160,PixelFormat.Format24bppRgb);
        using(var g=Graphics.FromImage(map))
        using(var attr=new ImageAttributes()){
            attr.SetWrapMode(WrapMode.TileFlipXY);
            g.InterpolationMode=InterpolationMode.HighQualityBicubic;
            g.DrawImage(img,new Rectangle((int)((4480-w)*x/100.0),(int)((2160-h)*y/100.0),w,h),
                0,0,img.Width,img.Height,GraphicsUnit.Pixel,attr);
        }
        return map;
    }
    public static void Apply(Bitmap map) {
        var screens=Screen.AllScreens;
        if(screens.Length!=2 || !Array.Exists(screens,s=>s.Bounds==new Rectangle(0,0,2560,1080))
            || !Array.Exists(screens,s=>s.Bounds==new Rectangle(2560,0,1920,1080)))
            throw new InvalidOperationException("Beklenen sıra solda 2560×1080, sağda 1920×1080. Windows ekran düzenini kontrol et.");
        string tmp=Laptop+".tmp";
        using(var part=map.Clone(Bottom,map.PixelFormat)) part.Save(tmp,ImageFormat.Png);
        using(var key=Registry.CurrentUser.OpenSubKey(@"Control Panel\Desktop",true)){
            string path=Path.Combine(Root,(string)key.GetValue("WallPaper")==Path.Combine(Root,"A.bmp")?"B.bmp":"A.bmp");
            using(var part=map.Clone(Top,map.PixelFormat)) part.Save(path,ImageFormat.Bmp);
            var style=key.GetValue("WallpaperStyle","10");
            var tile=key.GetValue("TileWallpaper","0");
            key.SetValue("WallpaperStyle","22");
            key.SetValue("TileWallpaper","0");
            if(!SystemParametersInfo(20,0,path,3)){
                int error=Marshal.GetLastWin32Error();
                key.SetValue("WallpaperStyle",style);
                key.SetValue("TileWallpaper",tile);
                throw new System.ComponentModel.Win32Exception(error);
            }
        }
        if(File.Exists(Laptop)) File.Replace(tmp,Laptop,null); else File.Move(tmp,Laptop);
    }
    public static void Choose(string file=null){
        try {
            using(var dialog=new OpenFileDialog{Filter="Resim|*.jpg;*.jpeg;*.png;*.bmp",Title="Panorama seç · önerilen 4480 × 2160 veya üzeri"}){
                if(file==null){
                    if(dialog.ShowDialog()!=DialogResult.OK)return;
                    file=dialog.FileName;
                }
                using(var img=Image.FromFile(file))
                using(var form=new Form{Text="Panorama · Windows + KDE",ClientSize=new Size(936,556),StartPosition=FormStartPosition.CenterScreen,FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false,BackColor=Color.FromArgb(22,30,45),ForeColor=Color.White})
                using(var font=new Font("Segoe UI",10)){
                    form.Font=font;
                    form.ClientSize=new Size(936,556);
                    var view=new PictureBox{Bounds=new Rectangle(20,20,896,432)};
                    var offset=new TrackBar{Bounds=new Rectangle(170,482,320,48),Maximum=100,Value=50,TickStyle=TickStyle.None};
                    var apply=new Button{Text="Panoramayı uygula",Bounds=new Rectangle(700,478,216,42),BackColor=Color.FromArgb(37,104,168),FlatStyle=FlatStyle.Flat};
                    form.Controls.AddRange(new Control[]{view,offset,apply,new Label{Text="Kırpma konumu",Bounds=new Rectangle(20,485,150,32)}});
                    Bitmap map=null;
                    view.Paint+=delegate(object o,PaintEventArgs e){
                        if(map==null)return;
                        var g=e.Graphics;
                        g.DrawImage(map,new Rectangle(0,0,896,216),Top,GraphicsUnit.Pixel);
                        g.DrawImage(map,new Rectangle(512,216,384,216),Bottom,GraphicsUnit.Pixel);
                        g.DrawLine(Pens.White,512,0,512,432);
                        g.DrawLine(Pens.White,512,216,896,216);
                        g.DrawString("Üst sıra    Windows   2560 × 1080  +  1920 × 1080\nAlt sağ     KDE Plasma   1920 × 1080\n\nBu boşlukta ekran yok.",font,Brushes.LightSteelBlue,14,267);
                    };
                    Action refresh=delegate{
                        var next=Render(img,offset.Value,offset.Value);
                        if(map!=null)map.Dispose();
                        map=next;view.Invalidate();
                    };
                    offset.MouseUp+=delegate{refresh();};
                    offset.KeyUp+=delegate{refresh();};
                    apply.Click+=delegate{
                        try{refresh();Apply(map);form.Close();}
                        catch(Exception ex){MessageBox.Show(ex.Message,"Panorama");}
                    };
                    try{refresh();form.ShowDialog();}finally{if(map!=null)map.Dispose();}
                }
            }
        }catch(Exception e){MessageBox.Show(e.Message,"Panorama");}
    }
}
