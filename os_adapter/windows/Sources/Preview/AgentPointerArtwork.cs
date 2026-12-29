// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;

namespace ComputerUse.Windows
{
    // Rendering helpers for the generated SVG. No application or input state.
    internal static class AgentPointerArtwork
    {
        const int GradientResolution = 4;

        // Mirror the body around its tip, without changing the point sent to
        // the application or moving the footprint when the arrow flips.
        internal static readonly RectangleF Bounds = Canvas();
        static readonly SizeF reach = Reach();

        static RectangleF Canvas()
        {
            var size = AgentPointerAssets.Size;
            var tip = AgentPointerAssets.Hotspot;
            float r = (float)(AgentPointerAssets.RippleToRadius + AgentPointerAssets.RippleWidth / 2);
            float x = Math.Max(r, Math.Max(tip.X, size.Width - tip.X)) + 1;
            float y = Math.Max(r, Math.Max(tip.Y, size.Height - tip.Y)) + 1;
            return new RectangleF(-x, -y, 2 * x, 2 * y);
        }

        static SizeF Reach()
        {
            using (var shape = AgentPointerAssets.Path())
            {
                var edge = shape.GetBounds();
                var tip = AgentPointerAssets.Hotspot;
                return new SizeF(edge.Right - tip.X + 1, edge.Bottom - tip.Y + 1);
            }
        }

        internal static Point Orientation(PointF tip, float scale, Rectangle[] screens)
        {
            int right = (int)Math.Ceiling(tip.X + reach.Width * scale);
            int below = (int)Math.Ceiling(tip.Y + reach.Height * scale);
            int x = -1, y = -1;
            foreach (var screen in screens)
            {
                if (screen.Contains(right, (int)Math.Floor(tip.Y))) x = 1;
                if (screen.Contains((int)Math.Floor(tip.X), below)) y = 1;
            }
            return new Point(x, y);
        }

        internal static bool Ripple(double elapsed, int count, bool reduced)
        {
            if (reduced) return elapsed < AgentPointerAssets.ReducedMotionFlash;
            double delay = count == 2 ? AgentPointerAssets.PressDoubleDuration / 2 : 0;
            return elapsed < AgentPointerAssets.RippleDuration + delay;
        }

        static void Ring(Graphics graphics, double elapsed, bool reduced)
        {
            if (elapsed < 0 || !Ripple(elapsed, 1, reduced)) return;
            double f = reduced ? 0 : elapsed / AgentPointerAssets.RippleDuration;
            double radius = reduced ? AgentPointerAssets.FeedbackRingRadius : AgentPointerAssets.RippleFromRadius +
                (AgentPointerAssets.RippleToRadius - AgentPointerAssets.RippleFromRadius) * f;
            int alpha = (int)(255 * AgentPointerAssets.RippleFromOpacity * (1 - f));
            using (var pen = new Pen(Color.FromArgb(alpha, AgentPointerAssets.RippleColor), (float)AgentPointerAssets.RippleWidth))
                graphics.DrawEllipse(pen, (float)-radius, (float)-radius, (float)(radius * 2), (float)(radius * 2));
        }

        internal static void Draw(Graphics graphics, Point direction, bool arrow, double elapsed,
            int count, bool reduced, bool drag, bool task = false)
        {
            graphics.SmoothingMode = SmoothingMode.AntiAlias;
            graphics.InterpolationMode = InterpolationMode.HighQualityBicubic;
            // Leave the real Windows arrow/I-beam and its hotspot unobstructed.
            if (task && !arrow)
            {
                using (var edge = new Pen(Color.FromArgb(175, Color.White), 2.6f))
                using (var ice = new Pen(Color.FromArgb(225, AgentPointerAssets.RippleColor), 1.4f))
                {
                    graphics.DrawEllipse(edge, -9, -9, 18, 18);
                    graphics.DrawEllipse(ice, -9, -9, 18, 18);
                }
            }
            Ring(graphics, elapsed, reduced);
            if (count == 2 && !reduced)
                Ring(graphics, elapsed - AgentPointerAssets.PressDoubleDuration / 2, false);
            if (!arrow) return;
            double duration = count == 2 ? AgentPointerAssets.PressDoubleDuration : AgentPointerAssets.PressDuration;
            float bodyScale = (float)(drag ? AgentPointerAssets.DragScale : reduced || count == 0 ? 1 :
                AgentPointerVisualState.Press(elapsed / duration, count));
            graphics.ScaleTransform(direction.X * bodyScale, direction.Y * bodyScale);
            graphics.TranslateTransform(-AgentPointerAssets.Hotspot.X, -AgentPointerAssets.Hotspot.Y);
            AgentPointerAssets.Draw(graphics);
            if (reduced && elapsed < AgentPointerAssets.ReducedMotionFlash)
                using (var path = AgentPointerAssets.Path())
                using (var brush = new SolidBrush(Color.FromArgb(90, AgentPointerAssets.ReducedMotionPressedColor)))
                    graphics.FillPath(brush, path);
        }

