// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Threading;
using System.Windows.Forms;

namespace ComputerUse.Windows
{
    // Waking the sender after a user click is too late if the target can
    // process that UP against a button already held by the SDK. During a
    // background drag, display an explicit handoff surface immediately
    // above that client's area, behind the user's covering applications.
    internal sealed class DirectedDragHandoff : IDisposable
    {
        readonly Window target;
        readonly double deadline;
        readonly Func<bool> connected;
        double showUntil;
        readonly Thread thread;
        readonly ManualResetEventSlim ready = new ManualResetEventSlim();
        readonly ManualResetEventSlim stop = new ManualResetEventSlim();
        readonly PointerEntry entry = new PointerEntry();
        volatile bool shown;
        internal volatile bool Requested;
        internal bool Running { get { return thread.IsAlive; } }

        internal DirectedDragHandoff(Window target, double deadline, Func<bool> connected)
        {
            this.target = target;
            this.connected = connected;
            this.deadline = deadline;
            Enter(false);
            thread = new Thread(Run) { IsBackground = true, Name = "Directed drag handoff" };
            thread.SetApartmentState(ApartmentState.STA);
        }

        // The pair must retain this object before its thread can create a
        // window. A startup timeout still has to participate in cancellation.
        internal bool Show(double until, Func<bool> owns)
        {
            // Window creation and the first Present can exceed 300 ms on a
            // cold desktop. Wait only until ready and reserve time for queue
            // association and the entry MOVE in the same owner reply.
            showUntil = Math.Min(Math.Min(deadline, until) - 120, NativeDragSession.Uptime + 600);
            thread.Start();
            try
            {
                while (!ready.IsSet)
                {
                    if (!connected()) throw new Failure("cancelled", "drag handoff owner exited");
                    if (!owns()) throw new InputTakenOver();
                    double left = showUntil - NativeDragSession.Uptime;
                    if (left <= 0) break;
                    ready.Wait((int)Math.Max(1, Math.Min(left, 20)));
                }
                // A hidden/off-screen client can lack a drawable surface.
                // ObserveHeldOwner independently watches for takeover.
                if (!shown) stop.Set();
                return shown;
            }
            catch
            {
                stop.Set();
                throw;
            }
        }

        void Enter(bool pressed)
        {
            Native.POINT p;
            if (entry.Observe(pressed, Native.GetCursorPos(out p), p.X, p.Y))
                Requested = true;
        }

        Rectangle Client()
        {
            target.Validate();
            var p = new Native.POINT();
            Native.RECT box;
            if (Native.IsIconic(target.Handle) || !Native.IsWindowVisible(target.Handle) ||
                !Native.GetClientRect(target.Handle, out box) || !Native.ClientToScreen(target.Handle, ref p))
                return Rectangle.Empty;
            return Rectangle.Intersect(new Rectangle(p.X, p.Y, box.Box.Width, box.Box.Height),
                                       SystemInformation.VirtualScreen);
        }

        static void DrawCaption(Graphics g)
        {
            using (var band = new SolidBrush(Color.FromArgb(245, 25, 65, 123)))
            using (var font = new Font(SystemFonts.MessageBoxFont.FontFamily, 10f, FontStyle.Bold))
            {
                var text = System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "zh"
                    ? "Computer Use   ·   后台拖动中，移入接管" : "Computer Use   ·   Drag active. Move here to take over";
                var size = g.MeasureString(text, font);
                g.FillRectangle(band, 0, 0, size.Width + 22, size.Height + 12);
                g.DrawString(text, font, Brushes.White, 11, 6);
            }
        }

        bool Display(DesktopDecorationWindow window, Rectangle bounds, IntPtr target)
        {
            if (bounds.Width <= 0 || bounds.Height <= 0) return false;
            using (var bitmap = new Bitmap(bounds.Width, bounds.Height, PixelFormat.Format32bppPArgb))
            {
                using (var g = Graphics.FromImage(bitmap))
                using (var border = new Pen(Color.FromArgb(238, 36, 92, 164), 4))
                {
                    g.Clear(Color.FromArgb(34, 57, 117, 200));
                    g.DrawRectangle(border, 1, 1, bounds.Width - 2, bounds.Height - 2);
                    // Cold font fallback can outlast the entire preparation
                    // budget. The first frame must already accept a user tap.
                    if (shown) DrawCaption(g);
                }
                if (stop.IsSet || NativeDragSession.Uptime >= (shown ? deadline : showUntil)) return false;
                if (!shown && !connected()) return false;
                return window.Present(bitmap, bounds.Location, 255, target);
            }
        }

        void Run()
        {
            try
            {
                if (stop.IsSet) return;
                using (var surface = new DesktopDecorationWindow(DesktopDecorationWindow.HandoffTitle, handoff: Enter))
                {
                    Rectangle captionBounds = Rectangle.Empty;
                    while (!stop.IsSet && NativeDragSession.Uptime < deadline)
                    {
                        var client = Client();
                        if (client != captionBounds || !shown)
                        {
                            if (!Display(surface, client, target.Handle)) break;
                            if (shown) captionBounds = client;
                            else
                            {
                                shown = true;
                                ready.Set();
                            }
                        }
                        else if (!surface.PlaceHandoff(target.Handle)) break;
                        Application.DoEvents();
                        if (stop.Wait(12)) break;
                    }
                }
            }
            catch (Exception) { /* The independent input owner remains active. */ }
            finally
            {
                ready.Set();
            }
        }

        public void Dispose()
        {
            stop.Set();
            if (thread.IsAlive && !thread.Join(600)) throw new Failure("execution_unknown", "drag handoff window did not close");
            ready.Dispose();
            stop.Dispose();
        }
    }
}
