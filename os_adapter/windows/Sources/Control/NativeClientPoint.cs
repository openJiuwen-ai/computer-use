// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

namespace ComputerUse.Windows
{
    internal static class NativeClientPoint
    {
        internal static Native.POINT Project(Native.POINT point, System.Drawing.Rectangle frame,
                                             System.Drawing.Rectangle current)
        {
            if (frame.Size != current.Size)
                throw new Failure("snapshot_expired", "the original receiving surface resized before the press");
            return new Native.POINT {
                X = NativeAppDragPosition.Translate(point.X, frame.X, current.X),
                Y = NativeAppDragPosition.Translate(point.Y, frame.Y, current.Y)
            };
        }

        [DllImport("user32.dll")] static extern bool ScreenToClient(IntPtr window, ref Native.POINT point);
        [DllImport("user32.dll", SetLastError = true)] static extern int MapWindowPoints(
            IntPtr from, IntPtr to, ref Native.POINT point, uint count);
        [DllImport("user32.dll")] static extern IntPtr ChildWindowFromPointEx(IntPtr window, Native.POINT point, uint flags);
        [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr window, out Native.RECT rect);

        // One input source can represent a whole logical surface. Its
        // provider checks capture before accepting an off-cursor press.
        // Use the same queue owner and messages as other mouse receivers.
        internal static bool NeedsCapturedEntry(IntPtr handle)
        {
            return Native.WpfSource(handle) && Native.GetAncestor(handle, 2) != Native.GetForegroundWindow();
        }

        static bool TryClient(IntPtr handle, Native.POINT screen, out Native.POINT client)
        {
            // Map one physical screen point, including WS_EX_LAYOUTRTL.
            // A failed provider may already have modified its input buffer.
            client = screen;
            Native.SetLastError(0);
            int offset = MapWindowPoints(IntPtr.Zero, handle, ref client, 1);
            if (PointerFrame.Mapped(offset, Marshal.GetLastWin32Error())) return true;
            client = screen;
            return (Native.GetWindowLongPtr(handle, -20).ToInt64() & 0x00400000) == 0 &&
                   ScreenToClient(handle, ref client);
        }

        internal static Native.POINT Client(IntPtr handle, Native.POINT screen)
        {
            Native.POINT client;
            if (TryClient(handle, screen, out client)) return client;
            throw new Failure("input_unavailable", "the original HWND could not convert this screen point to client coordinates");
        }

        // A window capture includes its non-client area. Only consult the
        // addressed window, never the foreground window covering this point.
        internal static int? FrameHit(IntPtr handle, Native.POINT screen, int timeout)
        {
            Native.POINT client;
            Native.RECT rect;
            if (TryClient(handle, screen, out client) && GetClientRect(handle, out rect) &&
                client.X >= rect.Left && client.X < rect.Right &&
                client.Y >= rect.Top && client.Y < rect.Bottom) return null;
            if (!Native.Bounds(handle).Contains(screen.X, screen.Y))
                throw new Failure("input_unavailable", "the point left the original window frame");
            if (NativeMenuItem.At(handle, true, screen) != null) return 5; // HTMENU
            UIntPtr result;
            if (Native.SendMessageTimeoutRaw(handle, 0x84, IntPtr.Zero, Pack(screen.X, screen.Y),
                                             1 | 2 | 32, (uint)Math.Max(1, Math.Min(100, timeout)), out result) == IntPtr.Zero)
                return PointerFrame.Pending;
            int hit = unchecked((int)result.ToUInt64());
            return hit == 1 ? (int?)null : hit;
        }

        internal static Window Receiver(Window root, Native.POINT screen, Request request)
        {
            var handle = root.Handle;
            var visited = new HashSet<IntPtr>();
            while (visited.Add(handle))
            {
                request.Check();
                var client = Client(handle, screen);
                Native.RECT rect;
                if (GetClientRect(handle, out rect) && (client.X < rect.Left || client.X >= rect.Right ||
                    client.Y < rect.Top || client.Y >= rect.Bottom))
                    throw new Failure("input_unavailable", "the point is outside the original window's client area");
                // Disabled is a handling decision of this recipient. Never
                // skip it to a sibling or to the underlying parent.
                var child = ChildWindowFromPointEx(handle, client, 1u | 4u);
                if (child == IntPtr.Zero || child == handle)
                    return root.BindReceiver(handle);
                if (!Native.Inside(root.Handle, child))
                    throw new Failure("input_unavailable", "the client point left the original window");
                if (!Native.IsWindowEnabled(child)) return root.BindReceiver(child);
                handle = child;
            }
            throw new Failure("input_unavailable", "the original client hierarchy changed during hit testing");
        }
        internal static IntPtr Pack(int x, int y)
        {
            if (x < Int16.MinValue || x > Int16.MaxValue || y < Int16.MinValue || y > Int16.MaxValue)
                throw new Failure("input_unavailable", "the client point exceeds signed mouse message coordinates");
            return new IntPtr(unchecked((int)(((uint)y & 65535) << 16 | ((uint)x & 65535))));
        }
    }
}
