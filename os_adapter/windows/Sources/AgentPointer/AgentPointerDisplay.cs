// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.IO.Pipes;
using System.Threading;
using System.Windows.Forms;

namespace ComputerUse.Windows
{
    // The private renderer draws into a decoration owned by the UI message pump.
    // End-of-file on the driver's stdin pipe exits even with a stuck UI thread.
    internal sealed class AgentPointerDisplay
    {
        readonly BlockingCollection<AgentPointerFrame> inbox = new BlockingCollection<AgentPointerFrame>(64);
        readonly Dictionary<string, AgentPointerFrame> early = new Dictionary<string, AgentPointerFrame>();
        readonly Dictionary<long, PointF> anchors = new Dictionary<long, PointF>();
        readonly AgentPointerVisualState clock = new AgentPointerVisualState();
        readonly AgentPointerCursor cursor = new AgentPointerCursor();
        AgentPointerSurface surface, binding, heldWindow;
        PointF? offset;
        PointF from, goal;
        string id, button, direction, role;
        double movedAt, duration, appearedAt, press, down, began, lastActivity, dropUntil;
        int count;
        bool active, drag, physical, failed, located;

        internal static int Run(string name)
        {
            try
            {
                Native.InitializeDpiAwareness();
                long handle;
                if (!long.TryParse(Console.ReadLine(), out handle) || handle == 0) return 0;
                if (!AgentPointerRenderer.Initialize()) return 0;
                var display = new AgentPointerDisplay();
                var thread = new Thread(() => display.RenderLoop(new IntPtr(handle))) { IsBackground = true };
                thread.SetApartmentState(ApartmentState.STA);
                thread.Start();
                new Thread(() => display.WorkerFrames(name)) { IsBackground = true }.Start();
                display.Read(Console.In);
            }
            catch (Exception) { }
            return 0;
        }

        void WorkerFrames(string name)
        {
            try
            {
                while (true)
                {
                    using (var channel = new NamedPipeServerStream("ComputerUse.Pointer." + name, PipeDirection.In, 1))
                    {
                        channel.WaitForConnection();
                        using (var reader = new StreamReader(channel))
                        {
                            try { Read(reader); }
                            catch (IOException) { }
                        }
                    }
                }
            }
            catch (Exception) { }
        }

        void Read(TextReader reader)
        {
            var decoder = Wire.Serializer();
            string line;
            while ((line = reader.ReadLine()) != null)
            {
                if (line.Length > 1024) continue;
                var frame = decoder.Deserialize<AgentPointerFrame>(line);
                if (frame != null) inbox.TryAdd(frame);
            }
        }

        static double Now { get { return (double)Stopwatch.GetTimestamp() / Stopwatch.Frequency; } }

        static bool Visible(AgentPointerSurface window)
        {
            if (window == null) return true;
            IntPtr handle = new IntPtr(window.Handle);
            if (!Native.IsWindow(handle) || Native.PID(handle) != window.Pid || Native.IsIconic(handle)) return false;
            NativeProcessLifetime.Require(window.Pid, window.Started);
            return NativeWindowDiscovery.Visible(handle);
        }

        static Rectangle Bounds(AgentPointerSurface window)
        {
            return window == null ? SystemInformation.VirtualScreen : Native.Bounds(new IntPtr(window.Handle));
        }

        PointF Position(double now)
        {
            double t = duration <= 0 ? 1 : Math.Max(0, Math.Min(1, (now - movedAt) / duration));
            var fraction = (float)AgentPointerVisualState.Ease(t);
            return new PointF(from.X + (goal.X - from.X) * fraction, from.Y + (goal.Y - from.Y) * fraction);
        }

        internal static PointF? TargetPoint(AgentPointerFrame frame, Rectangle bounds, bool window)
        {
            var point = new PointF(frame.X.Value, frame.Y.Value);
            if (window && !frame.WindowLocal) point = new PointF(point.X - bounds.X, point.Y - bounds.Y);
            var area = window ? new Rectangle(Point.Empty, bounds.Size) : bounds;
            return area.Contains(Point.Round(point)) ? point : (PointF?)null;
        }

