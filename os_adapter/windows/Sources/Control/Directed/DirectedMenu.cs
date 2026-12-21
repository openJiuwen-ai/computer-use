// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Threading;

namespace ComputerUse.Windows
{
    // The application owns the actual USER menu loop and its command.
    // This owner can only enter, navigate or cancel that particular loop.
    // It never calls a menu proxy, posts WM_COMMAND or sends desktop keys.
    internal sealed class DirectedMenu
    {
        [DllImport("user32.dll", EntryPoint = "PostMessageW")]
        static extern bool PostMessage(IntPtr window, uint message, IntPtr value, IntPtr data);
        [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y,
                                                                    int w, int h, uint flags);
        [DllImport("user32.dll", EntryPoint = "MapVirtualKeyW")] static extern uint Scan(uint code, uint kind);

        readonly Window root;
        readonly uint thread;
        readonly IntPtr bar;
        readonly List<Window> popups = new List<Window>();
        readonly List<IntPtr> menus = new List<IntPtr>();
        bool started, awaitingEntry;
        // A popup can be represented by the frame's UIA tree or by its
        // own surface. In both cases navigation belongs to the live
        // owner of that exact popup, never an inferred foreground window.
        internal static Window ExistingOwner(Window scope, IntPtr site, IntPtr menu)
        {
            uint pid;
            var thread = Native.GetWindowThreadProcessId(site, out pid);
            if (thread == 0 || pid != scope.Pid || !Native.IsWindowVisible(site) ||
                Native.Class(site) != "#32768" || menu == IntPtr.Zero || NativeMenuItem.PopupMenu(site) != menu)
                return null;
            var owner = Native.GetWindow(site, 4);
            if (owner == IntPtr.Zero || scope.Handle != site && scope.Handle != owner ||
                Native.GetWindowThreadProcessId(owner, out pid) != thread || pid != scope.Pid) return null;
            var q = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
            if (Native.GetGUIThreadInfo(thread, ref q) && q.MenuOwner != owner) return null;
            return scope.Handle == owner ? scope : new Window {
                Handle = owner, Pid = pid, Started = scope.Started, Generation = Native.Generation(owner)
            };
        }

        internal bool Continuing { get { return !started && popups.Count > 0; } }

        internal DirectedMenu(Window root, uint thread, IntPtr site = default(IntPtr), IntPtr menu = default(IntPtr))
        {
            this.root = root;
            this.thread = thread;
            bar = NativeMenuItem.GetMenu(root.Handle);
            if (site != IntPtr.Zero) Remember(site, menu, root.Handle);
            else if (bar == IntPtr.Zero) throw new Failure("input_unavailable", "the original menu bar is unavailable");
        }

        Native.GUI Queue()
        {
            var q = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
            if (!Native.GetGUIThreadInfo(thread, ref q))
                throw new Failure("input_unavailable", "cannot read the original menu queue");
            return q;
        }

        bool PopupWindow(IntPtr h)
        {
            uint pid;
            return h != IntPtr.Zero && Native.GetWindowThreadProcessId(h, out pid) == thread && pid == root.Pid &&
                   Native.Class(h) == "#32768" && Native.GetWindow(h, 4) == root.Handle;
        }

        bool Owns(IntPtr h, IntPtr menu)
        {
            return PopupWindow(h) && NativeMenuItem.PopupMenu(h) == menu;
        }

        internal bool UserPoint
        {
            get
            {
                foreach (var p in popups)
                    if (NativeDesktopEvents.PointerDownOn(p.Handle)) return true;
                return false;
            }
        }

        internal bool Closed
        {
            get
            {
                if (!started) return false;
                Native.GUI q = new Native.GUI { Size = Marshal.SizeOf(typeof(Native.GUI)) };
                return Native.GetGUIThreadInfo(thread, ref q) && q.MenuOwner != root.Handle;
            }
        }

