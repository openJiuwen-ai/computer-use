// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

namespace ComputerUse.Windows
{
    // Many Win32 threads clear hwndFocus on deactivation. Remember the actual native
    // receiver while it is observable. No text, keys, selections or UIA nodes are captured.
    internal sealed class NativeWindowKeyboardFocus : IDisposable
    {
        sealed class Binding
        {
            internal IntPtr Root, Control;
            internal long RootGeneration, ControlGeneration;
            internal uint RootPid, ControlPid;
        }
        static readonly LinkedList<Binding> recent = new LinkedList<Binding>();
        static readonly Native.EventProc changed = (hook, kind, hwnd, obj, child, tid, time) => {
            if (hwnd != IntPtr.Zero) Sample(Native.GetAncestor(hwnd, 2));
        };
        static IntPtr subscription;

        internal static NativeWindowKeyboardFocus Observe()
        {
            subscription = Native.SetWinEventHook(0x8005, 0x8005, IntPtr.Zero, changed, 0, 0, 0); // EVENT_OBJECT_FOCUS
            Sample(Native.GetForegroundWindow());
            return new NativeWindowKeyboardFocus();
        }

        internal static IntPtr Sample(IntPtr root)
        {
            if (root == IntPtr.Zero) return IntPtr.Zero;
            uint pid;
            uint thread = Native.GetWindowThreadProcessId(root, out pid);
            var gui = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
            if (thread == 0 || !Native.GetGUIThreadInfo(thread, ref gui)) return IntPtr.Zero;
            // Some inactive editors retain the caret HWND but clear hwndFocus.
            // A live focus on the same thread is stronger than caret evidence.
            IntPtr control = QueueRecipient.Live(gui.Focus, gui.Caret);
            uint controlPid = control == IntPtr.Zero ? 0 : Native.PID(control);
            if (controlPid == 0 || !Native.Inside(root, control)) return IntPtr.Zero;
            if (subscription != IntPtr.Zero)
            {
                lock (recent)
                {
                    var item = Find(root);
                    if (item == null) item = recent.AddFirst(new Binding { Root = root });
                    else if (item != recent.First) { recent.Remove(item); recent.AddFirst(item); }
                    item.Value.Control = control;
                    item.Value.RootPid = pid;
                    item.Value.ControlPid = controlPid;
                    item.Value.RootGeneration = Native.Generation(root);
                    item.Value.ControlGeneration = Native.Generation(control);
                    if (recent.Count > 64) recent.RemoveLast();
                }
            }
            return control;
        }

        static LinkedListNode<Binding> Find(IntPtr root)
        {
            for (var item = recent.First; item != null; item = item.Next)
                if (item.Value.Root == root) return item;
            return null;
        }

        internal static IntPtr Resolve(IntPtr root)
        {
            var live = Sample(root);
            if (live != IntPtr.Zero || Native.GetForegroundWindow() == root) return live;
            lock (recent)
            {
                var item = Find(root);
                if (item == null) return IntPtr.Zero;
                var saved = item.Value;
                // WPF clears keyboard focus on deactivation. Its old
                // HwndSource still accepts messages but cannot route them
                // to the editor. Live focus and local editor evidence are
                // resolved separately, as are bound application commands.
                if (!Native.WpfSource(saved.Control) &&
                    Native.Generation(root) == saved.RootGeneration && Native.Generation(saved.Control) == saved.ControlGeneration &&
                    Native.IsWindowVisible(saved.Control) && Native.Inside(root, saved.Control) &&
                    Native.PID(saved.Control) == saved.ControlPid && Native.PID(root) == saved.RootPid)
                    return saved.Control;
                recent.Remove(item);
            }
            return IntPtr.Zero;
        }

        public void Dispose()
        {
            if (subscription != IntPtr.Zero) Native.UnhookWinEvent(subscription);
            subscription = IntPtr.Zero;
            lock (recent) recent.Clear();
        }
    }
}
