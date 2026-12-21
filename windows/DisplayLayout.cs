using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;
using System.Windows.Forms;

static class DisplayLayout {
    public sealed class Display {
        public string device, id;
        public int x, y, width, height, native_x, native_y;
    }
    public sealed class Document { public int version; public List<Display> displays; }
    public sealed class Transition { public Display source,target; public string edge; public int start,end; }
    public static string FilePath { get { return Path.Combine(Panorama.Root,"display-layout.json"); } }
    public static void Validate(List<Display> items){
        if(items==null || items.Count<1 || items.Count>64)throw new ArgumentException("Ekran listesi geçersiz.");
        var seen=new HashSet<string>();
        foreach(var item in items){
            if(item==null || (item.device!="windows" && item.device!="linux") || String.IsNullOrEmpty(item.id) || item.id.Length>128 || !seen.Add(item.device+"\0"+item.id))
                throw new ArgumentException("Ekran kimliği geçersiz veya yinelenmiş.");
            foreach(int value in new[]{item.x,item.y,item.width,item.height,item.native_x,item.native_y})
                if(value < -100000 || value > 100000)throw new ArgumentException("Ekran koordinatı sınır dışında.");
            if(item.width<=0 || item.height<=0)throw new ArgumentException("Ekran boyutu geçersiz.");
        }
        for(int i=0;i<items.Count;i++)for(int j=i+1;j<items.Count;j++){
            var a=items[i];var b=items[j];
            if(a.x<b.x+b.width && b.x<a.x+a.width && a.y<b.y+b.height && b.y<a.y+a.height)
                throw new ArgumentException("Ekranlar üst üste gelemez.");
        }
    }
    public static List<Display> Defaults(Screen[] local,List<PairedConnection.Display> remote){
        if(local.Length==0 || remote.Count==0)throw new ArgumentException("Windows ve Linux ekranları gerekli.");
        var items=new List<Display>();
        foreach(var s in local)items.Add(new Display {device="windows",id=s.DeviceName,x=s.Bounds.X,y=s.Bounds.Y,native_x=s.Bounds.X,native_y=s.Bounds.Y,width=s.Bounds.Width,height=s.Bounds.Height});
        int dx=items.Max(s=>s.x+s.width)-remote.Min(s=>s.X);
        int dy=items.Min(s=>s.y)-remote.Min(s=>s.Y);
        foreach(var s in remote)items.Add(new Display {device="linux",id=s.Id,x=s.X+dx,y=s.Y+dy,native_x=s.X,native_y=s.Y,width=s.Width,height=s.Height});
        Validate(items);return items;
    }
    public static List<Transition> Transitions(List<Display> items){
        Validate(items);var result=new List<Transition>();
        foreach(var source in items.Where(s=>s.device=="windows"))foreach(var target in items.Where(s=>s.device=="linux")){
            int lo=Math.Max(source.y,target.y),hi=Math.Min(source.y+source.height,target.y+target.height);
            if(lo<hi){
                if(source.x+source.width==target.x)result.Add(new Transition{source=source,target=target,edge="right",start=lo,end=hi});
                if(target.x+target.width==source.x)result.Add(new Transition{source=source,target=target,edge="left",start=lo,end=hi});
            }
            lo=Math.Max(source.x,target.x);hi=Math.Min(source.x+source.width,target.x+target.width);
            if(lo<hi){
                if(source.y+source.height==target.y)result.Add(new Transition{source=source,target=target,edge="bottom",start=lo,end=hi});
                if(target.y+target.height==source.y)result.Add(new Transition{source=source,target=target,edge="top",start=lo,end=hi});
            }
        }
        return result;
    }
    public static Point? LinuxEntry(List<Display> items,Point cursor,int dx,int dy){
        return LinuxEntryForTransitions(Transitions(items),cursor,dx,dy);
    }
    public static Point? LinuxEntryForTransitions(List<Transition> transitions,Point cursor,int dx,int dy){
        foreach(var transition in transitions){
            var s=transition.source;var t=transition.target;
            bool vertical=transition.edge=="left" || transition.edge=="right";
            int edge=transition.edge=="right"?2:transition.edge=="left"?1:transition.edge=="bottom"?4:3;
            int line=vertical ? (edge==1?s.native_x:s.native_x+s.width-1) : (edge==3?s.native_y:s.native_y+s.height-1);
            int offset=vertical?s.native_y-s.y:s.native_x-s.x;
            int start=transition.start+offset,end=transition.end-1+offset;
            var bounds=new Rectangle(s.native_x,s.native_y,s.width,s.height);
            if(!bounds.Contains(cursor))continue;
            Point crossing;
            if(!MouseInput.Crosses(bounds,cursor,dx,dy,edge,line,start,end,out crossing))continue;
            if(vertical){
                int common=crossing.Y-s.native_y+s.y;
                int targetY=common-t.y+t.native_y;
                int targetX=transition.edge=="right"?t.native_x:t.native_x+t.width-1;
                return new Point(targetX,targetY);
            }else{
                int common=crossing.X-s.native_x+s.x;
                int targetX=common-t.x+t.native_x;
                int targetY=transition.edge=="bottom"?t.native_y:t.native_y+t.height-1;
                return new Point(targetX,targetY);
            }
        }
        return null;
    }
    public static string Serialize(List<Display> items){Validate(items);return new JavaScriptSerializer().Serialize(new Document{version=1,displays=items});}
    public static List<Display> Deserialize(string data){
        var doc=new JavaScriptSerializer().Deserialize<Document>(data);
        if(doc==null || doc.version!=1)throw new ArgumentException("Ekran düzeni sürümü desteklenmiyor.");
        Validate(doc.displays);return doc.displays;
    }
    public static void Save(List<Display> items){
        string data=Serialize(items);
        string temp=FilePath+"."+Guid.NewGuid().ToString("N")+".tmp";
        try {File.WriteAllText(temp,data,new System.Text.UTF8Encoding(false));if(File.Exists(FilePath))File.Replace(temp,FilePath,null);else File.Move(temp,FilePath);}
        finally{if(File.Exists(temp))File.Delete(temp);}
    }
    public static List<Display> Load(){
        return Deserialize(File.ReadAllText(FilePath));
    }
    public static bool SameTopology(List<Display> first,List<Display> second){
        if(first.Count!=second.Count)return false;
        foreach(var a in first){
            if(!second.Any(b=>a.device==b.device && a.id==b.id && a.width==b.width && a.height==b.height && a.native_x==b.native_x && a.native_y==b.native_y))return false;
        }
        return true;
    }
    public static bool MatchesLocalWindows(List<Display> items){
        var local=items.Where(d=>d.device=="windows").ToList();
        var screens=Screen.AllScreens;
        if(local.Count!=screens.Length || screens.Length==0)return false;
        foreach(var screen in screens){
            if(!local.Any(d=>d.id==screen.DeviceName && d.native_x==screen.Bounds.X && d.native_y==screen.Bounds.Y &&
                        d.width==screen.Bounds.Width && d.height==screen.Bounds.Height))return false;
        }
        return true;
    }
    public static void Open(Form parent,List<PairedConnection.Display> remote){
        var initial=Defaults(Screen.AllScreens,remote);
        try {var previous=Load();if(SameTopology(previous,initial))initial=previous;}catch(IOException){}catch(ArgumentException){}catch(InvalidOperationException){}
        using(var dialog=new LayoutWindow(initial,remote))dialog.ShowDialog(parent);
    }