        void CheckLoop()
        {
            var q = Queue();
            if (!started || q.MenuOwner != root.Handle || q.Active != IntPtr.Zero && q.Active != root.Handle ||
                q.Capture != IntPtr.Zero && q.Capture != root.Handle || q.MoveSize != IntPtr.Zero ||
                NativeMenuItem.GetMenu(root.Handle) != bar)
                throw new Failure("input_unavailable", "the original menu loop ended");
            for (int i = 0; i < popups.Count; i++)
            {
                popups[i].Validate();
                if (!Owns(popups[i].Handle, menus[i]))
                    throw new Failure("stale_target", "the application replaced its open menu");
            }
        }

        void Post(uint message, int key, int data)
        {
            if (!PostMessage(root.Handle, message, new IntPtr(key), new IntPtr(data)))
                throw new Failure("execution_unknown", "the application rejected the menu transition");
        }

        void Key(int code)
        {
            int bits = 1 | ((int)Scan((uint)code, 0) << 16) | (code >= 37 && code <= 40 ? 0x1000000 : 0);
            Post(0x100, code, bits);
            Post(0x101, code, bits | unchecked((int)0xc0000000));
        }

        static void Wait(Func<bool> ready, Action check, bool opening = false)
        {
            // A nominal two-millisecond sleep may leave a new USER popup
            // above the occluder for a whole scheduler tick. Yield briefly
            // while it is being created. Keep all waits deadline-bound.
            double fast = opening ? NativeDragSession.Uptime + 20 : 0;
            for (;;)
            {
                check();
                if (ready()) return;
                if (NativeDragSession.Uptime < fast) Thread.Yield();
                else Thread.Sleep(2);
            }
        }

        static bool Above(IntPtr upper, IntPtr lower)
        {
            return NativeTargetLayer.IsAbove(upper, lower, x => Native.GetWindow(x, 3), Native.IsWindow);
        }

        // USER initially puts a popup above the desktop. Keep it above
        // its content but behind the foreground. Shadows and IME helpers
        // can legitimately appear between the popup and its parent.
        static bool Placed(IntPtr h, IntPtr site, IntPtr front)
        {
            return (Native.GetWindowLongPtr(h, -20).ToInt64() & 8) == 0 && Above(h, site) &&
                   (front == IntPtr.Zero || Above(front, h));
        }

        static void Place(IntPtr h, IntPtr after)
        {
            if (after == h || after != IntPtr.Zero && !Native.IsWindow(after))
                throw new Failure("execution_unknown", "the original menu occluder changed");
            if (after == IntPtr.Zero || (Native.GetWindowLongPtr(after, -20).ToInt64() & 8) != 0)
                after = new IntPtr(-2); // HWND_NOTOPMOST, just below the topmost band.
            if (!SetWindowPos(h, after, 0, 0, 0, 0, 1 | 2 | 16 | 512))
                throw new Failure("execution_unknown", "could not lower the application's popup");
        }

        int Level(IntPtr site)
        {
            return popups.FindIndex(p => p.Handle == site && p.Generation == Native.Generation(site));
        }

        internal bool Contains(IntPtr site, IntPtr menu)
        {
            return menu != IntPtr.Zero && Native.IsWindowVisible(site) && Owns(site, menu) &&
                   NativeMenuItem.GetMenu(root.Handle) == bar && !Closed;
        }

        // A keyboard step can change the open path between two item
        // requests. The reservation belongs to the live loop, not the
        // list of popups we happened to open by item.
        internal int TrackSite(IntPtr site, IntPtr menu)
        {
            int level = Level(site);
            if (level >= 0 && menus[level] == menu) return level;
            if (!Contains(site, menu))
                throw new Failure("input_unavailable", "the selected item is outside the original menu");
            Remember(site, menu, root.Handle);
            return 0;
        }

