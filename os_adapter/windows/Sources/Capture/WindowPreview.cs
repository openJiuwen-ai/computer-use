// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;

namespace ComputerUse.Windows
{
    // The driver owns the window lifetime. Encoding and socket I/O run in a
    // separate, job-owned WGC process and never occupy the observation worker.
    internal sealed class WindowPreview
    {
        readonly object gate = new object();
        NativeChildProcess worker;
        int revision;

        internal void Configure(object raw, Dictionary<string, object> entry = null, long generation = 0)
        {
            NativeChildProcess previous;
            int current;
            lock (gate)
            {
                previous = worker;
                worker = null;
                current = ++revision;
            }
            // Disposing a worker may wait on process teardown.
            ThreadPool.QueueUserWorkItem(_ => {
                NativeChildProcess next = null;
                try
                {
                    if (previous != null) previous.Dispose();
                    if (raw == null || entry == null) return;
                    lock (gate) { if (current != revision) return; }
                    var selected = new Window { Handle = new IntPtr(Convert.ToInt64(entry["handle"])),
                        Pid = Convert.ToUInt32(entry["pid"]), Started = Int64.Parse((string)entry["started"]),
                        Generation = generation, Scope = (string)entry["surface"], Name = (string)entry["name"] };
                    var p = Wire.Object(raw);
                    string key = Wire.Str(p, "key");
                    if (!Equals(p["surface"], selected.Scope) || key.Length != 48 || !key.All(Uri.IsHexDigit)) return;
                    int port = (int)Wire.Num(p, "port", 1, 65535, true);
                    selected.Validate();
                    var exe = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "computer-use-capture.exe");
                    next = new NativeChildProcess("--window-preview", exe);
                    next.Send(Wire.Obj("handle", selected.Handle.ToInt64(), "pid", selected.Pid,
                        "started", selected.Started.ToString()));
                    // A PID and process start time cannot distinguish two windows from
                    // the same process that used the same HWND. Check our original
                    // destroy generation after WGC has acquired its specific item.
                    if (next.Poll(5000) != "bound" || !Native.GenerationTrackingAvailable) return;
                    selected.Validate();
                    lock (gate)
                    {
                        if (current != revision) return;
                        next.Send(Wire.Obj("name", selected.Name, "key", key, "port", port));
                        worker = next;
                        next = null;
                    }
                }
                catch (Exception) { /* Optional viewing has no input effects. */ }
                finally { if (next != null) next.Dispose(); }
            });
        }
    }
}
