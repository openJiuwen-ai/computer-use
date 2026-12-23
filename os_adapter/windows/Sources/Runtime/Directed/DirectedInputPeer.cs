// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

namespace ComputerUse.Windows
{
    // The driver and input owner can outlive one another. On .NET Framework
    // Process.GetProcessById(pid).HasExited can succeed while ExitCode throws
    // because that Process never retained a handle. Keep the exact peer alive
    // as a kernel object until we know who completed the pending cleanup.
    internal sealed class DirectedInputPeer : IDisposable
    {
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern uint WaitForSingleObject(SafeProcessHandle process, uint milliseconds);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool GetExitCodeProcess(SafeProcessHandle process, out int code);

        readonly SafeProcessHandle handle;
        readonly Process child;
        internal readonly int Id;

        internal DirectedInputPeer(Process child)
        {
            this.child = child;
            Id = child.Id;
            handle = child.SafeHandle;
        }

        internal DirectedInputPeer(int pid)
        {
            Id = pid;
            int error;
            // Query and wait only. Never request termination rights to a
            // process started by another application.
            var raw = new NativeProcessLifetimeQuery().Open((uint)pid, out error);
            if (raw == IntPtr.Zero) throw new Win32Exception(error);
            handle = new SafeProcessHandle(raw, true);
            try
            {
                using (var peer = Process.GetProcessById(pid))
                using (var self = Process.GetCurrentProcess())
                    if (peer.SessionId != self.SessionId ||
                        !String.Equals(peer.MainModule.FileName, Assembly.GetExecutingAssembly().Location,
                                       StringComparison.OrdinalIgnoreCase) || HasExited)
                        throw new IOException("directed input peer has a different identity");
            }
            catch { handle.Dispose(); throw; }
        }

        internal bool HasExited { get { return WaitForExit(0); } }

        internal bool WaitForExit(int milliseconds)
        {
            uint wait = WaitForSingleObject(handle, (uint)milliseconds);
            if (wait == 0) return true;
            if (wait == 258) return false;
            throw new Win32Exception(Marshal.GetLastWin32Error());
        }

        // Only called after a signalled wait. Exit code 0 acknowledges
        // handback, 2 explicitly reports an unconfirmed cleanup.
        internal int ExitCode
        {
            get
            {
                int code;
                if (!GetExitCodeProcess(handle, out code)) throw new Win32Exception(Marshal.GetLastWin32Error());
                return code;
            }
        }

        public void Dispose()
        {
            if (child == null) handle.Dispose();
            else child.Dispose();
        }
    }
}