        int RefreshPath(NativeMenuItem item, Action check)
        {
            int level = TrackSite(item.Site, item.Menu);
            // Do not send Escape for a popup already closed by Left.
            for (int i = level + 1; i < popups.Count; i++)
            {
                if (Level(popups[i].Handle) == i && Contains(popups[i].Handle, menus[i])) continue;
                ForgetAfter(i - 1);
                break;
            }
            // Conversely, Right may have opened a child above the selected
            // parent command. Escape that exact child before navigating.
            for (;;)
            {
                check();
                int last = popups.Count - 1;
                var site = popups[last].Handle;
                var child = NativeMenuItem.OpenChild(site, menus[last]);
                if (!PopupWindow(child) || !Native.IsWindowVisible(child) || Level(child) >= 0) break;
                var menu = NativeMenuItem.PopupMenu(child);
                if (menu == IntPtr.Zero) break;
                Remember(child, menu, site);
            }
            return level;
        }

        void ForgetAfter(int level)
        {
            popups.RemoveRange(level + 1, popups.Count - level - 1);
            menus.RemoveRange(level + 1, menus.Count - level - 1);
        }

        internal void Remember(IntPtr popup, IntPtr submenu, IntPtr parent)
        {
            // The standby can receive an acknowledgement for a sibling
            // after the owner backed out of one or more nested menus.
            int level = parent == root.Handle ? -1 : Level(parent);
            if (level < 0 && parent != root.Handle)
                throw new Failure("stale_target", "the original parent menu was replaced");
            ForgetAfter(level);
            if (!Owns(popup, submenu)) throw new Failure("stale_target", "the original popup was replaced");
            var p = new Window { Handle = popup, Pid = root.Pid, Started = root.Started,
                                 Generation = Native.Generation(popup) };
            p.Validate();
            popups.Add(p);
            menus.Add(submenu);
            awaitingEntry = false;
        }

        internal void Arm()
        {
            awaitingEntry = !started && popups.Count == 0;
            started = true;
        }

        internal IntPtr Send(Dictionary<string, object> command, Action check)
        {
            var item = NativeMenuItem.Bind(command);
            if (item.Top)
            {
                if (started || item.Site != root.Handle || item.Menu != bar || Queue().MenuOwner != IntPtr.Zero)
                    throw new Failure("input_unavailable", "cannot enter an existing or unrelated menu");
                check();
                Post(0x112, 0xf100, 0); // SC_KEYMENU. Do not invoke a guessed mnemonic.
                Arm();
                Wait(() => Queue().MenuOwner == root.Handle, check);
                awaitingEntry = false;
            }
            else
            {
                int level = RefreshPath(item, check);
                if (Continuing)
                {
                    check();
                    Arm();
                    CheckLoop();
                    // Menus opened by a pointer may have no highlight yet.
                    if (item.Highlight() < 0) Key(40);
                }
                // A sibling can still be visible in an earlier popup.
                // Escape only our deeper popups, one confirmed level at
                // a time. Do not cancel and re-open the application menu.
                while (popups.Count - 1 > level)
                {
                    int last = popups.Count - 1;
                    var child = popups[last];
                    check();
                    CheckLoop();
                    Key(27);
                    Wait(() => !Native.IsWindowVisible(child.Handle), check);
                    ForgetAfter(last - 1);
                    CheckLoop();
                }
                NativeMenuItem.Bind(command);
            }

            // Navigation is driven by the actual highlight. Separators,
            // disabled items and right-to-left layouts can change its path.
            CheckLoop();
            var visited = new HashSet<int>();
            int index = -1;
            Wait(() => (index = item.Highlight()) >= 0, check);
            while (index != item.Index)
            {
                check();
                CheckLoop();
                if (!visited.Add(index)) throw new Failure("input_unavailable", "the item was not reachable in this menu");
                int previous = index;
                Key(item.Top ? 39 : 40);
                Wait(() => (index = item.Highlight()) >= 0 && index != previous, check);
            }

            var anchor = item.Opens ? NativeTargetLayer.Above(item.Site, h => Native.GetWindow(h, 3), Native.IsWindow,
                Native.IsWindowVisible, DesktopDecorationWindow.IsDecoration, Native.MonitorFromWindow) : IntPtr.Zero;
            var front = Native.GetForegroundWindow();
            if (!item.Opens || !Above(front, item.Site)) front = IntPtr.Zero;
            check();
            CheckLoop();
            item = NativeMenuItem.Bind(command);
            if (item.Highlight() != item.Index || item.Popup != IntPtr.Zero)
                throw new Failure("input_unavailable", "menu selection or expansion changed during navigation");
            // USER owns disabled behavior. Enter on the highlighted item
            // lets the live menu loop decide, without issuing a WM_COMMAND
            // or requiring a disabled submenu to expand.
            if (!item.Opens || item.Disabled)
            {
                Key(13);
                Wait(() => Queue().MenuOwner != root.Handle, check);
                return IntPtr.Zero;
            }
            Key(item.Top ? 40 : 39);
            IntPtr opened = IntPtr.Zero;
            Wait(() => {
                var h = item.Popup;
                // GetMenuBarInfo identifies this item's exact popup.
                // A second provider call into the popup can block until
                // its animation finishes. Check that HMENU after placing.
                if (!PopupWindow(h)) return false;
                opened = h;
                return true;
            }, check, opening: true);
            Place(opened, anchor ?? front);
            Wait(() => Native.IsWindowVisible(opened), check, opening: true);
            Remember(opened, item.Sub, item.Site);
            check();
            CheckLoop();
            // Dropping WS_EX_TOPMOST may leave the popup at the very
            // front of the normal band. Check the actual order as well.
            if (!Placed(opened, item.Site, front))
            {
                Place(opened, anchor ?? front);
                if (!Placed(opened, item.Site, front))
                    throw new Failure("execution_unknown", "the menu did not settle above its own window");
            }
            return opened;
        }

