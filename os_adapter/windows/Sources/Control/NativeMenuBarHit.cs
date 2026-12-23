// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Runtime.InteropServices;
using System.Windows.Automation;

namespace ComputerUse.Windows
{
    // For a native non-client menu, UIA tree traversal and ElementFromPoint
    // can use different proxies. Only the physical hit on this HWND's own
    // menu bar can reconcile them. Never rebind either observed element.
    internal static class NativeMenuBarHit
    {
        // A XAML menu header can expose its template button in the raw
        // view. Invoke on that decoration returns without opening the menu.
        // Do not redirect independent children, arrow buttons or USER menus.
        internal static Action ContentExpansion(UiaElement button, string label, Request r)
        {
            r.Check();
            if (button.Accessible != null || String.IsNullOrEmpty(label) || button.Native.CurrentFrameworkId != "XAML" ||
                button.Native.CurrentIsControlElement != 0 || button.Native.CurrentIsKeyboardFocusable != 0 ||
                button.Native.CurrentNativeWindowHandle != IntPtr.Zero)
                return null;
            var owner = UiaClient.Parent(button);
            if (owner == null || owner.Native.CurrentControlType != ControlType.MenuItem.Id ||
                owner.Native.CurrentFrameworkId != "XAML" || owner.Native.CurrentIsEnabled == 0 ||
                owner.Native.CurrentName != label) return null;
            var bounds = button.Native.CurrentBoundingRectangle;
            if (bounds.right <= bounds.left || bounds.bottom <= bounds.top ||
                !bounds.Equals(owner.Native.CurrentBoundingRectangle)) return null;
            var bar = UiaClient.Parent(owner);
            if (bar == null || bar.Native.CurrentControlType != ControlType.MenuBar.Id) return null;
            object raw;
            if (!owner.TryGetCurrentPattern(ExpandCollapsePattern.Pattern, out raw)) return null;
            var expand = (NativeUIA.IUIAutomationExpandCollapsePattern)raw;
            r.Check();
            if ((ExpandCollapseState)expand.CurrentExpandCollapseState != ExpandCollapseState.Collapsed) return null;
            return () => expand.Expand();
        }

        internal const string Unavailable =
            "The native menu proxy can use desktop keys. No menu input was sent. A global click requires an explicit Computer call.";

        [DllImport("user32.dll")] static extern IntPtr GetMenu(IntPtr window);
        [DllImport("user32.dll")] static extern int MenuItemFromPoint(IntPtr window, IntPtr menu, Native.POINT point);
        [DllImport("user32.dll")]
        static extern bool GetMenuItemRect(IntPtr window, IntPtr menu, uint index, out Native.RECT bounds);

        static bool Matches(UiaElement item, IntPtr window, Native.RECT bounds, Request r)
        {
            r.Check();
            if (item == null || item.Native.CurrentControlType != ControlType.MenuItem.Id) return false;
            var rect = item.Native.CurrentBoundingRectangle;
            if (rect.left != bounds.Left || rect.top != bounds.Top ||
                rect.right != bounds.Right || rect.bottom != bounds.Bottom) return false;
            var bar = UiaClient.Parent(item);
            if (bar == null || bar.Native.CurrentControlType != ControlType.MenuBar.Id) return false;
            var root = UiaClient.Parent(bar);
            return root != null && root.Native.CurrentNativeWindowHandle == window;
        }

        // WindowsMenu's client-side proxy can focus the owner, enter menu
        // mode and send desktop keys for Expand, Invoke or SetFocus. This is
        // specific to USER32 menus. A MenuItem role alone says none of that.
        internal static bool UsesDesktopKeys(IntPtr window, UiaElement item, Request r)
        {
            // USER popups can be exposed inline under the original root.
            // Their UIA parent has the popup HWND even when the binding
            // still names the frame. Never dispatch the desktop key proxy.
            if (item != null && item.Native.CurrentControlType == ControlType.MenuItem.Id)
            {
                r.Check();
                var parent = UiaClient.Parent(item);
                if (parent != null && parent.Native.CurrentControlType == ControlType.Menu.Id &&
                    Native.Class(parent.Native.CurrentNativeWindowHandle) == "#32768") return true;
            }
            var menu = GetMenu(window);
            bool popup = menu == IntPtr.Zero && Native.Class(window) == "#32768";
            if (menu == IntPtr.Zero && !popup) return false;
            for (int depth = 0; depth < 128 && item != null; depth++)
            {
                r.Check();
                if (item.Native.CurrentControlType != ControlType.MenuItem.Id) return false;
                if (popup) return true;
                var rect = item.Native.CurrentBoundingRectangle;
                if (rect.right > rect.left && rect.bottom > rect.top)
                {
                    var screen = new Native.POINT { X = rect.left + (rect.right - rect.left) / 2,
                                                    Y = rect.top + (rect.bottom - rect.top) / 2 };
                    var index = MenuItemFromPoint(window, menu, screen);
                    Native.RECT bounds;
                    if (index >= 0 && GetMenuItemRect(window, menu, (uint)index, out bounds) &&
                        Matches(item, window, bounds, r)) return true;
                }
                item = UiaClient.Parent(item);
            }
            return false;
        }

        internal static bool SameItem(NativeNodeRecord node, UiaElement hit, NativePointerPoint point, Request r)
        {
            var window = node.Window.Native.Handle;
            var menu = GetMenu(window);
            if (menu == IntPtr.Zero) return false;
            var screen = new Native.POINT { X = point.X, Y = point.Y };
            int index = MenuItemFromPoint(window, menu, screen);
            Native.RECT bounds;
            if (index < 0 || !GetMenuItemRect(window, menu, (uint)index, out bounds)) return false;
            try
            {
                if (!Matches(node.Element, window, bounds, r) || !Matches(hit, window, bounds, r)) return false;
                r.Check();
                return GetMenu(window) == menu && MenuItemFromPoint(window, menu, screen) == index;
            }
            // An unavailable proxy cannot erase the original conflicting hit.
            catch (ElementNotAvailableException) { r.Check(); return false; }
            catch (COMException) { r.Check(); return false; }
        }
    }
}
