// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Runtime.InteropServices;

namespace ComputerUse.Windows
{
    internal static class NativeClientPoint
    {
        [DllImport("user32.dll")] static extern bool ScreenToClient(IntPtr window, ref Native.POINT point);
        [DllImport("user32.dll")] static extern IntPtr ChildWindowFromPointEx(IntPtr window, Native.POINT point, uint flags);
        [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr window, out Native.RECT rect);

        // One input source can represent a whole logical surface. Its
        // provider checks capture before accepting an off-cursor press.
        // Use the same queue owner and messages as other mouse receivers.
        internal static bool NeedsCapturedEntry(IntPtr handle)
        {
            return Native.WpfSource(handle) && Native.GetAncestor(handle, 2) != Native.GetForegroundWindow();
        }

        internal static void RequirePressSource(IntPtr handle)
        {
            if (Native.BackgroundDocumentSource(handle))
                throw new Failure("input_unavailable", "the background source can activate on button-down; use an exact control action or explicit Computer input");
            if (!Native.WpfSource(handle) || NeedsCapturedEntry(handle)) return;
            // HwndMouseInputProvider won't activate the mouse from an
            // addressed button message while another source owns the cursor.
            uint pid;
            var gui = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
            Native.POINT point;
            if (Native.GetGUIThreadInfo(Native.GetWindowThreadProcessId(handle, out pid), ref gui) &&
                gui.Capture == handle || Native.GetCursorPos(out point) && Native.WindowFromPoint(point) == handle)
                return;
            throw new Failure("input_unavailable", "the WPF mouse source requires capture or the cursor over its window");
        }

        internal static Native.POINT Client(IntPtr handle, Native.POINT screen)
        {
            if (!ScreenToClient(handle, ref screen))
                throw new Failure("stale_target", "the original window's client coordinates are unavailable");
            return screen;
        }
        internal static Window Receiver(Window root, Native.POINT screen, Request request, bool skipDisabled = false)
        {
            var handle = root.Handle;
            for (int depth = 0; depth < 64; depth++)
            {
                request.Check();
                var client = Client(handle, screen);
                Native.RECT rect;
                if (!GetClientRect(handle, out rect) || client.X < rect.Left || client.X >= rect.Right ||
                    client.Y < rect.Top || client.Y >= rect.Bottom)
                    throw new Failure("input_unavailable", "the point is outside the original window's client area");
                var child = ChildWindowFromPointEx(handle, client, skipDisabled ? 1u | 2u | 4u : 1u | 4u);
                if (child == IntPtr.Zero)
                    throw new Failure("input_unavailable", "the point left the client area during child-window resolution");
                if (child == handle)
                    return root.BindReceiver(handle);
                if (!Native.Inside(root.Handle, child))
                    throw new Failure("input_unavailable", "the client point left the original window");
                if (!skipDisabled && !Native.IsWindowEnabled(child))
                    throw new Failure("input_unavailable", "a disabled child occupies the client point");
                handle = child;
            }
            throw new Failure("input_unavailable", "the directed recipient exceeds the window nesting budget");
        }
        internal static IntPtr Pack(int x, int y)
        {
            if (x < Int16.MinValue || x > Int16.MaxValue || y < Int16.MinValue || y > Int16.MaxValue)
                throw new Failure("input_unavailable", "the client point exceeds signed mouse message coordinates");
            return new IntPtr(unchecked((int)(((uint)y & 65535) << 16 | ((uint)x & 65535))));
        }
    }
}
