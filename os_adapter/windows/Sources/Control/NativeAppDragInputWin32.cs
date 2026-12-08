// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

namespace ComputerUse.Windows
{
    // Addressed messages never move the real pointer, activate a window or
    // modify the system button state. Controls must support this message route.
    internal sealed class NativeAppDragInputWin32 : INativeDragInput, INativeAppDragContext
    {
        [DllImport("user32.dll")] static extern bool ScreenToClient(IntPtr window, ref Native.POINT point);
        [DllImport("user32.dll")] static extern IntPtr ChildWindowFromPointEx(IntPtr window, Native.POINT point, uint flags);
        [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr window, out Native.RECT rect);
        readonly Window root, receiver;
        readonly NativeAppDragPosition position;
        System.Drawing.Rectangle frame;
        readonly NativeCaptureGeometry canvas = new NativeCaptureGeometry(0, 0, 1, 1, 1);

        internal NativeAppDragInputWin32(Dictionary<string, object> endpoint, Request request)
        {
            request.Check();
            var handle = new IntPtr(Int64.Parse(Wire.Str(endpoint, "window")));
            root = new Window { Handle = handle, Pid = (uint)Wire.Num(endpoint, "pid", 1, UInt32.MaxValue, true),
                Started = Int64.Parse(Wire.Str(endpoint, "started")), Generation = Int64.Parse(Wire.Str(endpoint, "generation")) };
            root.Validate();
            Frame(endpoint);
            NativeInputAccess.RequireWindow(handle);
            if (!Native.IsWindowVisible(handle) || Native.IsIconic(handle) || !Native.IsWindowEnabled(handle))
                throw new Failure("input_unavailable", "directed drag requires its visible, enabled original window");
            var screen = new Native.POINT { X = (int)Wire.Num(endpoint, "x", Int32.MinValue, Int32.MaxValue),
                                          Y = (int)Wire.Num(endpoint, "y", Int32.MinValue, Int32.MaxValue) };
            position = new NativeAppDragPosition(frame.X, frame.Y, new NativePointerPoint(screen.X, screen.Y));
            for (int depth = 0; depth < 64; depth++)
            {
                request.Check();
                var client = screen;
                Native.RECT rect;
                if (!ScreenToClient(handle, ref client) || !GetClientRect(handle, out rect) ||
                    client.X < rect.Left || client.X >= rect.Right || client.Y < rect.Top || client.Y >= rect.Bottom)
                    throw new Failure("input_unavailable", "directed drag start must be inside its original client area");
                var child = ChildWindowFromPointEx(handle, client, 1 | 2 | 4);
                if (child == IntPtr.Zero || child == handle) break;
                if (depth == 63) throw new Failure("input_unavailable", "directed recipient nesting exceeds resolution budget");
                if (Native.PID(child) != root.Pid || !Native.Inside(root.Handle, child))
                    throw new Failure("unsupported_operation", "cross-process child input requires a qualified directed provider");
                handle = child;
            }
            receiver = new Window { Handle = handle, Pid = root.Pid, Started = root.Started,
                                    Generation = Native.Generation(handle) };
            RequireDesktop();
        }

        void Frame(Dictionary<string, object> endpoint)
        {
            var value = Wire.Object(endpoint["frame"]);
            frame = new System.Drawing.Rectangle((int)value["x"], (int)value["y"], (int)value["width"], (int)value["height"]);
            RequireFrame();
        }
        void RequireFrame()
        {
            if (Native.Bounds(root.Handle) != frame)
                throw new Failure("snapshot_expired", "directed window moved during this input step; no new point is selected");
        }
        public NativePointerPoint Resume(Dictionary<string, object> endpoint, Request request)
        {
            request.Check(); RequireDesktop(); Frame(endpoint);
            return position.Resume(frame.X, frame.Y);
        }

        public IDisposable Acquire(Request request) { return new NativeDesktopLease(request); }
        public void RequireIdle(Request request) { request.Check(); RequireDesktop(); }
        public void RequireDesktop()
        {
            if (!Native.GenerationTrackingAvailable)
                throw new Failure("input_unavailable", "original directed recipient lifetime tracking is unavailable");
            try
            {
                root.Validate(); receiver.Validate();
                if (!Native.Inside(root.Handle, receiver.Handle)) throw new NativeDragRecipientGone();
            }
            catch (NativeWindowEnded) { throw new NativeDragRecipientGone(); }
            string reason;
            if (!Native.Interactive(out reason, requireForeground: false))
                throw Failure.DesktopUnavailable("Original directed input desktop unavailable: " + reason);
            NativeDesktopState.RequireInput();
            NativeInputAccess.RequireWindow(receiver.Handle);
        }
        public NativeCaptureGeometry Screen(NativePointerPoint[] points, Request request)
        { request.Check(); RequireDesktop(); return canvas; }

        public int Send(NativePointerEvent[] events)
        {
            int accepted = 0;
            foreach (var value in events)
            {
                RequireDesktop();
                bool up = (value.Flags & 4) != 0, down = (value.Flags & 2) != 0;
                if (!up) RequireFrame();
                var currentFrame = up ? Native.Bounds(root.Handle) : frame;
                var client = position.MessagePoint(new NativePointerPoint(value.X, value.Y), up,
                    currentFrame.X, currentFrame.Y, screen =>
                    {
                        var point = new Native.POINT { X = screen.X, Y = screen.Y };
                        if (!ScreenToClient(receiver.Handle, ref point))
                            throw new Failure("stale_target", "original directed recipient coordinates are unavailable");
                        return new NativePointerPoint(point.X, point.Y);
                    });
                if (client.X < Int16.MinValue || client.X > Int16.MaxValue ||
                    client.Y < Int16.MinValue || client.Y > Int16.MaxValue)
                    throw new Failure("invalid_request", "directed mouse coordinates exceed signed message coordinates");
                var packed = new IntPtr(unchecked((int)(((uint)client.Y & 65535) << 16 | ((uint)client.X & 65535))));
                UIntPtr result;
                // A timeout may hide a dispatched prefix. The owner preserves
                // unknown effect and attempts only the matching directed UP.
                if (Native.SendMessageTimeoutRaw(receiver.Handle, up ? 0x202u : down ? 0x201u : 0x200u,
                    new IntPtr(up ? 0 : 1), packed, 1 | 2 | 32, 100, out result) == IntPtr.Zero)
                    throw new NativeAppDragUncertain();
                accepted++;
            }
            return accepted;
        }
    }
}
