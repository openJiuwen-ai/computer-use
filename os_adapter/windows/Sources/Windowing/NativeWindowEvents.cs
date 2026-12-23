// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Threading;
using System.Windows.Forms;

namespace ComputerUse.Windows
{
    // Installed only if neither desktop-wide lifetime event is available.
    // A process-scoped out-of-context subscription runs on the same message
    // pump. Never start a second observer for a retained address after a gap.
    internal sealed class NativeWindowEvents : IDisposable
    {
        readonly WindowsFormsSynchronizationContext context = new WindowsFormsSynchronizationContext();
        readonly Native.EventProc callback;
        readonly Dictionary<uint, KeyValuePair<long, IntPtr>> processes =
            new Dictionary<uint, KeyValuePair<long, IntPtr>>();
        readonly int observer = Thread.CurrentThread.ManagedThreadId;
        bool closed;

        internal NativeWindowEvents(Native.EventProc callback)
        {
            this.callback = callback;
        }

        internal bool Observe(uint pid, long started)
        {
            lock (processes)
            {
                KeyValuePair<long, IntPtr> known;
                if (closed || pid == 0) return false;
                if (processes.TryGetValue(pid, out known) && known.Key == started) return true;
            }
            if (Thread.CurrentThread.ManagedThreadId == observer) return Install(pid, started);
            try
            {
                // Do not wait behind a stalled or shutting-down event loop.
                var ready = new System.Threading.Tasks.TaskCompletionSource<bool>();
                context.Post(_ => ready.TrySetResult(Install(pid, started)), null);
                return ready.Task.Wait(100) && ready.Task.Result;
            }
            catch (InvalidOperationException) { return false; }
        }

        bool Install(uint pid, long started)
        {
            lock (processes)
            {
                if (closed) return false;
                KeyValuePair<long, IntPtr> known;
                if (processes.TryGetValue(pid, out known))
                {
                    if (known.Key == started) return true;
                    if (known.Key > started) return false;
                    Native.UnhookWinEvent(known.Value);
                    processes.Remove(pid);
                }
                var hook = Native.SetWinEventHook(0x8000, 0x8001, IntPtr.Zero, callback, pid, 0, 0);
                if (hook == IntPtr.Zero) return false;
                processes.Add(pid, new KeyValuePair<long, IntPtr>(started, hook));
                return true;
            }
        }

        public void Dispose()
        {
            lock (processes)
            {
                closed = true;
                foreach (var pair in processes.Values) Native.UnhookWinEvent(pair.Value);
                processes.Clear();
            }
            context.Dispose();
        }
    }
}
