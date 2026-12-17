// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Diagnostics;

namespace ComputerUse.Windows
{
    internal sealed class NativeWindowEnded : Failure
    {
        internal NativeWindowEnded(string detail) : base("stale_target", detail) { }
    }

    // Retained native window lifetime, shared by read and execute. No legacy
    // observation, input receiver or control strategy is stored here.
    internal sealed class Window
    {
        internal IntPtr Handle;
        internal uint Pid;
        internal long Started, Generation;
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
            uint observedPid = Native.PID(Handle);
            if (!Native.IsWindow(Handle) || Native.Generation(Handle) != Generation ||
                observedPid != 0 && observedPid != Pid)
                throw new NativeWindowEnded("the selected window closed or was replaced; no other document was selected");
            if (observedPid == 0)
                throw new Failure("stale_target", "the selected window's native process could not be verified");
            try
            {
                NativeProcessLifetime.Require(Pid, Started);
            }
            catch (NativeWindowEnded)
            {
                throw;
            }
            catch
            {
                throw new Failure("stale_target", "the selected application process could not be verified");
            }
        }
    }
}
