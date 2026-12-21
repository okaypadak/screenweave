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
        using(var queue=new BlockingCollection<MouseProtocol.Event>(256))
        using(var ready=new ManualResetEvent(false)) {
            WindowsMouseCapture capture=null;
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
                    } catch(Exception e) { startupError=e; if(capture!=null){capture.Dispose();capture=null;} }
                    finally { ready.Set(); }
                }
            });
            try {
                if(!ready.WaitOne(5000))throw new TimeoutException("Fare yakalama başlatılamadı.");
                if(startupError!=null)throw new InvalidOperationException("Fare yakalama başlatılamadı.",startupError);
                if(sendAcknowledgement){stream.WriteByte(4);stream.Flush();}
                var elapsed=Stopwatch.StartNew();
                while(elapsed.Elapsed < TimeSpan.FromMinutes(5)) {
                    long started=Interlocked.Read(ref activatedAt);
                    if(started!=0 && (Stopwatch.GetTimestamp()-started)/(double)Stopwatch.Frequency>=30)break;
                    MouseProtocol.Event e;
                    if(!queue.TryTake(out e,500)) {
                        if(queue.IsCompleted)throw new IOException("Fare yakalama durdu.",startupError);
                        e=new MouseProtocol.Event(MouseProtocol.Heartbeat,0,0,0);
                    }
                    var payload=MouseProtocol.Encode(e);
                    stream.Write(payload,0,payload.Length);stream.Flush();
                }
            } finally {
                lock(gate) { cancelled=true; }
                if(displayChanged!=null)Microsoft.Win32.SystemEvents.DisplaySettingsChanged-=displayChanged;
                // Invoke synchronously so the queue cannot be disposed while
                // the UI callback still attempts to add a final release event.
                if(!dispatcher.IsDisposed) {
                    try { dispatcher.Invoke((Action)delegate {
                        if(owner!=null && closing!=null)owner.FormClosing-=closing;
                        if(capture!=null){capture.Dispose();capture=null;}
                    }); }
                    catch(ObjectDisposedException) { }
                    catch(InvalidOperationException) { }
                }
            }
        }
    }
}