    sealed class LayoutWindow : Form {
        readonly List<Display> displays;
        readonly Panel canvas=new Panel();
        readonly Label status=new Label();
        readonly List<PairedConnection.Display> remote;
        int selected=-1; Point start; int originalX,originalY; float dragScale,dragOx,dragOy;
        public LayoutWindow(List<Display> displays,List<PairedConnection.Display> remote){
            this.displays=displays;this.remote=remote;Text="ScreenWeave - Ekran düzeni";StartPosition=FormStartPosition.CenterParent;ClientSize=new Size(760,480);MinimumSize=new Size(550,380);
            var help=new Label {Text="Ekranları fiziksel konumlarına göre sürükleyin. Komşu kenarlar birbirine tutunur. Mavi: Windows · Turuncu: Linux",Location=new Point(16,15),Size=new Size(720,40),Anchor=AnchorStyles.Left|AnchorStyles.Right|AnchorStyles.Top};
            canvas.Location=new Point(16,60);canvas.Size=new Size(728,330);canvas.Anchor=AnchorStyles.Left|AnchorStyles.Right|AnchorStyles.Top|AnchorStyles.Bottom;canvas.BackColor=Color.FromArgb(25,30,40);
            canvas.Paint+=PaintLayout;canvas.MouseDown+=StartDrag;canvas.MouseMove+=MoveDrag;canvas.MouseUp+=EndDrag;
            status.Location=new Point(16,398);status.Size=new Size(380,45);status.Anchor=AnchorStyles.Bottom|AnchorStyles.Left|AnchorStyles.Right;
            var save=new Button{Text="Düzeni kaydet",Location=new Point(410,410),Size=new Size(150,32),Anchor=AnchorStyles.Bottom|AnchorStyles.Right};
            var sync=new Button{Text="Kaydet ve Linux'a gönder",Location=new Point(570,410),Size=new Size(170,32),Anchor=AnchorStyles.Bottom|AnchorStyles.Right};
            save.Click+=delegate{try{Save(this.displays);DialogResult=DialogResult.OK;Close();}catch(Exception e){status.Text=e.Message;}};
            sync.Click+=delegate{
                try{
                    if(!SameTopology(this.displays,Defaults(Screen.AllScreens,this.remote)))throw new ArgumentException("Ekranlar değişti; listeyi yenileyin.");
                    string snapshot=Serialize(this.displays);Save(this.displays);
                    sync.Enabled=false;save.Enabled=false;canvas.Enabled=false;status.Text="Linux'a gönderiliyor…";
                    System.Threading.ThreadPool.QueueUserWorkItem(delegate{
                        string error=null;try{LayoutSync.SendToLinux(Deserialize(snapshot));}catch(Exception e){error=e.Message;}
                        if(IsDisposed || !IsHandleCreated)return;
                        try{BeginInvoke((Action)delegate{
                            sync.Enabled=true;save.Enabled=true;canvas.Enabled=true;
                            if(error!=null)status.Text="Yerel kayıt yapıldı; gönderilemedi: "+error;
                            else{DialogResult=DialogResult.OK;Close();}
                        });}catch(InvalidOperationException){}
                    });
                }catch(Exception e){status.Text=e.Message;}
            };
            Controls.AddRange(new Control[]{help,canvas,status,save,sync});
        }
        void View(out float scale,out float ox,out float oy){
            int minX=displays.Min(d=>d.x),minY=displays.Min(d=>d.y),maxX=displays.Max(d=>d.x+d.width),maxY=displays.Max(d=>d.y+d.height);
            scale=Math.Min((canvas.ClientSize.Width-48f)/Math.Max(1,maxX-minX),(canvas.ClientSize.Height-48f)/Math.Max(1,maxY-minY));scale=Math.Max(0.001f,scale);
            ox=(canvas.ClientSize.Width-(maxX-minX)*scale)/2-minX*scale;oy=(canvas.ClientSize.Height-(maxY-minY)*scale)/2-minY*scale;
        }
        void PaintLayout(object sender,PaintEventArgs e){
            float scale,ox,oy;if(selected>=0){scale=dragScale;ox=dragOx;oy=dragOy;}else View(out scale,out ox,out oy);
            for(int i=0;i<displays.Count;i++){
                var d=displays[i];var r=new RectangleF(d.x*scale+ox,d.y*scale+oy,d.width*scale,d.height*scale);
                using(var brush=new SolidBrush(d.device=="windows"?Color.SteelBlue:Color.Peru))e.Graphics.FillRectangle(brush,r);
                e.Graphics.DrawRectangle(Pens.White,r.X,r.Y,r.Width,r.Height);
                e.Graphics.DrawString((i+1)+" · "+d.device,SystemFonts.MessageBoxFont,Brushes.White,r.X+5,r.Y+5);
            }
        }
        void StartDrag(object sender,MouseEventArgs e){
            if(e.Button!=MouseButtons.Left)return;float s,ox,oy;View(out s,out ox,out oy);
            for(int i=displays.Count-1;i>=0;i--){var d=displays[i];if(new RectangleF(d.x*s+ox,d.y*s+oy,d.width*s,d.height*s).Contains(e.Location)){
                selected=i;start=e.Location;originalX=d.x;originalY=d.y;dragScale=s;dragOx=ox;dragOy=oy;canvas.Capture=true;break;}}
        }
        void MoveDrag(object sender,MouseEventArgs e){
            if(selected<0)return;var item=displays[selected];int x=originalX+(int)Math.Round((e.X-start.X)/dragScale),y=originalY+(int)Math.Round((e.Y-start.Y)/dragScale);
            double best=12/dragScale;int snapX=x,snapY=y;
            for(int i=0;i<displays.Count;i++)if(i!=selected){var other=displays[i];
                if(y<other.y+other.height && other.y<y+item.height)foreach(int candidate in new[]{other.x+other.width,other.x-item.width}){double distance=Math.Abs((double)candidate-x);if(distance<best){best=distance;snapX=candidate;snapY=y;}}
                if(x<other.x+other.width && other.x<x+item.width)foreach(int candidate in new[]{other.y+other.height,other.y-item.height}){double distance=Math.Abs((double)candidate-y);if(distance<best){best=distance;snapX=x;snapY=candidate;}}
            }
            item.x=Math.Max(-100000,Math.Min(100000,snapX));item.y=Math.Max(-100000,Math.Min(100000,snapY));canvas.Invalidate();
        }
        void EndDrag(object sender,MouseEventArgs e){selected=-1;canvas.Capture=false;canvas.Invalidate();}
    }
}
