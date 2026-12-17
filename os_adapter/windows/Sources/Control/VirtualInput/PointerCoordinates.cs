// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Drawing;
using System.Runtime.InteropServices;

namespace ComputerUse.Windows
{
    // Convert the physical screen point into the units used by the receiving queue.
    internal static class PointerCoordinates
    {
        [DllImport("user32.dll")] static extern bool PhysicalToLogicalPointForPerMonitorDPI(IntPtr hwnd, ref Point point);
        [DllImport("user32.dll")] static extern IntPtr GetWindowDpiAwarenessContext(IntPtr hwnd);
        [DllImport("user32.dll")] static extern int GetAwarenessFromDpiAwarenessContext(IntPtr context);
        [DllImport("user32.dll")] static extern bool AreDpiAwarenessContextsEqual(IntPtr first, IntPtr second);

        internal static bool Logical(IntPtr root, IntPtr window, ref Point point, out IntPtr scaling)
        {
            scaling = GetWindowDpiAwarenessContext(window);
            if (scaling == IntPtr.Zero) return false;
            if (GetAwarenessFromDpiAwarenessContext(scaling) == 2)
            {
                scaling = IntPtr.Zero; // Per-monitor windows already use physical units.
                return true;
            }
            var original = point;
            if (PhysicalToLogicalPointForPerMonitorDPI(window, ref point)) return true;
            // A captured child can receive MOVE or UP outside its bounds.
            // Only a root with the same transform is a valid fallback.
            point = original;
            return window != root && AreDpiAwarenessContextsEqual(scaling, GetWindowDpiAwarenessContext(root)) &&
                   PhysicalToLogicalPointForPerMonitorDPI(root, ref point);
        }
    }
}
