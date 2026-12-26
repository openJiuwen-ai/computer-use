// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Threading;

namespace ComputerUse.Windows
{
    // Called under the listener lock. Only a single uninterrupted source
    // since the caller's token permits a local observation.
    internal sealed class NativeEventSource
    {
        string current;
        long start, last;

        internal void Record(long sequence, string runtime)
        {
            if (runtime != current) start = last;
            last = sequence + 1;
            current = runtime;
        }

        internal string Since(long version, long sequence)
        {
            return version >= start && version < last && last <= sequence ? current : null;
        }
    }

    // UIA requires serial registration/removal on one MTA. Removing an event
    // handler can outlive the entire tree read, even with a transaction timeout.
    // Keep only the newest request. A cold or switching listener has no token,
    // so the existing bounded polling path remains available.
    internal sealed class NativeReadSubscription<T> : IDisposable where T : class
    {
        readonly object gate = new object();
        readonly Func<NativeWindowRecord, T> attach;
        readonly Action detach;
        Thread worker;
        NativeWindowRecord requested, completed;
        T current;
        bool closed;

        internal NativeReadSubscription(Func<NativeWindowRecord, T> attach, Action detach)
        {
            this.attach = attach;
            this.detach = detach;
        }

        internal T Observe(NativeWindowRecord selected)
        {
            lock (gate)
            {
                if (closed) return null;
                if (worker == null)
                {
                    worker = new Thread(Run) { IsBackground = true, Name = "Window UIA events" };
#if NET5_0_OR_GREATER
                    if (OperatingSystem.IsWindows())
#endif
                        worker.SetApartmentState(ApartmentState.MTA);
                    worker.Start();
                }
                requested = selected;
                Monitor.Pulse(gate);
                return completed == selected ? current : null;
            }
        }

        internal T Current(NativeWindowRecord selected)
        {
            lock (gate)
                return !closed && requested == selected && completed == selected ? current : null;
        }

        void Run()
        {
            while (true)
            {
                bool attached;
                lock (gate)
                {
                    while (!closed && completed == requested) Monitor.Wait(gate);
                    attached = current != null;
                    completed = null;
                    current = null;
                }
                if (attached) detach();

                NativeWindowRecord next;
                lock (gate)
                {
                    if (closed) return;
                    next = requested;
                }
                var ready = attach(next);
                lock (gate)
                {
                    completed = next;
                    current = ready;
                }
            }
        }

        public void Dispose()
        {
            lock (gate)
            {
                closed = true;
                Monitor.Pulse(gate);
            }
            // The isolated process owns even an unresponsive COM registration.
            if (worker != null) worker.Join(300);
        }
    }
}
