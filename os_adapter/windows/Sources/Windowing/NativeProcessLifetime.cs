// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Diagnostics;
using System.Runtime.InteropServices;

namespace ComputerUse.Windows
{
    internal sealed class NativeWindowEnded : Failure
    {
        internal NativeWindowEnded(string detail) : base("stale_target", detail) { }
    }

    internal interface INativeProcessLifetimeQuery
    {
        IntPtr Open(uint pid, out int error);
        long LegacyStarted(uint pid);
        bool CreationTime(IntPtr process, out long created);
        uint Wait(IntPtr process);
        bool Close(IntPtr process);
    }
    internal sealed class NativeProcessLifetimeQuery : INativeProcessLifetimeQuery
    {
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern IntPtr OpenProcess(uint access, bool inherit, uint pid);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool GetProcessTimes(IntPtr process, out long created, out long exited, out long kernel,
                                           out long user);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern uint WaitForSingleObject(IntPtr process, uint milliseconds);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool CloseHandle(IntPtr process);
        public IntPtr Open(uint pid, out int error)
        {
            IntPtr process = OpenProcess(0x1000 | 0x100000, false, pid); // QUERY_LIMITED_INFORMATION | SYNCHRONIZE
            error = Marshal.GetLastWin32Error();
            return process;
        }
        public long LegacyStarted(uint pid)
        {
            using (var process = Process.GetProcessById((int)pid)) return process.StartTime.ToUniversalTime().Ticks;
        }
        public bool CreationTime(IntPtr process, out long created)
        {
            long exited, kernel, user;
            return GetProcessTimes(process, out created, out exited, out kernel, out user);
        }
        public uint Wait(IntPtr process)
        {
            return WaitForSingleObject(process, 0);
        }
        public bool Close(IntPtr process)
        {
            return CloseHandle(process);
        }
    }
    internal static class NativeProcessLifetime
    {
        static readonly INativeProcessLifetimeQuery native = new NativeProcessLifetimeQuery();
        static void CheckStart(uint pid, long started, INativeProcessLifetimeQuery query, string missing)
        {
            // The framework can still identify the live process without the
            // SYNCHRONIZE right, or after a failed call on the first handle.
            long actual;
            try { actual = query.LegacyStarted(pid); }
            catch (Failure) { throw; }
            catch (Exception error)
            {
                if (!(error is InvalidOperationException || error is ArgumentException ||
                    error is System.ComponentModel.Win32Exception || error is UnauthorizedAccessException))
                    throw;
                throw new Failure("observation_incomplete", missing +
                    "; the independent process start time is unavailable");
            }
            if (actual != started)
                throw new NativeWindowEnded("the selected application process identity changed");
        }

        internal static void Require(uint pid, long started, INativeProcessLifetimeQuery query = null)
        {
            query = query ?? native;
            int error;
            IntPtr process = query.Open(pid, out error);
            if (process == IntPtr.Zero)
            {
                CheckStart(pid, started, query, "process query failed (Win32 " + error + ")");
                return;
            }
            bool confirmed, closed;
            try
            {
                long created;
                bool known = query.CreationTime(process, out created);
                // Match Process.StartTime.ToUniversalTime().Ticks exactly,
                // including Framework's FILETIME -> local -> UTC conversion.
                if (known && DateTime.FromFileTime(created).ToUniversalTime().Ticks != started)
                    throw new NativeWindowEnded("the selected application process identity changed");
                uint state = query.Wait(process);
                if (state == 0)
                    throw new NativeWindowEnded("the selected application process ended");
                confirmed = known && state == 258;
            }
            finally { closed = query.Close(process); }
            if (!closed)
                throw new Failure("observation_incomplete", "process identity query handle could not be released");
            if (!confirmed) CheckStart(pid, started, query, "process time or liveness query failed");
        }
    }
}
