// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Runtime.InteropServices;
using System.Threading;

namespace ComputerUse.Windows
{
    // Some top-level frames forward input to their embedded document only
    // while the frame is active in its own input queue. Never attach the
    // sender to that queue or activate a window in the foreground queue.
    internal sealed class DirectedActivation
    {
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        static extern IntPtr CreateWindowEx(uint ex, string cls, string title, uint style, int x, int y, int w,
                                            int h, IntPtr parent, IntPtr menu, IntPtr module, IntPtr data);
        [DllImport("user32.dll")] static extern bool DestroyWindow(IntPtr window);
        [DllImport("user32.dll")] static extern bool AttachThreadInput(uint from, uint to, bool attach);
        [DllImport("user32.dll")] static extern IntPtr SetFocus(IntPtr window);
        [DllImport("user32.dll")] static extern IntPtr SetActiveWindow(IntPtr window);

        readonly Window root;
        readonly uint thread;
        readonly bool menu;
        bool entered, acknowledged, existing;
        Thread release;
        internal bool Releasing { get { return release != null && release.IsAlive; } }
        internal DirectedActivation(Window root, uint thread, bool menu = false)
        {
            this.menu = menu;
            this.root = root;
            this.thread = thread;
        }

        // Applications commonly give a child editor focus in response to
        // WM_ACTIVATE. This is still the same root's inactive input queue.
        // Only a menu may start there. Document keystrokes require the frame.
        internal static bool LocalFocus(Window root, uint thread, Native.GUI q)
        {
            uint pid;
            return q.Focus == IntPtr.Zero || q.Focus == root.Handle ||
                   q.Active == root.Handle && Native.IsChild(root.Handle, q.Focus) &&
                   Native.GetWindowThreadProcessId(q.Focus, out pid) == thread && pid == root.Pid;
        }

        // Do not clear a different window, a new capture, a menu or the
        // user's own focus. The original queue was idle before this call.
        bool OriginalQueue(out Native.GUI q, bool optional = false)
        {
            root.Validate();
            q = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
            uint pid;
            if (Native.GetWindowThreadProcessId(root.Handle, out pid) != thread || pid != root.Pid ||
                !Native.GetGUIThreadInfo(thread, ref q))
            {
                if (optional) return false;
                throw new Failure("execution_unknown", "cannot verify the original document input queue");
            }
            var front = Native.GetForegroundWindow();
            return front != IntPtr.Zero && front != root.Handle &&
                   Native.GetWindowThreadProcessId(front, out pid) != thread && q.Active != front &&
                   q.MenuOwner == IntPtr.Zero && q.MoveSize == IntPtr.Zero && q.Capture == IntPtr.Zero &&
                   (q.Active == IntPtr.Zero || q.Active == root.Handle) &&
                   LocalFocus(root, thread, q);
        }

        // An addressed mouse press can itself give an inactive frame local
        // focus. Only balance that transition if this queue started empty.
        internal bool TrackIdle()
        {
            Native.GUI q;
            entered = OriginalQueue(out q, optional: true) && q.Active == IntPtr.Zero && q.Focus == IntPtr.Zero;
            return entered;
        }

        internal void Begin(int timeout, Action entering)
        {
            Native.GUI q;
            if (entered || existing || !OriginalQueue(out q) ||
                (menu ? NativeMenuItem.GetMenu(root.Handle) == IntPtr.Zero : !Native.BackgroundDocumentSource(root.Handle)) ||
                Native.IsIconic(root.Handle))
                throw new Failure("input_unavailable", "the background queue is no longer available");
            if (menu && q.Active == root.Handle)
            {
                // An earlier application action can have its own local
                // focus. Do not re-activate it or clear it on release.
                existing = true;
                Check();
                return;
            }
            if (q.Active != IntPtr.Zero || q.Focus != IntPtr.Zero)
                throw new Failure("input_unavailable", "the document queue is no longer inactive");
            entering();
            entered = true;
            Send(6, 1, timeout);
            acknowledged = true;
            Check();
        }

