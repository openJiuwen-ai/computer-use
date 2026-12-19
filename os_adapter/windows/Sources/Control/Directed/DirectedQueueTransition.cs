// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Runtime.InteropServices;
using System.Threading;
using Microsoft.Win32.SafeHandles;

namespace ComputerUse.Windows
{
    // On an IME desktop, even a change between two unrelated inactive
    // queues can interrupt a foreground keystroke. Neither the foreground
    // thread nor its input is ours. Observe only the session activity time.
    internal static class DirectedQueueTransition
    {
        const uint HighResolution = 2, ModifyAndWait = 0x00100002;
        [DllImport("kernel32.dll", EntryPoint = "CreateWaitableTimerExW")]
        static extern SafeWaitHandle CreateTimer(IntPtr attributes, IntPtr name, uint flags, uint access);
        [DllImport("kernel32.dll")]
        static extern bool SetWaitableTimer(SafeWaitHandle timer, ref long due, int period,
                                            IntPtr callback, IntPtr argument, bool resume);
        [DllImport("kernel32.dll")]
        static extern uint WaitForSingleObject(SafeWaitHandle timer, uint timeout);

        // Do not raise the timer resolution for the desktop. A timer is
        // needed only during recent activity. On older systems make the
        // same bounded attempt at the available scheduler resolution.
        static void Pause(SafeWaitHandle timer, bool settle)
        {
            long due = settle ? -85000L : -18000L; // Relative 100 ns units.
            if (timer.IsInvalid ||
                !SetWaitableTimer(timer, ref due, 0, IntPtr.Zero, IntPtr.Zero, false) ||
                WaitForSingleObject(timer, 20) != 0)
                Thread.Sleep(settle ? 9 : 2);
        }

        // More than one input can have the same timestamp. When the most
        // recent sample is still in the current tick, let that tick close
        // before testing for a quiet interval. The tick can wrap. Equality
        // of two samples cannot establish that the editor consumed a key.
        static uint Age(uint stamp) { return unchecked((uint)Environment.TickCount - stamp); }

        internal static void BeforeChange()
        {
            // A foreground typing loop can run indefinitely. Bound the
            // observation even on cleanup, without refusing a valid target.
            const uint recentMs = 30;
            const int pollMs = 52, limitMs = 76;
            var last = NativeDesktopImpact.LastActivity;
            if (!last.HasValue || Age(last.Value) >= recentMs) return;
            double start = NativeDragSession.Uptime;
            using (var timer = CreateTimer(IntPtr.Zero, IntPtr.Zero, HighResolution, ModifyAndWait))
            {
                do
                {
                    uint age = Age(last.Value);
                    if (age >= recentMs) return;
                    bool settle = age > 0 || NativeDragSession.Uptime - start >= pollMs;
                    Pause(timer, settle);
                    var current = NativeDesktopImpact.LastActivity;
                    if (!current.HasValue || (settle && current == last)) return;
                    last = current;
                } while (NativeDragSession.Uptime - start < limitMs);
            }
        }
    }
}