        void Aim(AgentPointerFrame frame, AgentPointerSurface window, bool reduced, double now)
        {
            var bounds = Bounds(window);
            PointF point;
            if (frame.X.HasValue && frame.Y.HasValue)
            {
                var target = TargetPoint(frame, bounds, window != null);
                if (!target.HasValue) { offset = null; return; }
                point = target.Value;
            }
            else if (window != null)
            {
                if (!anchors.TryGetValue(window.Handle, out point))
                    point = new PointF(bounds.Width / 2f, bounds.Height / 2f);
            }
            else if (frame.Physical && frame.Role != null)
            {
                var at = AgentPointerCursor.Position();
                if (!at.HasValue) return;
                point = at.Value;
            }
            else return;

            bool same = offset.HasValue && (window == null ? surface == null :
                surface != null && window.Handle == surface.Handle && window.Started == surface.Started);
            from = same ? Position(now) : point;
            goal = point;
            movedAt = now;
            duration = same && !reduced ? AgentPointerVisualState.MoveDuration(from, goal, drag) : 0;
            if (!same) appearedAt = now;
            if (!offset.HasValue) clock.Show(now);
            offset = point;
            surface = window;
            if (window != null)
            {
                if (anchors.Count >= 128) anchors.Clear();
                anchors[window.Handle] = point;
            }
            if (frame.Pulse || direction != null && frame.Kind == "move")
            {
                count = frame.Count;
                press = now + duration;
            }
        }

        void Accept(AgentPointerFrame frame, bool reduced, double now)
        {
            if (frame.Kind != "observe" || !offset.HasValue) lastActivity = now;
            switch (frame.Kind)
            {
                case "observe":
                    if (down == 0 && (!offset.HasValue || !Visible(surface)))
                    {
                        role = null;
                        physical = false;
                        Aim(frame, frame.Window, reduced, now);
                    }
                    return;
                case "begin":
                    id = frame.Id;
                    binding = frame.Window;
                    active = true;
                    failed = false;
                    began = now;
                    clock.Begin(now);
                    // The UI may have dropped an earlier release during back pressure.
                    if (down > 0 && frame.ContinuesHold) return;
                    heldWindow = null;
                    down = 0;
                    button = frame.Button;
                    direction = frame.Direction;
                    role = frame.Role;
                    physical = frame.Physical;
                    press = dropUntil = 0;
                    located = frame.X.HasValue;
                    drag = false;
                    Aim(frame, binding, reduced, now);
                    AgentPointerFrame pending;
                    if (early.TryGetValue(id, out pending))
                    {
                        early.Remove(id);
                        Accept(pending, reduced, now);
                    }
                    return;
                case "aim":
                    if (frame.Id != id || located || down > 0) return;
                    role = frame.Role ?? role;
                    located = frame.X.HasValue;
                    Aim(frame, frame.Window, reduced, now);
                    return;
                case "move":
                    if (id != frame.Id)
                    {
                        if (early.Count >= 8) early.Clear();
                        early[frame.Id] = frame;
                        return;
                    }
                    if (failed || down > 0) return;
                    located = physical = true;
                    if (drag && !frame.Drag) dropUntil = now + .38;
                    drag = frame.Drag;
                    Aim(frame, binding, reduced, now);
                    return;
                case "press":
                    heldWindow = binding;
                    down = now;
                    drag = false;
                    press = 0;
                    physical = true;
                    role = direction = null;
                    Aim(frame, heldWindow, reduced, now);
                    return;
                case "drag":
                    if (down == 0) down = now;
                    drag = true;
                    Aim(frame, heldWindow, reduced, now);
                    return;
                case "release":
                    if (drag) dropUntil = now + .38;
                    drag = false;
                    down = 0;
                    press = now;
                    count = 0;
                    if (!active) clock.End(now);
                    Aim(frame, heldWindow, reduced, now);
                    heldWindow = null;
                    return;
                case "recipientGone":
                    heldWindow = null;
                    offset = null;
                    drag = false;
                    down = 0;
                    goto case "cancel";
                case "cancel":
                case "failed":
                    role = null;
                    press = dropUntil = 0;
                    failed = true;
                    if (frame.Kind == "cancel") return;
                    goto case "end";
                case "end":
                    active = false;
                    if (down == 0) { drag = false; clock.End(now); }
                    return;
            }
        }

