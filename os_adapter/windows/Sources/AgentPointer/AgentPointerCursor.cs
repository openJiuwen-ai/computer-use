// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;

namespace ComputerUse.Windows
{
    internal sealed class AgentPointerCursor : IDisposable
    {
        [StructLayout(LayoutKind.Sequential)]
        struct Info
        {
            internal int Size, Flags;
            internal IntPtr Cursor;
            internal Point Position;
        }

        [DllImport("user32.dll")]
        static extern bool GetCursorInfo(ref Info info);
        [DllImport("user32.dll", EntryPoint = "LoadCursorW")]
        static extern IntPtr LoadCursor(IntPtr instance, IntPtr id);

        readonly AgentPointerRoles rules = AgentPointerRoles.Load();
        readonly Dictionary<string, Bitmap> images = new Dictionary<string, Bitmap>();
        readonly Dictionary<IntPtr, string> names = new Dictionary<IntPtr, string>();

        internal static Point? Position()
        {
            var cursor = new Info { Size = Marshal.SizeOf(typeof(Info)) };
            if (GetCursorInfo(ref cursor)) return cursor.Position;
            return null;
        }

        internal string SystemRole(PointF point)
        {
            var cursor = new Info { Size = Marshal.SizeOf(typeof(Info)) };
            if (!GetCursorInfo(ref cursor) || cursor.Flags != 1 || cursor.Position != Point.Round(point))
                return null;
            if (names.Count == 0)
            {
                // Shared IDC_* handles, never installed or destroyed by this process.
                foreach (var entry in new Dictionary<int, string> {
                    {32513, "text"}, {32514, "wait"}, {32515, "crosshair"},
                    {32642, "nwse-resize"}, {32643, "nesw-resize"}, {32644, "ew-resize"},
                    {32645, "ns-resize"}, {32646, "move"}, {32648, "not-allowed"},
                    {32649, "link"}, {32650, "progress"}, {32651, "help"},
                    {32671, "pin"}, {32672, "person"}
                })
                {
                    var handle = LoadCursor(IntPtr.Zero, new IntPtr(entry.Key));
                    if (handle != IntPtr.Zero) names[handle] = entry.Value;
                }
            }
            string value;
            return names.TryGetValue(cursor.Cursor, out value) ? value : null;
        }

        internal static string Resolve(string role, string system, bool held, bool drag, bool gesture,
                                       bool drop, double activeFor)
        {
            if (drop) return "drop";
            if (drag)
            {
                if (system == "not-allowed") return "no-drop";
                return system == "move" ? system : null;
            }
            if (gesture || held) return null;
            if (activeFor >= 1.8) return "wait";
            if (activeFor >= .65) return "progress";
            if (role == "text" || role == "copy" || role == "help" || role == "context-menu"
                || role == "zoom-in" || role == "zoom-out") return role;
            return system ?? role;
        }

        internal bool Draw(Graphics graphics, string name, double now, bool reduced)
        {
            int[] tip;
            if (name == null || rules.glyphs == null || !rules.glyphs.TryGetValue(name, out tip) || tip.Length != 2)
                return false;
            Bitmap image;
            if (!images.TryGetValue(name, out image))
            {
                try
                {
                    using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream(
                        "AgentPointer." + name + ".png"))
                    using (var source = Image.FromStream(stream))
                        image = new Bitmap(source);
                }
                catch (Exception) { image = null; }
                images[name] = image;
            }
            if (image == null) return false;
            var size = AgentPointerAssets.Size;
            if (name == "wait" && !reduced) graphics.RotateTransform((float)(now * 300 % 360));
            graphics.DrawImage(image, -tip[0] * size.Width / 56, -tip[1] * size.Height / 56, size.Width, size.Height);
            return true;
        }

        public void Dispose()
        {
            foreach (var image in images.Values) if (image != null) image.Dispose();
        }
    }
}
