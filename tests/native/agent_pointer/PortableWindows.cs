// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// Compile the production renderer without a live Win32 desktop. Never turn
// unsupported window calls into a simulated success.
using System;
using System.Collections.Generic;
using System.Drawing;

namespace ComputerUse.Windows
{
    internal struct NativePointerPoint { internal int X, Y; }

    internal static class NativeObservationGraph
    {
        internal static Dictionary<string, object> PropertyRecord(object value, object[] pool)
        {
            var row = Wire.Object(value);
            return row.ContainsKey("property") ? Wire.Object(pool[(int)row["property"]]) : row;
        }
    }

    internal static class Native
    {
        internal struct POINT { internal int X, Y; }
        internal static void InitializeDpiAwareness() { throw new PlatformNotSupportedException(); }
        internal static uint PID(IntPtr handle) { throw new PlatformNotSupportedException(); }
        internal static bool IsWindow(IntPtr handle) { throw new PlatformNotSupportedException(); }
        internal static bool IsIconic(IntPtr handle) { throw new PlatformNotSupportedException(); }
        internal static string Title(IntPtr handle) { throw new PlatformNotSupportedException(); }
        internal static IntPtr GetWindow(IntPtr handle, int command) { throw new PlatformNotSupportedException(); }
        internal static bool ShowWindow(IntPtr handle, int command) { throw new PlatformNotSupportedException(); }
        internal static Rectangle Bounds(IntPtr handle) { throw new PlatformNotSupportedException(); }
    }

    internal static class NativeWindowDiscovery
    {
        internal static bool Visible(IntPtr handle) { throw new PlatformNotSupportedException(); }
    }

    internal static class NativeProcessLifetime
    {
        internal static void Require(uint pid, long started) { throw new PlatformNotSupportedException(); }
    }
}
