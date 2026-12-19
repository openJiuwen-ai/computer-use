// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Windows.Automation;
using UIA = NativeUIA;

namespace ComputerUse.Windows
{
    // An MSAA menu item, row or cell can expose a real accessible object but no UIA
    // RuntimeId. Keep that exact COM object alive for this observation only.
    // Another traversal, even with an identical label/path, gets its own
    // reference. Never give an anonymous child index this authority.
    internal sealed class NativeAccessibleReference
    {
        const int MenuItem = 0xc, Row = 0x1c, Cell = 0x1d, Text = 0x2a, Self = 0;
        internal readonly string Id = NativeReadStore.Token("msaa");
        readonly UIA.IAccessible item;

        NativeAccessibleReference(UIA.IAccessible item)
        {
            this.item = item;
            IsCell = Equals(item.get_accRole(Self), Cell);
        }

        static UIA.IAccessible Peer(UiaElement element, int role)
        {
            var peer = UiaClient.Call(() => element.Native.GetCurrentPattern(
                (int)UIA.UIA_PatternIds.UIA_LegacyIAccessiblePatternId)) as UIA.IUIAutomationLegacyIAccessiblePattern;
            if (peer == null || peer.CurrentChildId != Self || peer.CurrentRole != role) return null;
            var client = peer.GetIAccessible() as UIA.IAccessible;
            return client != null && Equals(client.get_accRole(Self), role) ? client : null;
        }

        static UIA.IAccessible Current(UiaElement element)
        {
            int type = element.Native.CurrentControlType;
            // WinForms exposes the MSAA row as a UIA Custom element. Its
            // identity is also required along the relation to the cell.
            int role = type == ControlType.MenuItem.Id ? MenuItem :
                       type == ControlType.DataItem.Id ? Cell :
                       type == ControlType.Custom.Id ? Row : 0;
            return role == 0 ? null : Peer(element, role);
        }

        [DllImport("oleacc.dll")]
        static extern int AccessibleObjectFromWindow(IntPtr hwnd, uint id, ref Guid iid,
            [MarshalAs(UnmanagedType.Interface)] out UIA.IAccessible client);

        internal static UIA.IAccessible Client(IntPtr hwnd)
        {
            var iid = typeof(UIA.IAccessible).GUID;
            UIA.IAccessible client;
            return AccessibleObjectFromWindow(hwnd, 0xfffffffc, ref iid, out client) == 0 ? client : null;
        }

        // An occluded frame can detach its rendering HWND before any
        // accessibility client has requested the web content. A fresh UIA
        // document query followed by an MSAA hit on the frame requests
        // that content. The hit itself is never a target or an action.
        internal static void RequestDocument(Window frame, UiaElement root, Request r, double until,
                                             bool refreshDetached = false)
        {
            if (root == null || Wire.Now >= until || !Native.BackgroundDocumentSource(frame.Handle) ||
                Native.IsIconic(frame.Handle)) return;
            r.Check();
            try
            {
                var condition = UiaClient.Current.CreatePropertyCondition(
                    AutomationElement.ControlTypeProperty.Id, ControlType.Document.Id);
                Func<bool> present = () => {
                    var doc = UiaClient.Wrap(root.Native.FindFirst((UIA.TreeScope)4, condition));
                    return doc != null && doc.Native.CurrentIsOffscreen == 0 && UiaClient.FirstChild(doc) != null;
                };
                // A detached provider can keep its old, nonempty document
                // indefinitely even after the DOM has changed. Ask it for a
                // new accessibility frame only on a read. Input preparation
                // must not evict an editor's current hit.
                bool populated = present();
                if (populated && (!refreshDetached || Wire.Now + 80 >= until ||
                                  !Native.DetachedDocumentFrame(frame.Handle))) return;
                Native.RECT box;
                if (!Native.GetClientRect(frame.Handle, out box) || box.Right <= box.Left || box.Bottom <= box.Top)
                    return;
                var center = new Native.POINT { X = (box.Left + box.Right) / 2, Y = (box.Top + box.Bottom) / 2 };
                if (!Native.ClientToScreen(frame.Handle, ref center)) return;
                frame.Validate();
                var client = Client(frame.Handle);
                if (client == null) return;
                // The first call can fail to marshal its reply and still
                // cause the provider to populate the document asynchronously.
                try { client.accHitTest(center.X, center.Y); }
                catch (COMException) { }
                catch (InvalidCastException) { }
                if (populated)
                {
                    // The synchronous hit can be cached. Give the provider a
                    // bounded opportunity to publish its asynchronous update.
                    if (Wire.Now + 40 < until) r.Wait(40);
                    r.Check();
                    frame.Validate();
                    return;
                }
                double end = Math.Min(until, Wire.Now + 200);
                for (int delay = 8; Wire.Now + delay < end; delay = Math.Min(delay * 2, 40))
                {
                    r.Wait(delay);
                    if (present()) break;
                }
            }
            catch (COMException) { }
            catch (ElementNotAvailableException) { }
            // An unavailable document cannot invalidate the frame's
            // other observation or interaction mechanisms.
            r.Check();
            frame.Validate();
        }

