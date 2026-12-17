// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

namespace ComputerUse.Windows
{
    // A real USER menu, addressed by its live owning window, HMENU and
    // position. Command IDs can repeat, and a window can replace a menu
    // while it is open. A title or UIA role never establishes identity.
    internal sealed class NativeMenuItem
    {
        [StructLayout(LayoutKind.Sequential)]
        struct Bar
        {
            internal int Size;
            internal Native.RECT Bounds;
            internal IntPtr Menu, Popup;
            internal uint Flags;
        }
        [StructLayout(LayoutKind.Sequential)]
        struct Item
        {
            internal int Size;
            internal uint Mask, Type, State, Id;
            internal IntPtr Sub, Checked, Unchecked, Data, Text;
            internal uint Count;
            internal IntPtr Bitmap;
        }

        [DllImport("user32.dll")] internal static extern IntPtr GetMenu(IntPtr h);
        [DllImport("user32.dll")] internal static extern int GetMenuItemCount(IntPtr menu);
        [DllImport("user32.dll")] static extern bool GetMenuBarInfo(IntPtr h, int kind, int item, ref Bar result);
        [DllImport("user32.dll")] static extern int MenuItemFromPoint(IntPtr h, IntPtr menu, Native.POINT p);
        [DllImport("user32.dll", EntryPoint = "GetMenuItemInfoW")]
        static extern bool Read(IntPtr menu, int index, bool byPosition, ref Item result);

        internal readonly IntPtr Site, Menu, Sub;
        internal readonly int Index;
        internal readonly bool Top;
        readonly uint command;
        readonly Native.RECT bounds;
        internal bool Opens { get { return Sub != IntPtr.Zero; } }

        NativeMenuItem(IntPtr site, bool top, IntPtr menu, int index, Native.RECT bounds, Item item)
        {
            Site = site; Top = top; Menu = menu; Index = index; Sub = item.Sub;
            this.bounds = bounds; command = item.Id;
        }

        static bool Query(IntPtr site, bool top, int index, out Bar result)
        {
            result = new Bar { Size = Marshal.SizeOf(typeof(Bar)) };
            // Zero queries the container. Items are one-based here only.
            return GetMenuBarInfo(site, top ? -3 : -4, index + 1, ref result) && result.Menu != IntPtr.Zero;
        }

        internal static IntPtr PopupMenu(IntPtr site)
        {
            Bar value;
            return Query(site, false, -1, out value) ? value.Menu : IntPtr.Zero;
        }

        internal static NativeMenuItem Find(IntPtr site, bool top, Native.RECT bounds)
        {
            if (site == IntPtr.Zero || !Native.IsWindowVisible(site) || bounds.Left >= bounds.Right ||
                bounds.Top >= bounds.Bottom) return null;
            var menu = top ? GetMenu(site) : PopupMenu(site);
            if (menu == IntPtr.Zero) return null;
            var pt = new Native.POINT { X = bounds.Left + (bounds.Right - bounds.Left) / 2,
                                        Y = bounds.Top + (bounds.Bottom - bounds.Top) / 2 };
            int i = MenuItemFromPoint(top ? site : IntPtr.Zero, menu, pt);
            Bar bar;
            var item = new Item { Size = Marshal.SizeOf(typeof(Item)), Mask = 1 | 2 | 4 | 0x100 };
            if (i < 0 || !Query(site, top, i, out bar) || bar.Menu != menu || !bar.Bounds.Equals(bounds) ||
                !Read(menu, i, true, ref item) || (item.Type & 0x800) != 0 || (item.State & 3) != 0) return null;
            return new NativeMenuItem(site, top, menu, i, bounds, item);
        }

        internal IntPtr Popup
        {
            get
            {
                Bar bar;
                return Query(Site, Top, Index, out bar) && bar.Menu == Menu ? bar.Popup : IntPtr.Zero;
            }
        }

        internal int Highlight()
        {
            int count = GetMenuItemCount(Menu);
            var item = new Item { Size = Marshal.SizeOf(typeof(Item)), Mask = 1 };
            for (int i = 0; i < count; i++)
            {
                if (!Read(Menu, i, true, ref item)) break;
                if ((item.State & 0x80) != 0) return i; // MFS_HILITE
            }
            return -1;
        }

        internal Dictionary<string, object> Command()
        {
            return Wire.Obj("op", "menuItem", "site", Site.ToInt64().ToString(), "bar", Top,
                            "menu", Menu.ToInt64().ToString(), "at", Index, "sub", Sub.ToInt64().ToString(),
                            "command", (long)command, "left", bounds.Left, "top", bounds.Top,
                            "right", bounds.Right, "bottom", bounds.Bottom);
        }

        internal static NativeMenuItem Bind(Dictionary<string, object> data)
        {
            Wire.Keys(data, "op,id,site,bar,menu,at,sub,command,left,top,right,bottom");
            var site = new IntPtr(Int64.Parse(Wire.Str(data, "site")));
            var bounds = new Native.RECT {
                Left = Convert.ToInt32(data["left"]), Top = Convert.ToInt32(data["top"]),
                Right = Convert.ToInt32(data["right"]), Bottom = Convert.ToInt32(data["bottom"])
            };
            var item = Find(site, Wire.Bool(data, "bar"), bounds);
            if (item == null || item.Menu.ToInt64().ToString() != Wire.Str(data, "menu") ||
                item.Index != Convert.ToInt32(data["at"]) || item.Sub.ToInt64().ToString() != Wire.Str(data, "sub") ||
                item.command != Convert.ToUInt32(data["command"]))
                throw new Failure("stale_target", "the native menu item changed; no command repeated");
            return item;
        }
    }
}
