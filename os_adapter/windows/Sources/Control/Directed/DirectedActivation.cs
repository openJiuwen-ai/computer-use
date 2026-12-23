// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Runtime.InteropServices;

namespace ComputerUse.Windows
{
    // Activation belongs to the application's GUI thread. A request owns
    // only its input pair. Inspect the live queue again on every request,
    // including the first one from a different SDK client.
    internal sealed class DirectedActivation
    {
        [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y,
                                                                 int width, int height, uint flags);

        readonly Window root;
        readonly uint thread;
        readonly bool menu;
        bool prepared;
        internal string MenuFocus { get; private set; }

        internal DirectedActivation(Window root, uint thread, bool menu = false)
        {
            this.root = root;
            this.thread = thread;
            this.menu = menu;
        }

        // A locally active window can still be completely behind the user's
        // foreground. Do not borrow its queue during capture or a menu loop.
        static bool PreparationQueue(IntPtr handle, uint thread, out Native.GUI q, bool menu = false)
        {
            q = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
            uint pid;
            var front = Native.GetForegroundWindow();
            if (thread == 0 || front == IntPtr.Zero || !Native.IsWindowEnabled(handle) || !Native.IsWindowVisible(handle) ||
                !Native.GetGUIThreadInfo(thread, ref q) || q.MenuOwner != IntPtr.Zero ||
                q.MoveSize != IntPtr.Zero || q.Capture != IntPtr.Zero) return false;
            // The requested frame can already be the foreground. Address
            // its own HMENU directly without borrowing any input queue.
            if (front == handle) return menu && q.Active == handle;
            return Native.GetWindowThreadProcessId(front, out pid) != thread && q.Active != front;
        }

        // Another frame of this application may own the same background
        // queue. Its focus is not a receiver for the requested frame.
        static bool SiblingOwnsFocus(Native.GUI q, uint thread, uint process)
        {
            uint pid;
            return Native.GetWindowThreadProcessId(q.Active, out pid) == thread && pid == process &&
                   (q.Focus == IntPtr.Zero || Native.Inside(q.Active, q.Focus));
        }

        // WM_SETFOCUS restoration is only for a missing local receiver.
        // Focus in a sibling must not suppress restoration in this frame.
        internal static bool NeedsFocus(IntPtr handle, bool requireNoCaret = false)
        {
            Native.GUI q;
            return NeedsFocus(handle, requireNoCaret, out q);
        }

        static bool NeedsFocus(IntPtr handle, bool requireNoCaret, out Native.GUI q)
        {
            uint pid;
            uint thread = Native.GetWindowThreadProcessId(handle, out pid);
            if (!PreparationQueue(handle, thread, out q)) return false;
            if (q.Active != IntPtr.Zero && q.Active != handle)
                return SiblingOwnsFocus(q, thread, pid) &&
                       (!requireNoCaret || q.Caret == IntPtr.Zero || Native.Inside(q.Active, q.Caret));
            return q.Focus == IntPtr.Zero && (!requireNoCaret || q.Caret == IntPtr.Zero);
        }

        static bool Available(Window root, uint expectedThread, bool menu, out Native.GUI q)
        {
            uint pid;
            uint thread = Native.GetWindowThreadProcessId(root.Handle, out pid);
            if (!PreparationQueue(root.Handle, thread, out q, menu) || pid != root.Pid ||
                expectedThread != 0 && thread != expectedThread || Native.IsIconic(root.Handle))
                return false;
            if (q.Active != IntPtr.Zero && q.Active != root.Handle)
                return SiblingOwnsFocus(q, thread, root.Pid);
            // A native menu can coexist with its own child editor. Document
            // keystrokes must still go through the original frame itself.
            return q.Focus == IntPtr.Zero || q.Focus == root.Handle ||
                   menu && q.Active == root.Handle && Native.IsChild(root.Handle, q.Focus) &&
                   Native.GetWindowThreadProcessId(q.Focus, out pid) == thread && pid == root.Pid;
        }

        internal static bool CanPrepare(Window root, bool menu = false)
        {
            Native.GUI q;
            return (menu || Native.BackgroundDocumentSource(root.Handle)) && Available(root, 0, menu, out q);
        }