        // Opening a WinForms menu can change the *provider* of a virtual
        // item. The popup proxy has a RuntimeId and Invoke, but can omit
        // GetIAccessible. Retain the UIA identity and walk from the same
        // menu bar's MSAA client. Each level must name one visible peer.
        static UIA.IAccessible MenuChild(UiaElement element, Request r, out bool managed)
        {
            managed = false;
            var path = new Stack<UiaElement>();
            while (element != null && element.Native.CurrentControlType == ControlType.MenuItem.Id)
            {
                r.Check();
                if (path.Count == 128) return null;
                path.Push(element);
                element = UiaClient.Parent(element);
            }
            if (element == null || element.Native.CurrentControlType != ControlType.MenuBar.Id ||
                element.Native.CurrentFrameworkId != "WinForm") return null;
            // The WinForms proxy keeps Invoke available on hidden
            // commands. It can execute a dismissed item and activate the
            // owner, so it cannot substitute for this visible command.
            managed = true;
            var handle = element.Native.CurrentNativeWindowHandle;
            if (handle == IntPtr.Zero) return null;
            var bar = Client(handle);
            if (bar == null || !Equals(bar.get_accRole(Self), 2)) return null; // ROLE_SYSTEM_MENUBAR
            foreach (var level in path)
            {
                var bounds = level.Native.CurrentBoundingRectangle;
                if (bounds.right <= bounds.left || bounds.bottom <= bounds.top) return null;
                var label = level.Native.CurrentName;
                UIA.IAccessible match = null;
                int count = bar.accChildCount;
                for (int i = 1; i <= count; i++)
                {
                    r.Check();
                    var child = bar.get_accChild(i) as UIA.IAccessible;
                    if (child == null || !Equals(child.get_accRole(Self), MenuItem) ||
                        child.get_accName(Self) != label) continue;
                    int x, y, w, h;
                    child.accLocation(out x, out y, out w, out h, Self);
                    if (x != bounds.left || y != bounds.top || x + w != bounds.right || y + h != bounds.bottom) continue;
                    if (match != null) return null;
                    match = child;
                }
                if (match == null) return null;
                bar = match;
            }
            return bar;
        }

        internal static NativeAccessibleReference Menu(UiaElement element, Request r, out bool managed)
        {
            managed = element.Accessible != null;
            if (managed) return element.Accessible;
            var client = Peer(element, MenuItem) ?? MenuChild(element, r, out managed);
            return client == null ? null : new NativeAccessibleReference(client);
        }

        internal static string Identity(UiaElement element)
        {
            var client = Current(element);
            if (client == null) return "";
            if (element.Accessible == null) element.Accessible = new NativeAccessibleReference(client);
            return ReferenceEquals(element.Accessible.item, client) ? element.Accessible.Id : "";
        }

        [DllImport("oleacc.dll")]
        static extern int WindowFromAccessibleObject([MarshalAs(UnmanagedType.Interface)] UIA.IAccessible item,
                                                     out IntPtr hwnd);
        [DllImport("user32.dll")]
        static extern bool EnumThreadWindows(uint thread, Native.EnumProc callback, IntPtr context);

        internal readonly bool IsCell;

        // UIA may publish the live editor under the grid's editing panel.
        // The cell's own MSAA child identifies its actual text control.
        // Neither a matching rectangle nor the grid's last selection binds it.
        internal UIA.IAccessible CellEditor(UiaElement element)
        {
            if (!IsCell || !ReferenceEquals(item, Current(element)) || item.accChildCount != 1) return null;
            var child = item.get_accChild(1) as UIA.IAccessible;
            return child != null && Equals(child.get_accRole(Self), Text) ? child : null;
        }

        // A grid can keep the same editor HWND when it advances to a
        // different cell. Only a current, childless cell and a live editor
        // inside that grid establish the conflict. A failed query does not.
        internal bool OtherCellEditor(UiaElement element, IntPtr receiver)
        {
            IntPtr grid;
            return receiver != IntPtr.Zero && IsCell && ReferenceEquals(item, Current(element)) &&
                item.accChildCount == 0 && WindowFromAccessibleObject(item, out grid) == 0 &&
                grid != IntPtr.Zero && grid != receiver && Native.Inside(grid, receiver);
        }