        void RenderLoop(IntPtr handle)
        {
            try
            {
                using (cursor)
                using (var window = new DesktopDecorationWindow(handle))
                {
                    // Earlier builds treat WDA_EXCLUDEFROMCAPTURE as WDA_MONITOR.
                    // Suppress this decoration rather than replacing the target with a black box.
                    if (!window.CaptureExcluded) return;
                    if (FileVersionInfo.GetVersionInfo(Path.Combine(Environment.SystemDirectory, "user32.dll")).FileBuildPart < 19041)
                        return;
                    bool reduced = DesktopDecorationWindow.ReducedMotion();
                    // A WinForms timer or message loop would create windows in the
                    // renderer and put it back on the desktop enumeration path.
                    while (true)
                    {
                        try
                        {
                            double now = Now;
                            AgentPointerFrame frame;
                            for (int i = 0; i < 64 && inbox.TryTake(out frame); i++)
                                Accept(frame, reduced, now);
                            double lifetime = down > 0 || active ? 65 : 30;
                            if (!offset.HasValue || now - lastActivity >= lifetime || !Visible(surface)) window.Hide();
                            else Draw(window, reduced, now);
                        }
                        catch (Exception) { window.Hide(); }
                        Thread.Sleep(16);
                    }
                }
            }
            catch (Exception) { }
        }

        void Draw(DesktopDecorationWindow window, bool reduced, double now)
        {
            var frame = Bounds(surface);
            var point = Position(now);
            if (surface != null) point = new PointF(point.X + frame.X, point.Y + frame.Y);
            if (!frame.Contains(Point.Round(point))) { window.Hide(); return; }
            float scale = DesktopDecorationWindow.Scale(point) * (float)AgentPointerAssets.DisplayScale;
            var bounds = AgentPointerArtwork.Bounds;
            var position = new Point((int)Math.Floor(point.X + bounds.Left * scale),
                                     (int)Math.Floor(point.Y + bounds.Top * scale));
            int width = (int)Math.Ceiling(point.X + bounds.Right * scale - position.X);
            int height = (int)Math.Ceiling(point.Y + bounds.Bottom * scale - position.Y);
            using (var image = new Bitmap(width, height, PixelFormat.Format32bppPArgb))
            using (var graphics = Graphics.FromImage(image))
            {
                graphics.SmoothingMode = SmoothingMode.AntiAlias;
                graphics.InterpolationMode = InterpolationMode.HighQualityBicubic;
                graphics.SetClip(new Rectangle(frame.X - position.X, frame.Y - position.Y, frame.Width, frame.Height));
                graphics.TranslateTransform(point.X - position.X, point.Y - position.Y);
                graphics.ScaleTransform(scale, scale);
                double elapsed = press > 0 ? now - press : -1;
                bool cue = press > 0 && elapsed < (direction != null ? AgentPointerAssets.FeedbackScroll :
                    AgentPointerAssets.RippleDuration + (count == 2 ? AgentPointerAssets.PressDoubleDuration / 2 : 0));
                string system = physical ? cursor.SystemRole(point) : null;
                var glyph = AgentPointerCursor.Resolve(role, system, down > 0, drag, cue, now < dropUntil,
                                                       active ? now - began : 0);
                if (!cursor.Draw(graphics, glyph, now, reduced))
                {
                    float factor = AgentPointerArtwork.Feedback(graphics, reduced, elapsed,
                        count, button, direction, drag, down > 0 ? now - down : -1);
                    graphics.ScaleTransform(factor, factor);
                    graphics.TranslateTransform(-AgentPointerAssets.Hotspot.X, -AgentPointerAssets.Hotspot.Y);
                    AgentPointerAssets.Draw(graphics);
                    if (reduced && direction == null && elapsed >= 0 && elapsed < AgentPointerAssets.ReducedMotionFlash)
                        using (var path = AgentPointerAssets.Path())
                        using (var brush = new SolidBrush(Color.FromArgb(90, AgentPointerAssets.ReducedMotionPressedColor)))
                            graphics.FillPath(brush, path);
                }
                double alpha = clock.Opacity(now) * (reduced ? 1 : Math.Min(1, (now - appearedAt) / AgentPointerAssets.Appear));
                window.Present(image, position, (byte)Math.Round(255 * alpha),
                               surface == null ? IntPtr.Zero : new IntPtr(surface.Handle));
            }
        }
    }
}
