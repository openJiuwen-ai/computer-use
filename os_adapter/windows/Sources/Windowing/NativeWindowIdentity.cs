// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Diagnostics;

namespace ComputerUse.Windows
{
    // Retained native window lifetime, shared by read and execute. No legacy
    // observation, input receiver or control strategy is stored here.
    internal sealed class Window
    {
        internal IntPtr Handle;
        internal uint Pid;
        internal long Started, Generation;
        internal readonly double FirstSeen = Wire.Now;
        internal string Ref, Scope, Selector, Name;
        // Hosted editors may run in a different process from the top-level
        // shell. Bind the actual child's process and generation; never lend
        // it the shell's lifetime. Each sender rechecks the live parent edge.
        internal Window BindReceiver(IntPtr handle)
        {
            long generation = Native.Generation(handle);
            uint pid = Native.PID(handle);
            if (pid == 0 || !Native.Inside(Handle, handle))
                throw new NativeWindowEnded("the input recipient left its original window");
            long started = Started;
            if (pid != Pid)
            {
                try
                {
                    using (var process = Process.GetProcessById((int)pid))
                        started = process.StartTime.ToUniversalTime().Ticks;
                }
                catch (Exception error)
                {
                    throw new Failure("input_unavailable", "cannot establish the hosted recipient lifetime: " + error.Message);
                }
            }
            var receiver = new Window { Handle = handle, Pid = pid, Started = started, Generation = generation };
            if (pid != Pid)
            {
                receiver.Validate();
                if (!Native.Inside(Handle, handle))
                    throw new NativeWindowEnded("the hosted recipient changed parent during resolution");
            }
            return receiver;
        }

        internal void Validate()
        {
            Native.RequireWindowEvents(Pid, Started);
            uint observedPid = Native.PID(Handle);
            if (!Native.IsWindow(Handle) || Native.Generation(Handle) != Generation ||
                observedPid != 0 && observedPid != Pid)
                throw new NativeWindowEnded("the selected window closed or was replaced; no other document was selected");
            NativeProcessLifetime.Require(Pid, Started);
            // A missing PID is a failed lookup. Retry against this same
            // handle after checking the original process, never another HWND.
            if (observedPid != 0) return;
            observedPid = Native.PID(Handle);
            if (!Native.IsWindow(Handle) || Native.Generation(Handle) != Generation ||
                observedPid != 0 && observedPid != Pid)
                throw new NativeWindowEnded("the selected window closed or was replaced during the process query");
            if (observedPid == 0)
                throw new Failure("observation_incomplete", "the selected window's process remains unavailable after refresh");
        }
    }
}