        internal bool OwnsEditor(UiaElement element, IntPtr receiver)
        {
            var editor = CellEditor(element);
            IntPtr edit, grid;
            if (editor == null || receiver == IntPtr.Zero ||
                WindowFromAccessibleObject(editor, out edit) != 0 ||
                WindowFromAccessibleObject(item, out grid) != 0 || grid == IntPtr.Zero ||
                grid == receiver || !Native.Inside(grid, receiver)) return false;
            if (edit == receiver) return true;

            // The cell can own a virtual text child hosted by the grid and
            // the focused, native edit can expose a separate MSAA peer.
            // Correlate both in MSAA coordinates (UIA may use physical pixels).
            if (edit != grid || (Convert.ToInt32(item.get_accState(Self)) & 4) == 0) return false;
            var focused = UiaElement.FromHandle(receiver);
            var peer = focused == null ? null : Peer(focused, Text);
            if (peer == null || WindowFromAccessibleObject(peer, out edit) != 0 || edit != receiver ||
                editor.get_accName(Self) != peer.get_accName(Self)) return false;
            int x, y, w, h, left, top, width, height;
            editor.accLocation(out x, out y, out w, out h, Self);
            peer.accLocation(out left, out top, out width, out height, Self);
            return width > 0 && height > 0 && x == left && y == top && w == width && h == height;
        }

        // A nested popup can extend beyond the menu bar. The UIA legacy
        // proxy still clips IsOffscreen to that bar. Check the actual menu
        // surface on the same UI thread, independent of the desktop hit.
        static bool Shown(UiaElement element, UIA.IAccessible accessible)
        {
            // A collapsed child can report IsOffscreen=false before it
            // has a menu surface. Both UIA and MSAA then have zero area.
            var rect = element.Native.CurrentBoundingRectangle;
            if (rect.right <= rect.left || rect.bottom <= rect.top) return false;
            if (element.Native.CurrentIsOffscreen == 0) return true;
            if (accessible == null) return false;
            var parent = UiaClient.Parent(element);
            if (parent == null || parent.Native.CurrentControlType != ControlType.MenuItem.Id) return false;
            IntPtr bar;
            if (WindowFromAccessibleObject(accessible, out bar) != 0 || bar == IntPtr.Zero) return false;
            uint pid;
            uint thread = Native.GetWindowThreadProcessId(bar, out pid);
            if (thread == 0) return false;
            var candidates = new List<IntPtr>();
            EnumThreadWindows(thread, (hwnd, unused) => {
                Native.RECT box;
                if (Native.IsWindowVisible(hwnd) && Native.GetWindowRect(hwnd, out box) &&
                    box.Box.Contains((rect.left + rect.right) / 2, (rect.top + rect.bottom) / 2))
                    candidates.Add(hwnd);
                return true;
            }, IntPtr.Zero);
            int menus = 0;
            foreach (var hwnd in candidates)
            {
                var popup = UiaElement.FromHandle(hwnd);
                if (popup != null && popup.Native.CurrentControlType == ControlType.Menu.Id &&
                    Native.IsWindowVisible(hwnd) && Native.PID(hwnd) == pid) menus++;
            }
            return menus == 1;
        }

        // A dismissed submenu can leave a live automation peer. Offscreen
        // alone is not evidence: a real popup can extend beyond its menu bar.
        // Consult both providers only after action discovery returned empty.
        internal bool NoMenuSurface(UiaElement element)
        {
            if (!ReferenceEquals(item, Current(element)) || element.Native.CurrentIsOffscreen == 0) return false;
            var bounds = element.Native.CurrentBoundingRectangle;
            if (bounds.left != bounds.right || bounds.top != bounds.bottom) return false;
            var parent = item.accParent as UIA.IAccessible;
            if (parent == null || !Equals(parent.get_accRole(Self), MenuItem)) return false;
            int left, top, width, height;
            item.accLocation(out left, out top, out width, out height, Self);
            if (width != 0 || height != 0) return false;
            parent.accLocation(out left, out top, out width, out height, Self);
            return width == 0 && height == 0;
        }

        // The UIA Invoke proxy can focus the menu before invoking it. Only
        // offer the underlying default action on a visible, live menu peer.
        // A command and a collapsed submenu are distinct capabilities.
        internal string ActionName(UiaElement element, out bool expanded)
        {
            expanded = false;
            if (!Equals(item.get_accRole(Self), MenuItem) || element.Accessible != null && !ReferenceEquals(item, Current(element)) ||
                !Shown(element, item) ||
                String.IsNullOrWhiteSpace(item.get_accDefaultAction(Self))) return null;
            if (item.accChildCount == 0) return NativeClickAction.LegacyDefault;
            var child = UiaClient.FirstChild(element);
            if (child == null || child.Native.CurrentControlType != ControlType.MenuItem.Id) return null;
            expanded = Shown(child, Current(child));
            // The legacy action is a toggle. Record the open state separately
            // so an explicit click is never advertised as an idempotent open.
            return expanded ? null : NativeClickAction.OpenSubmenu;
        }

        internal Action Resolve(UiaElement element, string expected, Request r)
        {
            bool expanded;
            if (ActionName(element, out expanded) != expected)
                throw new Failure("input_unavailable", "the original menu item or submenu state changed");
            r.Check();
            return () => item.accDoDefaultAction(Self);
        }
    }
}