        internal static Bitmap Gradient(SizeF size, bool radial, double[] points, double[] offsets, Color[] colors)
        {
            int width = (int)Math.Ceiling(size.Width * GradientResolution);
            int height = (int)Math.Ceiling(size.Height * GradientResolution);
            var image = new Bitmap(width, height, PixelFormat.Format32bppArgb);
            for (int y = 0; y < image.Height; y++)
                for (int x = 0; x < image.Width; x++)
                {
                    double px = (x + .5) / GradientResolution - points[0], py = (y + .5) / GradientResolution - points[1];
                    double dx = radial ? 0 : points[2] - points[0], dy = radial ? 0 : points[3] - points[1];
                    double at = Math.Max(0, Math.Min(1, radial ? Math.Sqrt(px * px + py * py) / points[2] : (px * dx + py * dy) / (dx * dx + dy * dy)));
                    int i = 0;
                    while (i < offsets.Length - 2 && at > offsets[i + 1])
                        i++;
                    double f = offsets[i + 1] == offsets[i] ? 1 : (at - offsets[i]) / (offsets[i + 1] - offsets[i]);
                    Color a = colors[i], b = colors[i + 1];
                    image.SetPixel(x, y, Color.FromArgb(Mix(a.A, b.A, f), Mix(a.R, b.R, f), Mix(a.G, b.G, f), Mix(a.B, b.B, f)));
                }

            return image;
        }

        internal static TextureBrush GradientBrush(Bitmap image)
        {
            var brush = new TextureBrush(image, WrapMode.Clamp);
            brush.ScaleTransform(1f / GradientResolution, 1f / GradientResolution);
            return brush;
        }

        static int Mix(int a, int b, double f)
        {
            return Math.Max(0, Math.Min(255, (int)Math.Round(a + (b - a) * f)));
        }

        internal static void Shadow(Graphics graphics, GraphicsPath path, float dx, float dy, float radius, Color color)
        {
            // Small, bounded soft shadow; the shared SVG supplies all geometry
            // and colors. GDI+ has no SVG feDropShadow filter.
            for (int i = 0; i < 5; i++)
            {
                var state = graphics.Save();
                float x = i == 1 ? -radius : i == 2 ? radius : 0;
                float y = i == 3 ? -radius : i == 4 ? radius : 0;
                graphics.TranslateTransform(dx + x * .6f, dy + y * .6f);
                using (var brush = new SolidBrush(Color.FromArgb(color.A / 5, color)))
                    graphics.FillPath(brush, path);
                graphics.Restore(state);
            }
        }
    }

    internal sealed class AgentPointerVisualState
    {
        bool active;
        long retired = -1;
        internal bool Arrow(long revision, bool hidden, Point cursor, PointF tip)
        {
            // Never replace a system cursor. Hand back immediately on physical
            // movement or cursor reappearance, until the next agent position.
            if (!hidden || Point.Round(tip) != cursor) retired = revision;
            return revision != retired;
        }

        double idleSince, opacity = 1, opacityFrom = 1, opacityTo = 1, opacityAt, opacityDuration;
        internal void Show(double now)
        {
            idleSince = now;
        }

        internal void Begin(double now)
        {
            active = true;
            Fade(now, 1, AgentPointerAssets.IdleWake);
        }

        internal void End(double now)
        {
            active = false;
            idleSince = now;
        }

        void Fade(double now, double to, double duration)
        {
            if (opacityTo == to)
                return;
            opacityFrom = Value(now);
            opacityTo = to;
            opacityAt = now;
            opacityDuration = duration;
        }

        internal double Value(double now)
        {
            double fraction = opacityDuration <= 0 ? 1 : Math.Max(0, Math.Min(1, (now - opacityAt) / opacityDuration));
            opacity = opacityFrom + (opacityTo - opacityFrom) * fraction;
            return opacity;
        }

        internal double Opacity(double now)
        {
            if (!active && now - idleSince >= AgentPointerAssets.IdleDelay)
                Fade(now, AgentPointerAssets.IdleOpacity, AgentPointerAssets.IdleFade);
            return Value(now);
        }

        internal static double MoveDuration(PointF from, PointF to, bool dragging)
        {
            double x = from.X - to.X, y = from.Y - to.Y;
            return Math.Max(dragging ? AgentPointerAssets.DragMin : AgentPointerAssets.MoveMin, Math.Min(dragging ? AgentPointerAssets.DragMax : AgentPointerAssets.MoveMax, Math.Sqrt(x * x + y * y) / (dragging ? AgentPointerAssets.DragPointsPerSecond : AgentPointerAssets.MovePointsPerSecond)));
        }

        internal static double Ease(double fraction)
        {
            var c = AgentPointerAssets.MoveEasing;
            double lo = 0, hi = 1, t = fraction;
            for (int i = 0; i < 16; i++)
            {
                double x = Bezier(t, c[0], c[2]);
                if (x < fraction)
                    lo = t;
                else
                    hi = t;
                t = (lo + hi) / 2;
            }

            return fraction <= 0 ? 0 : fraction >= 1 ? 1 : Bezier(t, c[1], c[3]);
        }

        static double Bezier(double t, double a, double b)
        {
            return 3 * (1 - t) * (1 - t) * t * a + 3 * (1 - t) * t * t * b + t * t * t;
        }

        internal static double Press(double fraction, int count)
        {
            var times = count == 2 ? AgentPointerAssets.PressDoubleTimes : AgentPointerAssets.PressTimes;
            var scales = count == 2 ? AgentPointerAssets.PressDoubleScales : AgentPointerAssets.PressScales;
            if (fraction <= 0 || fraction >= 1)
                return 1;
            int i = 0;
            while (fraction > times[i + 1])
                i++;
            return scales[i] + (scales[i + 1] - scales[i]) * Ease((fraction - times[i]) / (times[i + 1] - times[i]));
        }
    }
}