        // Some frames raise themselves while processing WM_ACTIVATE even
        // though the desktop foreground and its keyboard focus never change.
        // Lower only this frame, only past a window it actually overtook.
        // Never promote a window, touch its owner or change its topmost band.
        static bool RestoreOrder(Window root, IntPtr above, long generation, Action validate)
        {
            if (above == IntPtr.Zero || Native.GetWindow(root.Handle, 3) == above ||
                !NativeTargetLayer.IsAbove(root.Handle, above, h => Native.GetWindow(h, 3), Native.IsWindow))
                return false;
            root.Validate();
            if (!Native.IsWindow(above) || Native.Generation(above) != generation ||
                (Native.GetWindowLongPtr(above, -20).ToInt64() & 8) != 0 ||
                (Native.GetWindowLongPtr(root.Handle, -20).ToInt64() & 8) != 0)
                return false;
            validate();
            // SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_NOOWNERZORDER
            SetWindowPos(root.Handle, above, 0, 0, 0, 0, 1 | 2 | 16 | 512);
            return true; // A repositioning attempt, not proof of occlusion.
        }

        static bool Notify(Window root, IntPtr active, int timeout, Action entering, Action validate)
        {
            var above = NativeTargetLayer.Above(root.Handle, h => Native.GetWindow(h, 3), Native.IsWindow,
                Native.IsWindowVisible, DesktopDecorationWindow.IsDecoration, Native.MonitorFromWindow) ?? IntPtr.Zero;
            var generation = Native.Generation(above);
            root.Validate();
            entering();
            UIntPtr ignored;
            var previous = active == root.Handle ? IntPtr.Zero : active;
            if (Native.SendMessageTimeoutRaw(root.Handle, 6, new IntPtr(1), previous,
                                             1 | 2 | 32, (uint)timeout, out ignored) == IntPtr.Zero)
                throw new Failure("execution_unknown", "the window did not acknowledge local activation");
            return RestoreOrder(root, above, generation, validate);
        }

        // An editor host can select its child only on activation. Give the
        // original frame that opportunity only while it still has no receiver.
        internal static void RestoreEditor(Window root, Request request, KeyboardPreparation trace)
        {
            Native.GUI q;
            if (!NeedsFocus(root.Handle, true, out q)) return;
            int timeout = (int)Math.Max(1, Math.Min(250, request.Deadline - Wire.Now));
            bool lowered = Notify(root, q.Active, timeout, () => trace.Enter("WM_ACTIVATE"), trace.CheckOwnership);
            trace.Acknowledge(lowered);
            request.Check();
        }

        internal bool Begin(int timeout, Action entering, Action validate)
        {
            root.Validate();
            Native.GUI q;
            if (prepared || !Available(root, thread, menu, out q) ||
                (menu ? NativeMenuItem.GetMenu(root.Handle) == IntPtr.Zero : !Native.BackgroundDocumentSource(root.Handle)))
                throw new Failure("input_unavailable", "the background queue is no longer available");
            prepared = true;
            bool repositioned = false;
            if (q.Active != root.Handle || q.Focus == IntPtr.Zero && (!menu || Native.GetForegroundWindow() != root.Handle))
                repositioned = Notify(root, q.Active, timeout, entering, validate);
            // Some native frames leave their child editor unselected after
            // WM_ACTIVATE. A local focus notification lets the application
            // choose it. Never displace a live receiver or require a reply
            // before addressing the independent menu command.
            if (menu && NeedsFocus(root.Handle, true, out q) && q.Focus == IntPtr.Zero &&
                q.Active == IntPtr.Zero && q.Caret == IntPtr.Zero)
            {
                root.Validate();
                entering();
                UIntPtr ignored;
                MenuFocus = Native.SendMessageTimeoutRaw(root.Handle, 7, IntPtr.Zero, IntPtr.Zero, 1 | 2 | 32,
                    (uint)Math.Max(1, Math.Min(100, timeout)), out ignored) == IntPtr.Zero ? "possible" : "invoked";
                validate();
            }
            Check();
            return repositioned;
        }

        internal void Check()
        {
            root.Validate();
            Native.GUI q;
            if (!prepared || !Available(root, thread, menu, out q) ||
                (menu ? q.Active != IntPtr.Zero && q.Active != root.Handle :
                        q.Active != root.Handle || q.Focus == IntPtr.Zero))
                throw new Failure("input_unavailable", "the original window did not retain local keyboard focus");
        }
    }
}
