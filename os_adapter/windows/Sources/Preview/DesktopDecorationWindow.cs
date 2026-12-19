// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace ComputerUse.Windows
{
    // A disabled, nonactivating, click-through decoration. Only this HWND is
    // excluded from discovery, never the driver's other windows or its PID.
    internal sealed class DesktopDecorationWindow : NativeWindow, IDisposable
    {
        internal const string PointerTitle = "ComputerUse.AgentPointer.v1";
        internal const string BannerTitle = "ComputerUse.ActivityBanner.v1";
        const string Property = "ComputerUse.AgentPointer.decoration.v1";
        static readonly IntPtr magic = new IntPtr(0x435541);
        static readonly string executable = Path.GetFullPath(Assembly.GetExecutingAssembly().Location);
        const string Renderer = "ComputerUse.AgentPointer.renderer.v1";
        readonly IntPtr surface, renderer;
        readonly bool captureExcluded;
        internal bool CaptureExcluded { get { return captureExcluded; } }
        bool visible;
        volatile bool stopped;
        internal DesktopDecorationWindow(string title)
        {
            CreateHandle(new CreateParams { Caption = title, Style = unchecked((int)0x88000000), ExStyle = 0x080800a0, Width = 1, Height = 1 }); // POPUP|DISABLED; NOACTIVATE|LAYERED|TRANSPARENT|TOOLWINDOW
            surface = Handle;
            SetProp(Handle, Property, magic);
            // WDA_EXCLUDEFROMCAPTURE. No capture request waits for any decoration HWND.
            uint affinity;
            captureExcluded = SetWindowDisplayAffinity(Handle, 0x11)
                && GetWindowDisplayAffinity(Handle, out affinity) && affinity == 0x11;
        }

        internal bool BindRenderer(int pid)
        {
            return SetProp(Handle, Renderer, new IntPtr(pid));
        }

        // Only the designated child may draw into a borrowed pointer surface.
        // Ownership, message dispatch and destruction stay on the UI host.
        internal DesktopDecorationWindow(IntPtr handle)
        {
            surface = handle;
            renderer = new IntPtr(Process.GetCurrentProcess().Id);
            uint affinity;
            captureExcluded = Attached && IsDecoration(handle) && Native.Title(handle) == PointerTitle
                && GetWindowDisplayAffinity(handle, out affinity) && affinity == 0x11;
        }

        bool Attached { get { return renderer == IntPtr.Zero || GetProp(surface, Renderer) == renderer; } }

        internal static bool IsDecoration(IntPtr handle)
        {
            try
            {
                if (GetProp(handle, Property) != magic)
                    return false;
                var title = Native.Title(handle);
                if (title != PointerTitle && title != BannerTitle)
                    return false;
                using (var process = Process.GetProcessById((int)Native.PID(handle)))
                    return String.Equals(Path.GetFullPath(process.MainModule.FileName), executable, StringComparison.OrdinalIgnoreCase);
            }
            catch
            {
                return false;
            }
        }

        protected override void WndProc(ref Message message)
        {
            if (message.Msg == 0x21)
            {
                message.Result = new IntPtr(3);
                return;
            } // MA_NOACTIVATE

            if (message.Msg == 0x84)
            {
                message.Result = new IntPtr(-1);
                return;
            } // HTTRANSPARENT

            if (message.Msg == 0x3d)
            {
                message.Result = IntPtr.Zero;
                return;
            } // No accessibility provider.

            base.WndProc(ref message);
        }

        internal void Hide()
        {
            if (visible && Attached)
                Native.ShowWindow(surface, 0);
            visible = false;
        }

        internal bool Present(Bitmap bitmap, Point position, byte opacity, IntPtr target)
        {
            if (stopped || !Attached)
            {
                Hide();
                return false;
            }

            IntPtr screen = GetDC(IntPtr.Zero), dc = IntPtr.Zero, image = IntPtr.Zero, previous = IntPtr.Zero;
            try
            {
                dc = CreateCompatibleDC(screen);
                image = bitmap.GetHbitmap(Color.FromArgb(0));
                previous = SelectObject(dc, image);
                var destination = new Native.POINT
                {
                    X = position.X,
                    Y = position.Y
                };
                var size = new SIZE
                {
                    Width = bitmap.Width,
                    Height = bitmap.Height
                };
                var origin = new Native.POINT();
                var blend = new BLEND
                {
                    Alpha = opacity,
                    Format = 1
                };
                if (!UpdateLayeredWindow(surface, screen, ref destination, ref size, dc, ref origin, 0, ref blend, 2))
                {
                    Hide();
                    return false;
                }

                if (target == IntPtr.Zero)
                    SetWindowPos(surface, new IntPtr(-1), 0, 0, 0, 0, 0x13); // Desktop decoration, no activation.
                else
                {
                    bool topmost = (GetWindowLongPtr(target, -20).ToInt64() & 8) != 0;
                    bool ownTopmost = (GetWindowLongPtr(surface, -20).ToInt64() & 8) != 0;
                    if (topmost != ownTopmost)
                        SetWindowPos(surface, new IntPtr(topmost ? -1 : -2), 0, 0, 0, 0, 0x13);
                    IntPtr above = Native.GetWindow(target, 3);
                    if (above != surface)
                    {
                        var seen = new HashSet<IntPtr>();
                        while (above != IntPtr.Zero && IsDecoration(above) && seen.Add(above))
                            above = Native.GetWindow(above, 3);
                        SetWindowPos(surface, above == IntPtr.Zero && topmost ? new IntPtr(-1) : above, 0, 0, 0, 0, 0x13);
                    }
                }

                if (stopped || !Attached)
                {
                    Hide();
                    return false;
                }

                if (!visible)
                    Native.ShowWindow(surface, 4); // SW_SHOWNOACTIVATE, never Form.Show/Activate.
                visible = true;
                return true;
            }
            finally
            {
                if (previous != IntPtr.Zero)
                    SelectObject(dc, previous);
                if (image != IntPtr.Zero)
                    DeleteObject(image);
                if (dc != IntPtr.Zero)
                    DeleteDC(dc);
                if (screen != IntPtr.Zero)
                    ReleaseDC(IntPtr.Zero, screen);
            }
        }

        internal static float Scale(PointF point)
        {
            try
            {
                uint x, y;
                if (GetDpiForMonitor(MonitorFromPoint(new Native.POINT { X = (int)point.X, Y = (int)point.Y }, 2), 0, out x, out y) == 0 && x >= 48 && x <= 768)
                    return x / 96f;
            }
            catch (EntryPointNotFoundException)
            {
            }

            return 1;
        }

        internal static bool ReducedMotion()
        {
            bool animate;
            return SystemParametersInfo(0x1042, 0, out animate, 0) && !animate;
        }

        internal void Shutdown()
        {
            stopped = true;
            if (Handle != IntPtr.Zero)
                Native.ShowWindow(Handle, 0);
            visible = false;
        }

        public void Dispose()
        {
            Shutdown();
            if (Handle != IntPtr.Zero)
            {
                RemoveProp(Handle, Renderer);
                RemoveProp(Handle, Property);
                DestroyHandle();
            }
        }

        [StructLayout(LayoutKind.Sequential)]
        struct SIZE
        {
            internal int Width, Height;
        }

        [StructLayout(LayoutKind.Sequential, Pack = 1)]
        struct BLEND
        {
            internal byte Op, Flags, Alpha, Format;
        }

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        static extern bool SetProp(IntPtr handle, string name, IntPtr value);
        [DllImport("user32.dll")]
        static extern bool SetWindowDisplayAffinity(IntPtr handle, uint affinity);
        [DllImport("user32.dll")]
        static extern bool GetWindowDisplayAffinity(IntPtr handle, out uint affinity);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        static extern IntPtr GetProp(IntPtr handle, string name);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        static extern IntPtr RemoveProp(IntPtr handle, string name);
        [DllImport("user32.dll", EntryPoint = "GetWindowLongPtrW")]
        static extern IntPtr GetWindowLongPtr(IntPtr handle, int index);
        [DllImport("user32.dll")]
        static extern bool SetWindowPos(IntPtr handle, IntPtr after, int x, int y, int width, int height, uint flags);
        [DllImport("user32.dll")]
        static extern IntPtr GetDC(IntPtr handle);
        [DllImport("user32.dll")]
        static extern int ReleaseDC(IntPtr handle, IntPtr dc);
        [DllImport("gdi32.dll")]
        static extern IntPtr CreateCompatibleDC(IntPtr dc);
        [DllImport("gdi32.dll")]
        static extern bool DeleteDC(IntPtr dc);
        [DllImport("gdi32.dll")]
        static extern IntPtr SelectObject(IntPtr dc, IntPtr value);
        [DllImport("gdi32.dll")]
        static extern bool DeleteObject(IntPtr value);
        [DllImport("user32.dll", SetLastError = true)]
        static extern bool UpdateLayeredWindow(IntPtr handle, IntPtr screen, ref Native.POINT destination, ref SIZE size, IntPtr source, ref Native.POINT origin, uint key, ref BLEND blend, uint flags);
        [DllImport("user32.dll")]
        static extern IntPtr MonitorFromPoint(Native.POINT point, uint flags);
        [DllImport("shcore.dll")]
        static extern int GetDpiForMonitor(IntPtr monitor, int kind, out uint x, out uint y);
        [DllImport("user32.dll")]
        static extern bool SystemParametersInfo(uint action, uint parameter, out bool value, uint flags);
    }
}
