// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Diagnostics;
using System.Drawing;
using System.Runtime.InteropServices;

namespace ComputerUse.Windows
{
    internal static class AgentPointerRenderer
    {
        static readonly IntPtr MessageOnly = new IntPtr(-3);
        delegate bool WindowCallback(IntPtr handle, IntPtr data);

        // This private child never accepts keyboard input. Even an invisible
        // GDI+ or IME window can stall a raw UIA desktop snapshot if suspended.
        internal static bool Initialize()
        {
            ImmDisableIME(uint.MaxValue); // Only threads of this renderer process.
            using (var image = new Bitmap(1, 1))
            using (var graphics = Graphics.FromImage(image))
                graphics.Clear(Color.Transparent);

            using (var self = Process.GetCurrentProcess())
            {
                bool detached = true;
                WindowCallback detach = (handle, data) =>
                {
                    if (Native.PID(handle) != self.Id) return true;
                    if (IsWindowVisible(handle) || SetParent(handle, MessageOnly) == IntPtr.Zero)
                        detached = false;
                    return true;
                };
                foreach (ProcessThread thread in self.Threads)
                    EnumThreadWindows(thread.Id, detach, IntPtr.Zero);
                return detached;
            }
        }

        [DllImport("imm32.dll")]
        static extern bool ImmDisableIME(uint thread);
        [DllImport("user32.dll")]
        static extern bool EnumThreadWindows(int thread, WindowCallback callback, IntPtr data);
        [DllImport("user32.dll")]
        static extern bool IsWindowVisible(IntPtr handle);
        [DllImport("user32.dll")]
        static extern IntPtr SetParent(IntPtr handle, IntPtr parent);
    }
}
