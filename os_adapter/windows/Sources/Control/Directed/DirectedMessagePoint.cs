// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Drawing;
using System.Runtime.InteropServices;

namespace ComputerUse.Windows
{
    internal enum MessagePointPreparation { Skipped, Waited, Posted }

    internal static class DirectedMessagePoint
    {
        const int PreparationMs = 95;
        const int TurnMs = 32;
        // Leave room for a coarse scheduler tick and two further calls.
        const int InitialDelayReserveMs = 16 + 2;

        [DllImport("user32.dll", EntryPoint = "PostThreadMessageW", SetLastError = true)]
        static extern bool PostThreadMessage(uint thread, uint message, IntPtr value, IntPtr data);

        static bool Turn(IntPtr window, double until)
        {
            int left = (int)(until - NativeDragSession.Uptime);
            UIntPtr ignored;
            return left > 0 && Native.SendMessageTimeoutRaw(window, 0, IntPtr.Zero, IntPtr.Zero,
                1 | 2 | 32, (uint)Math.Min(TurnMs, left), out ignored) != IntPtr.Zero;
        }

        static bool Background(Window root, uint thread)
        {
            var foreground = Native.GetForegroundWindow();
            uint pid;
            return foreground != root.Handle && Native.GetWindowThreadProcessId(foreground, out pid) != thread;
        }

        // SendMessage does not advance the receiver's last dequeued point.
        // A thread-only MOVE has no destination HWND. It can be observed by
        // a message filter, but cannot add a second addressed click or drag.
        // Every wait can run application code, even if no MOVE is posted.
        internal static MessagePointPreparation Prepare(Window root, Window window, Native.POINT screen,
                                                        int buttons, int timeout, bool initialPress = false,
                                                        Action beforePost = null)
        {
            double until = NativeDragSession.Uptime + Math.Min(timeout, PreparationMs);
            uint pid;
            uint thread = Native.GetWindowThreadProcessId(window.Handle, out pid);
            if (thread == 0 || pid != window.Pid || !Background(root, thread))
                return MessagePointPreparation.Skipped;

            // Unlike an HWND mouse LPARAM, a thread-only value is not
            // converted to the receiver's coordinate space by Windows.
            var point = new Point(screen.X, screen.Y);
            IntPtr scaling;
            if (!PointerCoordinates.Logical(root.Handle, window.Handle, ref point, out scaling) ||
                point.X < short.MinValue || point.X > short.MaxValue ||
                point.Y < short.MinValue || point.Y > short.MaxValue) return MessagePointPreparation.Skipped;

            // An overdue timer retrieved just after MOVE replaces GetMessagePos.
            // Give the pump time to finish pending work before publishing the
            // point. All three WM_NULL turns share the same short budget.
            if (Turn(window.Handle, until))
            {
                // Across DPI contexts a second, window-addressed MOVE can
                // arrive as the queues are joined for DOWN, even when the
                // cursor is stationary. Allow one clock tick for it only
                // on this edge. Do not sleep along the drag or on release.
                if (initialPress && scaling != IntPtr.Zero && until - NativeDragSession.Uptime > InitialDelayReserveMs)
                    System.Threading.Thread.Sleep(1);
                else System.Threading.Thread.Yield();
                if (Native.GetWindowThreadProcessId(window.Handle, out pid) == thread && pid == window.Pid)
                    Turn(window.Handle, until);
            }
            // The queue may have started a different interaction during
            // either turn. Even a thread-only marker reaches message filters.
            if (beforePost != null) beforePost();
            window.Validate();
            if (NativeDragSession.Uptime >= until || !Background(root, thread) ||
                !Native.Inside(root.Handle, window.Handle) ||
                Native.GetWindowThreadProcessId(window.Handle, out pid) != thread || pid != window.Pid ||
                !PostThreadMessage(thread, 0x200, new IntPtr(buttons), NativeClientPoint.Pack(point.X, point.Y)))
                return MessagePointPreparation.Waited;

            // Neither a reply nor posting proves the receiver took the point.
            Turn(window.Handle, until);
            return MessagePointPreparation.Posted;
        }
    }
}
