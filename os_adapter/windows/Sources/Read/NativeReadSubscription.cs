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
        readonly Func<NativeWindowRecord, bool, T> attach;
        readonly Action detach;
        Thread worker;
        NativeWindowRecord requested, completed;
        bool requestedForeground, completedForeground;
        T current;
        bool closed;

        internal NativeReadSubscription(Func<NativeWindowRecord, bool, T> attach, Action detach)
        {
            this.attach = attach;
            this.detach = detach;
        }

        bool Ready { get { return requested == completed && requestedForeground == completedForeground; } }

        internal T Observe(NativeWindowRecord selected, bool foreground = false)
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
                requestedForeground = foreground;
                // An early attach can lose a race with UIA startup. Retry
                // only when a later foreground observation asks for it.
                if (foreground && Ready && current == null) completed = null;
                Monitor.Pulse(gate);
                return Ready ? current : null;
            }
        }

        internal T Current(NativeWindowRecord selected, Func<NativeWindowRecord, bool> foregroundPoll = null)
        {
            T active;
            lock (gate)
            {
                if (closed || requested != selected || !Ready) return null;
                active = current;
                if (active == null || !completedForeground || foregroundPoll == null) return active;
            }
            // Only a foreground observation sampled the desktop. Keep native
            // queries outside the registration thread's lock.
            return foregroundPoll(selected) ? active : null;
        }

        void Run()
        {
            while (true)
            {
                bool attached;
                lock (gate)
                {
                    while (!closed && Ready) Monitor.Wait(gate);
                    attached = current != null;
                    completed = null;
                    current = null;
                }
                if (attached) detach();

                NativeWindowRecord next;
                bool foreground;
                lock (gate)
                {
                    if (closed) return;
                    next = requested;
                    foreground = requestedForeground;
                }
                var ready = attach(next, foreground);
                lock (gate)
                {
                    completed = next;
                    completedForeground = foreground;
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