        internal void Cancel()
        {
            if (!started) return;
            try
            {
                root.Validate();
                // SC_KEYMENU is posted. In particular the owner can die
                // while the application is still handling WM_SYSCOMMAND.
                // Never infer completion from a single empty menu sample.
                double stop = NativeDragSession.Uptime + 700;
                if (awaitingEntry)
                {
                    for (;;)
                    {
                        var q = Queue();
                        if (q.MenuOwner == root.Handle) break;
                        if (q.MenuOwner != IntPtr.Zero || q.Active != root.Handle ||
                            Native.GetForegroundWindow() == root.Handle) return;
                        if (NativeDragSession.Uptime >= stop)
                            throw new Failure("execution_unknown", "the queued menu entry was not resolved");
                        Thread.Sleep(2);
                        root.Validate();
                    }
                }
                if (NativeMenuItem.GetMenu(root.Handle) != bar || Queue().MenuOwner != root.Handle) return;
                // Do not dismiss a new user-owned menu that happens to
                // be running on the same thread as the old one.
                if (popups.Count == 0 && Native.GetForegroundWindow() == root.Handle) return;
                if (popups.Count != 0 && (Native.Generation(popups[0].Handle) != popups[0].Generation ||
                                         !Owns(popups[0].Handle, menus[0]))) return;
                UIntPtr ignored;
                if (Native.SendMessageTimeoutRaw(root.Handle, 0x1f, IntPtr.Zero, IntPtr.Zero, 35,
                                                 (uint)Math.Max(1, stop - NativeDragSession.Uptime), out ignored) ==
                    IntPtr.Zero)
                    throw new Failure("execution_unknown", "could not cancel the original menu");
                stop = NativeDragSession.Uptime + 250;
                while (Queue().MenuOwner == root.Handle && NativeDragSession.Uptime < stop) Thread.Sleep(2);
                if (Queue().MenuOwner == root.Handle)
                    throw new Failure("execution_unknown", "the application retained its menu loop");
            }
            catch (NativeWindowEnded) { /* The original menu ended with its window. */ }
        }
    }
}
