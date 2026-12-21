using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;

// Tracks the pointer in the shared layout while Windows owns the physical
// mouse. All coordinates are logical screen pixels from the saved layout.
sealed class SharedVirtualPointer {
    readonly List<DisplayLayout.Display> displays;
    DisplayLayout.Display current;
    int x,y;
    public SharedVirtualPointer(List<DisplayLayout.Display> displays,Point linuxNative) {
        DisplayLayout.Validate(displays);this.displays=displays;
        var matches=displays.Where(d=>d.device=="linux" && linuxNative.X>=d.native_x && linuxNative.X<d.native_x+d.width &&
                                   linuxNative.Y>=d.native_y && linuxNative.Y<d.native_y+d.height).ToList();
        if(matches.Count!=1)throw new ArgumentException("Linux giriş ekranı belirlenemedi.");
        current=matches[0];x=current.x+linuxNative.X-current.native_x;y=current.y+linuxNative.Y-current.native_y;
    }
    public Point LinuxPoint { get { return new Point(current.native_x+x-current.x,current.native_y+y-current.y); } }
    public bool Move(int dx,int dy,bool allowReturn,out Point windowsPoint) {
        if(MoveAxis(dx,true,allowReturn,out windowsPoint))return true;
        return MoveAxis(dy,false,allowReturn,out windowsPoint);
    }
    bool MoveAxis(int amount,bool horizontal,bool allowReturn,out Point windowsPoint) {
        windowsPoint=Point.Empty;
        int remaining=amount;
        while(remaining!=0){
            int direction=remaining>0?1:-1;
            int coordinate=horizontal?x:y;
            int low=horizontal?current.x:current.y;
            int high=low+(horizontal?current.width:current.height)-1;
            int distance=direction>0?high-coordinate:coordinate-low;
            long magnitude=Math.Abs((long)remaining);
            if(magnitude<=distance){if(horizontal)x+=remaining;else y+=remaining;return false;}
            if(horizontal)x=direction>0?high:low;else y=direction>0?high:low;
            remaining-=direction*(distance+1);
            DisplayLayout.Display next=null;
            foreach(var candidate in displays){
                if(candidate==current)continue;
                bool adjacent=horizontal
                    ? (direction>0?candidate.x==high+1:candidate.x+candidate.width==low) && candidate.y<=y && y<candidate.y+candidate.height
                    : (direction>0?candidate.y==high+1:candidate.y+candidate.height==low) && candidate.x<=x && x<candidate.x+candidate.width;
                if(adjacent){next=candidate;break;}
            }
            if(next==null || (next.device=="windows" && !allowReturn))return false;
            if(horizontal)x+=direction;else y+=direction;
            if(next.device=="windows"){
                int nx=next.native_x+x-next.x,ny=next.native_y+y-next.y;
                // Place the pointer just inside Windows to avoid immediately
                // re-triggering the same edge after handing control back.
                if(horizontal)nx=direction>0?next.native_x+Math.Min(1,next.width-1):next.native_x+Math.Max(0,next.width-2);
                else ny=direction>0?next.native_y+Math.Min(1,next.height-1):next.native_y+Math.Max(0,next.height-2);
                windowsPoint=new Point(nx,ny);return true;
            }
            current=next;
        }
        return false;
    }
}
