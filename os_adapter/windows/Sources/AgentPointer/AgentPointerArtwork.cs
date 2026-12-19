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

        static void Ring(Graphics graphics, Color color, double radius)
        {
            float r = (float)radius;
            using (var pen = new Pen(color, (float)AgentPointerAssets.RippleWidth))
                graphics.DrawEllipse(pen, -r, -r, r * 2, r * 2);
        }

        static void Mark(Graphics graphics, string cue, Pen pen)
        {
            if (cue == "drag")
            {
                for (int i = -3; i <= 3; i += 3)
                    graphics.DrawLine(pen, 12 + i, 12 - i, 14 + i, 14 - i);
            }
            else if (cue == "middle")
                graphics.DrawEllipse(pen, 10, 11, 3, 6);
            else
            {
                int dx = cue == "left" ? -1 : cue == "right" ? 1 : 0;
                int dy = cue == "up" ? -1 : cue == "down" ? 1 : 0;
                for (float step = -1.25f; step < 2; step += 3)
                {
                    float x = 14 + dx * step, y = 14 + dy * step;
                    graphics.DrawLines(pen, new[] { new PointF(x - dy * 2.25f, y + dx * 2.25f),
                        new PointF(x + dx * 2.25f, y + dy * 2.25f), new PointF(x + dy * 2.25f, y - dx * 2.25f) });
                }
            }
        }

        // All positions are logical offsets from the hotspot. Negative time means no active effect.
        internal static float Feedback(Graphics graphics, bool reduced, double elapsed, int count,
            string button, string direction, bool drag, double held)
        {
            var color = button == "right" ? AgentPointerAssets.FeedbackSecondaryColor : AgentPointerAssets.RippleColor;
            if (held >= 0 || drag)
            {
                Ring(graphics, color, AgentPointerAssets.FeedbackRingRadius);
                if (!drag && held >= AgentPointerAssets.FeedbackHold)
                    Ring(graphics, Color.FromArgb(165, color), AgentPointerAssets.FeedbackRingRadius + 2);
            }
            string cue = drag ? "drag" : elapsed >= 0 && elapsed < AgentPointerAssets.FeedbackScroll
                ? direction ?? (button == "middle" ? "middle" : null) : null;
            if (cue != null)
            {
                using (var edge = new Pen(Color.White, 2.2f)) Mark(graphics, cue, edge);
                using (var ink = new Pen(Color.FromArgb(23, 100, 117), 1.2f)) Mark(graphics, cue, ink);
            }
            if (reduced) return 1;
            if (drag) return (float)AgentPointerAssets.DragScale;
            if (held >= 0) return (float)AgentPointerAssets.PressScales[1];
            if (direction != null || elapsed < 0) return 1;
            for (int i = 0; i < (count == 2 ? 2 : 1); i++)
            {
                double f = (elapsed - i * AgentPointerAssets.PressDoubleDuration / 2) / AgentPointerAssets.RippleDuration;
                if (f < 0 || f >= 1) continue;
                double radius = AgentPointerAssets.RippleFromRadius +
                    (AgentPointerAssets.RippleToRadius - AgentPointerAssets.RippleFromRadius) * f;
                Ring(graphics, Color.FromArgb((int)(255 * AgentPointerAssets.RippleFromOpacity * (1 - f)), color), radius);
            }
            double duration = count == 2 ? AgentPointerAssets.PressDoubleDuration : AgentPointerAssets.PressDuration;
            return count == 0 ? 1 : (float)AgentPointerVisualState.Press(elapsed / duration, count);
        }

        internal static RectangleF Bounds
        {
            get
            {
                float radius = (float)(AgentPointerAssets.RippleToRadius + AgentPointerAssets.RippleWidth / 2);
                var artwork = new RectangleF(-AgentPointerAssets.Hotspot.X, -AgentPointerAssets.Hotspot.Y, AgentPointerAssets.Size.Width, AgentPointerAssets.Size.Height);
                var bounds = RectangleF.Union(artwork, new RectangleF(-radius, -radius, radius * 2, radius * 2));
                // All paper glyphs extend at most 38 of their 56 logical points from the tip.
                float reach = AgentPointerAssets.Size.Width * 38 / 56;
                bounds = RectangleF.Union(bounds, new RectangleF(-reach, -reach, reach * 2, reach * 2));
                bounds.Inflate(1, 1); // Leave room for fractional-pixel antialiasing.
                return bounds;
            }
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
