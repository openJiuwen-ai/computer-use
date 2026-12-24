// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Runtime.InteropServices;

namespace ComputerUse.Windows
{
    // A Win32 drop-down list commits when a button is released over one of its
    // items. Selecting the item moves the selection only, and closing the list
    // cancels it. Enter reaches the owner's commit only while its combo box
    // holds focus, which an Expand-opened list does not give it.
    internal static class NativeDropDownCommit
    {
        [StructLayout(LayoutKind.Sequential)]
        struct Rect
        {
            internal int Left, Top, Right, Bottom;
        }

        [DllImport("user32.dll", EntryPoint = "SendMessageTimeoutW", SetLastError = true)]
        static extern IntPtr SendMessageTimeout(IntPtr h, uint message, IntPtr w, ref Rect l, uint flags, uint timeout,
                                                out UIntPtr result);
        [DllImport("user32.dll")]
        static extern bool GetClientRect(IntPtr h, out Rect rect);

        // The list's own click on its current item.
        internal static Action Click(IntPtr list, Request r)
        {
            return () => {
                // Windows converts a window-addressed mouse LPARAM between DPI
                // contexts; the item rectangle is in the list's own units.
                var previous = Native.SetThreadDpiAwarenessContext(Native.GetWindowDpiAwarenessContext(list));
                try
                {
                    ClickCurrent(list, r);
                }
                finally
                {
                    if (previous != IntPtr.Zero)
                        Native.SetThreadDpiAwarenessContext(previous);
                }
            };
        }

        static void ClickCurrent(IntPtr list, Request r)
        {
            var index = (long)Send(list, 0x0188, IntPtr.Zero, IntPtr.Zero, r).ToUInt64();
            if (index < 0)
                throw new Failure("execution_unknown", "the item was selected but its drop-down has no current item");
            var item = ItemRect(list, index, r);
            Rect client;
            if (!GetClientRect(list, out client))
                throw new Failure("execution_unknown", "the item was selected but its drop-down closed");
            if (item.Top < client.Top || item.Bottom > client.Bottom)
            {
                Send(list, 0x0197, new IntPtr(index), IntPtr.Zero, r);
                item = ItemRect(list, index, r);
            }
            var point = new IntPtr((((item.Top + item.Bottom) / 2) << 16) | (((item.Left + item.Right) / 2) & 0xffff));
            Send(list, 0x0200, IntPtr.Zero, point, r);
            Send(list, 0x0201, new IntPtr(1), point, r);
            Send(list, 0x0202, IntPtr.Zero, point, r);
        }

        static uint Timeout(Request r)
        {
            return (uint)Math.Max(1, Math.Min(1000, r.Deadline - Wire.Now));
        }

        static UIntPtr Send(IntPtr list, uint message, IntPtr w, IntPtr l, Request r)
        {
            UIntPtr result;
            if (Native.SendMessageTimeoutRaw(list, message, w, l, 1 | 2 | 32, Timeout(r), out result) == IntPtr.Zero)
                throw new Failure("execution_unknown", "the item was selected but its drop-down did not acknowledge the click");
            return result;
        }

        static Rect ItemRect(IntPtr list, long index, Request r)
        {
            var item = new Rect();
            UIntPtr result;
            if (SendMessageTimeout(list, 0x0198, new IntPtr(index), ref item, 1 | 2 | 32, Timeout(r),
                                   out result) == IntPtr.Zero || (long)result.ToUInt64() == -1)
                throw new Failure("execution_unknown", "the item was selected but its drop-down item has no position");
            return item;
        }
    }
}
