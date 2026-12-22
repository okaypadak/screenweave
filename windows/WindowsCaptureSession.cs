using System;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.IO;
using System.Threading;
using System.Windows.Forms;
using System.Collections.Generic;

// Runs on the connection worker. Raw input and the low-level hook are always
// created and destroyed on the existing WinForms UI thread.
static class WindowsCaptureSession {
    public static void Run(Stream stream, Control dispatcher) {
        Run(stream,dispatcher,true);
    }
    public static void Run(Stream stream, Control dispatcher, bool sendAcknowledgement) {
        Run(stream,dispatcher,sendAcknowledgement,null);
    }
    public static void Run(Stream stream, Control dispatcher, bool sendAcknowledgement,List<DisplayLayout.Display> layout) {
        if(dispatcher==null || dispatcher.IsDisposed)throw new InvalidOperationException("Fare yakalama arayüzü kullanılamıyor.");
        var transitions=layout==null?null:DisplayLayout.Transitions(layout);
        if(transitions!=null && transitions.Count==0)throw new InvalidOperationException("Windows ve Linux ekranları ortak bir kenarda birleşmiyor.");
        if(transitions!=null) {
            var summary=new List<string>();
            foreach(var tr in transitions) summary.Add(tr.source.id+":"+tr.edge+"["+tr.start+".."+tr.end+"]->"+tr.target.id);
            WallpaperServer.Log("capture-armed transitions="+string.Join(";",summary.ToArray()));
        } else {
            WallpaperServer.Log("capture-immediate");
        }
        using(var queue=new BlockingCollection<MouseProtocol.Event>(2048))
        using(var ready=new ManualResetEvent(false)) {
            WindowsMouseCapture capture=null;
            ClipboardSync clipboard=null;
            Form owner=dispatcher as Form;
            FormClosingEventHandler closing=null;
            EventHandler displayChanged=null;
            Exception startupError=null;
            bool cancelled=false;
            long activatedAt=0;
            object gate=new object();
            dispatcher.BeginInvoke((Action)delegate {
                lock(gate) {
                    if(cancelled)return;
                    try {
                        capture=new WindowsMouseCapture(delegate(MouseProtocol.Event e) {
                            if(!queue.TryAdd(e))throw new InvalidOperationException("Fare aktarım kuyruğu doldu.");
                        },delegate(Exception e){startupError=e;queue.CompleteAdding();});
                        clipboard=new ClipboardSync(null);
                        if(layout==null) {
                            capture.BeginForwarding();
                            Interlocked.Exchange(ref activatedAt,Stopwatch.GetTimestamp());
                        } else {
                            capture.Arm(delegate(System.Drawing.Point point,int dx,int dy) {
                                return DisplayLayout.LinuxEntryForTransitions(transitions,point,dx,dy);
                            },delegate { Interlocked.Exchange(ref activatedAt,Stopwatch.GetTimestamp()); },
                              delegate { Interlocked.Exchange(ref activatedAt,0); },layout);
                        }
                        if(owner!=null) {
                            closing=delegate {
                                if(capture!=null){try{capture.Dispose();}catch{}capture=null;}
                            };
                            owner.FormClosing+=closing;
                        }
                        displayChanged=delegate {
                            try { dispatcher.BeginInvoke((Action)delegate {
                                try { if(capture!=null){capture.Dispose();capture=null;} }
                                finally { try{queue.CompleteAdding();}catch(ObjectDisposedException){} }
                            }); } catch(InvalidOperationException) { }
                        };
                        Microsoft.Win32.SystemEvents.DisplaySettingsChanged+=displayChanged;
                    } catch(Exception e) { startupError=e; if(clipboard!=null){clipboard.Dispose();clipboard=null;} if(capture!=null){capture.Dispose();capture=null;} }
                    finally { ready.Set(); }
                }
            });
            try {
                if(!ready.WaitOne(5000))throw new TimeoutException("Fare yakalama başlatılamadı.");
                if(startupError!=null)throw new InvalidOperationException("Fare yakalama başlatılamadı.",startupError);
                if(sendAcknowledgement){stream.WriteByte(4);stream.Flush();}
                var elapsed=Stopwatch.StartNew();
                var batch=new List<MouseProtocol.Event>(64);
                var writeBuffer=new MemoryStream(MouseProtocol.Size*64);
                while(elapsed.Elapsed < TimeSpan.FromMinutes(5)) {
                    long started=Interlocked.Read(ref activatedAt);
                    if(started!=0 && (Stopwatch.GetTimestamp()-started)/(double)Stopwatch.Frequency>=30) {
                        WallpaperServer.Log("capture-active-timeout-30s");
                        break;
                    }
                    MouseProtocol.Event e;
                    if(!queue.TryTake(out e,500)) {
                        if(queue.IsCompleted)throw new IOException("Fare yakalama durdu.",startupError);
                        e=new MouseProtocol.Event(MouseProtocol.Heartbeat,0,0,0);
                    }
                    batch.Clear();
                    batch.Add(e);
                    MouseProtocol.Event next;
                    while(batch.Count<64 && queue.TryTake(out next,0)) {
                        int lastIndex=batch.Count-1;
                        var last=batch[lastIndex];
                        if(last.Kind==MouseProtocol.LogicalAbsolute && next.Kind==MouseProtocol.LogicalAbsolute) {
                            batch[lastIndex]=next;
                        } else if(last.Kind==MouseProtocol.Relative && next.Kind==MouseProtocol.Relative &&
                                  Math.Abs((long)last.X+next.X)<=32767 && Math.Abs((long)last.Y+next.Y)<=32767) {
                            batch[lastIndex]=new MouseProtocol.Event(MouseProtocol.Relative,last.X+next.X,last.Y+next.Y,0);
                        } else {
                            batch.Add(next);
                        }
                    }
                    writeBuffer.SetLength(0);
                    for(int i=0;i<batch.Count;i++) {
                        var payload=MouseProtocol.Encode(batch[i]);
                        writeBuffer.Write(payload,0,payload.Length);
                    }
                    stream.Write(writeBuffer.GetBuffer(),0,(int)writeBuffer.Length);
                    stream.Flush();
                }
                WallpaperServer.Log("capture-ended elapsed="+elapsed.Elapsed.TotalSeconds.ToString("0.0")+"s");
            } catch(Exception ex) {
                WallpaperServer.Log("capture-session-error "+ex.GetType().Name+": "+ex.Message);
                throw;
            } finally {
                lock(gate) { cancelled=true; }
                if(displayChanged!=null)Microsoft.Win32.SystemEvents.DisplaySettingsChanged-=displayChanged;
                // Invoke synchronously so the queue cannot be disposed while
                // the UI callback still attempts to add a final release event.
                if(!dispatcher.IsDisposed) {
                    try { dispatcher.Invoke((Action)delegate {
                        if(owner!=null && closing!=null)owner.FormClosing-=closing;
                        if(clipboard!=null){clipboard.Dispose();clipboard=null;}
                        if(capture!=null){capture.Dispose();capture=null;}
                    }); }
                    catch(ObjectDisposedException) { }
                    catch(InvalidOperationException) { }
                }
            }
        }
    }
}
