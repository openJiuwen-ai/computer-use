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
        [DllImport("user32.dll")] static extern IntPtr GetSystemMenu(IntPtr h, bool revert);
        [DllImport("user32.dll")] internal static extern int GetMenuItemCount(IntPtr menu);
        [DllImport("user32.dll")] static extern bool GetMenuBarInfo(IntPtr h, int kind, int item, ref Bar result);
        [DllImport("user32.dll")] static extern int MenuItemFromPoint(IntPtr h, IntPtr menu, Native.POINT p);
        [DllImport("user32.dll", EntryPoint = "GetMenuItemInfoW")]
        static extern bool Read(IntPtr menu, int index, bool byPosition, ref Item result);

        internal readonly IntPtr Site, Menu, Sub;
        internal readonly int Index;
        internal readonly bool Top;
        internal readonly bool Disabled;
        readonly uint command;
        readonly Native.RECT bounds;
        internal bool Opens { get { return Sub != IntPtr.Zero; } }

        NativeMenuItem(IntPtr site, bool top, IntPtr menu, int index, Native.RECT bounds, Item item)
        {
            Site = site; Top = top; Menu = menu; Index = index; Sub = item.Sub;
            this.bounds = bounds; command = item.Id;
            Disabled = (item.State & 3) != 0;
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
            var pt = new Native.POINT { X = bounds.Left + (bounds.Right - bounds.Left) / 2,
                                        Y = bounds.Top + (bounds.Bottom - bounds.Top) / 2 };
            var item = At(site, top, pt);
            return item != null && item.bounds.Equals(bounds) ? item : null;
        }

        internal static NativeMenuItem At(IntPtr site, bool top, Native.POINT pt)
        {
            var menu = top ? GetMenu(site) : PopupMenu(site);
            if (menu == IntPtr.Zero) return null;
            int i = MenuItemFromPoint(top ? site : IntPtr.Zero, menu, pt);
            Bar bar;
            var item = new Item { Size = Marshal.SizeOf(typeof(Item)), Mask = 1 | 2 | 4 | 0x100 };
            if (i < 0 || !Query(site, top, i, out bar) || bar.Menu != menu ||
                pt.X < bar.Bounds.Left || pt.X >= bar.Bounds.Right || pt.Y < bar.Bounds.Top || pt.Y >= bar.Bounds.Bottom ||
                !Read(menu, i, true, ref item) || (item.Type & 0x800) != 0) return null;
            return new NativeMenuItem(site, top, menu, i, bar.Bounds, item);
        }

        // Inspect the window menu without opening it. Read only declared
        // string commands and keep the HMENU plus position, not just an ID.
        static NativeMenuItem FindPaste(IntPtr site, IntPtr root, Request request)
        {
            if (root == IntPtr.Zero) return null;
            var menus = new Queue<IntPtr>();
            var seen = new HashSet<IntPtr>();
            var ids = new HashSet<uint>();
            var duplicate = new HashSet<uint>();
            menus.Enqueue(root);
            NativeMenuItem found = null;
            const int capacity = 128;
            IntPtr buffer = Marshal.AllocHGlobal(capacity * 2);
            try
            {
                int remaining = 256;
                while (menus.Count > 0)
                {
                    var menu = menus.Dequeue();
                    if (!seen.Add(menu)) return null;
                    int count = GetMenuItemCount(menu);
                    if (count < 0 || count > remaining) return null;
                    remaining -= count;
                    for (int i = 0; i < count; i++)
                    {
                        request.Check();
                        var item = new Item { Size = Marshal.SizeOf(typeof(Item)), Mask = 1 | 2 | 4 | 0x40 | 0x100,
                                              Text = buffer, Count = capacity };
                        if (!Read(menu, i, true, ref item)) return null;
                        if (item.Sub != IntPtr.Zero)
                        {
                            if ((item.State & 3) == 0) menus.Enqueue(item.Sub);
                            continue;
                        }
                        if (!ids.Add(item.Id)) duplicate.Add(item.Id);
                        // Leave standard system actions, owner-drawn and
                        // disabled entries to their normal input paths.
                        if (item.Id == 0 || item.Id > UInt16.MaxValue || item.Id >= 0xf000 && item.Id < 0xf200 ||
                            (item.Type & (0x800 | 0x100 | 4)) != 0 || (item.State & 3) != 0 ||
                            item.Count == 0 || item.Count >= capacity - 1 ||
                            !NativePasteCommand.Matches(Marshal.PtrToStringUni(buffer, (int)item.Count))) continue;
                        if (found != null) return null;
                        found = new NativeMenuItem(site, false, menu, i, new Native.RECT(), item);
                    }
                }
            }
            finally { Marshal.FreeHGlobal(buffer); }
            return found != null && !duplicate.Contains(found.command) ? found : null;
        }

        internal static NativePasteCommand SystemPaste(IntPtr site, Request request)
        {
            var root = GetSystemMenu(site, false);
            var item = FindPaste(site, root, request);
            if (item == null) return null;
            return new NativePasteCommand((int)item.command, () =>
                GetSystemMenu(site, false) == root && item.SameCommand(FindPaste(site, root, request)));
        }

        internal bool SameCommand(NativeMenuItem other)
        {
            return other != null && Site == other.Site && Menu == other.Menu && Index == other.Index &&
                   Sub == other.Sub && command == other.command && Top == other.Top;
        }

        internal IntPtr Popup
        {
            get
            {
                Bar bar;
                return Query(Site, Top, Index, out bar) && bar.Menu == Menu ? bar.Popup : IntPtr.Zero;
            }
        }

        internal int Highlight() { return Highlight(Menu); }

        // The application can expand a submenu in response to a directed
        // key without a separate openMenu call. USER reports its own popup
        // for the highlighted item of this particular menu.
        internal static IntPtr OpenChild(IntPtr site, IntPtr menu)
        {
            int index = Highlight(menu);
            Bar info;
            return index >= 0 && Query(site, false, index, out info) && info.Menu == menu
                ? info.Popup : IntPtr.Zero;
        }

        static int Highlight(IntPtr menu)
        {
            int count = GetMenuItemCount(menu);
            var item = new Item { Size = Marshal.SizeOf(typeof(Item)), Mask = 1 };
            for (int i = 0; i < count; i++)
            {
                if (!Read(menu, i, true, ref item)) break;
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