        internal void Check()
        {
            Native.GUI q;
            if (!entered && !existing || !OriginalQueue(out q) || q.Active != root.Handle ||
                (menu ? q.Focus == IntPtr.Zero : q.Focus != root.Handle))
                throw new Failure("input_unavailable", "the original window did not retain local keyboard focus");
        }

        void Send(uint message, int value, int timeout)
        {
            UIntPtr ignored;
            if (Native.SendMessageTimeoutRaw(root.Handle, message, new IntPtr(value), IntPtr.Zero,
                                             1 | 2 | 32, (uint)timeout, out ignored) == IntPtr.Zero)
                throw new Failure("execution_unknown", "the document frame did not acknowledge its local focus change");
        }

        // SetFocus(NULL) alone leaves hwndActive pointing into the app.
        // Transfer it within this inactive queue to an unseen SDK-owned
        // window. Detaching removes the SDK window from the app's queue.
        void Drop()
        {
            Native.GUI q;
            if (!OriginalQueue(out q)) return;
            uint me = Native.GetCurrentThreadId();
            // Merely hidden (even HWND_MESSAGE) can take the desktop
            // foreground if the SDK was launched by the foreground app.
            const uint NoActivate = 0x08000000, ToolWindow = 0x80;
            var sink = CreateWindowEx(NoActivate | ToolWindow, "Static", "", 0, 0, 0, 0, 0, new IntPtr(-3),
                                      IntPtr.Zero, IntPtr.Zero, IntPtr.Zero);
            if (sink == IntPtr.Zero)
                throw new Failure("execution_unknown", "cannot create a local focus release window");
            try
            {
                DirectedQueueTransition.BeforeChange();
                if (!OriginalQueue(out q)) return;
                if (!AttachThreadInput(me, thread, true))
                    throw new Failure("execution_unknown", "cannot release the inactive document queue");
                try
                {
                    if (!OriginalQueue(out q)) return;
                    if (q.Focus != IntPtr.Zero) SetFocus(IntPtr.Zero);
                    if (OriginalQueue(out q) && q.Active == root.Handle) SetActiveWindow(sink);
                }
                finally
                {
                    DirectedQueueTransition.BeforeChange();
                    if (!AttachThreadInput(me, thread, false) && Native.IsWindow(root.Handle))
                        throw new Failure("execution_unknown", "document queue detachment was not confirmed");
                }
            }
            finally { DestroyWindow(sink); }
        }

        internal void End(bool recover = false)
        {
            if (!entered && !recover) return;
            entered = false;
            try
            {
                Native.GUI q;
                if (!OriginalQueue(out q)) return;
                if (!acknowledged) Send(0, 0, 500);
                if (!OriginalQueue(out q)) return;
                if (q.Active != IntPtr.Zero || q.Focus != IntPtr.Zero)
                {
                    Exception error = null;
                    release = new Thread(() => {
                        try { Drop(); }
                        catch (Exception e) { error = e; }
                    }) { IsBackground = true, Name = "Directed focus release" };
                    release.Start();
                    if (!release.Join(500)) throw new Failure("execution_unknown", "local focus release timed out");
                    if (error != null) throw error;
                }
                if (!OriginalQueue(out q)) return;
                if (q.Active != IntPtr.Zero || q.Focus != IntPtr.Zero)
                    throw new Failure("execution_unknown", "the document queue retained its keyboard focus");
                if (menu) return;
                // The document can outlive the native queue's focus. Give
                // the original frame its own paired blur notifications.
                Send(8, 0, 180);
                if (OriginalQueue(out q) && q.Active == IntPtr.Zero && q.Focus == IntPtr.Zero)
                    Send(6, 0, 180);
                if (OriginalQueue(out q) && (q.Active != IntPtr.Zero || q.Focus != IntPtr.Zero))
                    throw new Failure("execution_unknown", "local keyboard focus returned during handoff");
            }
            catch (NativeWindowEnded) { /* No surviving original receiver. */ }
        }
    }
}
