// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.IO.MemoryMappedFiles;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using Screen = System.Windows.Forms.Screen;

namespace ComputerUse.Windows
{
    // Owns one capture worker. The worker writes the ring; this process only
    // resolves the window and starts or stops that worker.
    internal sealed class FrameStreamHost
    {
        NativeChildProcess worker;
        Dictionary<string, object> started;
        MemoryMappedFile mappedFile;
        string mappedName;
        ulong cachedSeq;
        int cachedMaxDimension;
        string cachedPng;
        NativeCaptureGeometry cachedGeometry;

        // Both UIA screen bounds and the per-monitor-aware capture worker
        // use physical pixels. Do not apply the monitor DPI a second time.
        static object Display(Dictionary<string, object> parameters)
        {
            Screen screen;
            if (parameters.ContainsKey("bounds"))
            {
                var bounds = Wire.Array(parameters["bounds"]);
                if (bounds.Length != 4)
                    throw new Failure("invalid_request", "expected screen-space window bounds");
                screen = Screen.FromRectangle(new Rectangle(Convert.ToInt32(bounds[0]), Convert.ToInt32(bounds[1]),
                    Convert.ToInt32(bounds[2]), Convert.ToInt32(bounds[3])));
            }
            else
                screen = Screen.FromHandle(Native.GetForegroundWindow());
            var r = screen.Bounds;
            return Wire.Obj("display", Wire.Obj("id", screen.DeviceName, "x", r.Left, "y", r.Top,
                "width", r.Width, "height", r.Height, "pixelWidth", r.Width, "pixelHeight", r.Height));
        }

        internal object Run(Dictionary<string, object> parameters)
        {
            string action = Wire.Str(parameters, "action");
            if (action == "display")
                return Display(parameters);
            if (action == "confirm")
            {
                long checkpoint;
                if (!long.TryParse(Wire.Str(parameters, "checkpoint"), out checkpoint) || checkpoint <= 0)
                    throw new Failure("invalid_request", "invalid frame checkpoint");
                if (started == null || !Equals(started["kind"], "desktop") ||
                    !Equals(started["name"], Wire.Str(parameters, "subscription")))
                    throw new Failure("stale_target", "the original desktop stream ended");
                // Only the compositor can confirm pixels. Let the reader wait
                // on the ring, without blocking other requests on this driver.
                try { worker.Send(checkpoint); }
                catch (IOException) { throw new Failure("observation_unavailable", "frame stream ended"); }
                return Wire.Obj("confirmed", false);
            }
            if (action == "stop")
            {
                var previous = started;
                Stop();
                if (previous == null)
                    throw new Failure("invalid_request", "no frame stream is running");
                previous["stopped"] = true;
                return previous;
            }
            if (action != "start")
                throw new Failure("invalid_request", "frame stream action must be start, confirm or stop");
            Stop();
            string kind = Wire.Str(parameters, "kind");
            string name = Wire.Str(parameters, "name");
            int fps = (int)Wire.Num(parameters, "fps", 1, 60, true);
            var request = Wire.Obj("name", name, "kind", kind, "fps", fps, "slots", 3);
            if (kind == "desktop" && parameters.ContainsKey("displayId"))
            {
                string id = Wire.Str(parameters, "displayId");
                var screen = Array.Find(Screen.AllScreens, item => item.DeviceName == id);
                if (screen == null)
                    throw Failure.DesktopUnavailable("selected display is no longer available");
                var bounds = screen.Bounds;
                request["monitorX"] = bounds.Left + bounds.Width / 2;
                request["monitorY"] = bounds.Top + bounds.Height / 2;
            }
            if (kind == "window" || kind == "app" || (kind == "region" && parameters.ContainsKey("selector")))
            {
                var window = Resolve(parameters);
                request["handle"] = window.Item1.ToInt64();
                request["kind"] = kind == "region" ? "window" : kind;
            }
            if (parameters.ContainsKey("region") && parameters["region"] != null)
            {
                var region = Wire.Object(parameters["region"]);
                request["x"] = (int)Wire.Num(region, "x", 0, 100000, true);
                request["y"] = (int)Wire.Num(region, "y", 0, 100000, true);
                request["width"] = (int)Wire.Num(region, "width", 1, 100000, true);
                request["height"] = (int)Wire.Num(region, "height", 1, 100000, true);
                request["kind"] = "region";
            }
            var exe = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "computer-use-capture.exe");
            string ready = StartWorker(exe, request);
            if (ready == null && kind == "desktop" && Equals(request["kind"], "desktop")
                && !request.ContainsKey("handle"))
            {
                // WGC session creation can block inside the compositor. Never let
                // two producers own one ring or expand a window/region request.
                if (!worker.Stop())
                {
                    Stop();
                    throw new Failure("observation_unavailable", "desktop capture worker did not exit");
                }
                Stop();
                if (!Native.Interactive())
                    throw Failure.DesktopUnavailable("capture requires the unlocked interactive desktop");
                request["screenCopy"] = true;
                ready = StartWorker(exe, request);
            }
            if (ready == null)
            {
                Stop();
                throw new Failure("observation_unavailable", "frame stream did not start");
            }
            var parts = ready.Split(' ');
            started = Wire.Obj(
                "name", name,
                "kind", kind,
                "width", int.Parse(parts[1]),
                "height", int.Parse(parts[2]),
                "fps", fps);
            return started;
        }

        string StartWorker(string exe, Dictionary<string, object> request)
        {
            worker = new NativeChildProcess("--frame-stream", exe);
            try
            {
                worker.Send(request);
                string ready = worker.Poll(4000);
                return ready != null && ready.StartsWith("ready ", StringComparison.Ordinal) ? ready : null;
            }
            catch (IOException) { return null; } // The isolated capture worker exited before its first frame.
        }

        internal void Stop()
        {
            ReleaseMap();
            if (worker == null) return;
            worker.Stop(500);
            worker.Dispose();
            worker = null;
            started = null;
        }

        void ReleaseMap()
        {
            if (mappedFile != null)
            {
                mappedFile.Dispose();
                mappedFile = null;
            }
            mappedName = null;
            cachedSeq = 0;
            cachedMaxDimension = 0;
            cachedPng = null;
            cachedGeometry = null;
        }

        bool OpenMap()
        {
            string name = started == null ? null : started["name"] as string;
            if (string.IsNullOrEmpty(name))
                return false;
            if (mappedFile != null && mappedName == name)
                return true;
            ReleaseMap();
            try
            {
                mappedFile = MemoryMappedFile.OpenExisting(name);
                mappedName = name;
                return true;
            }
            catch (Exception)
            {
                ReleaseMap();
                return false;
            }
        }

        internal bool TryPng(string kind, long windowId, int maxDimension, Request r, out string png, out NativeCaptureGeometry geometry)
        {
            png = null;
            geometry = null;
            if (started == null || worker == null)
                return false;
            string streamKind = (string)started["kind"];
            if (kind == "desktop")
            {
                if (streamKind != "desktop")
                    return false;
            }
            else if (kind == "window")
            {
                if (streamKind != "window" && streamKind != "app")
                    return false;
            }
            else
                return false;
            if (!WaitFresh(r))
                return false;
            ulong published;
            long publishedWindow;
            if (cachedPng != null && cachedGeometry != null && cachedMaxDimension == maxDimension
                && ReadSeq(out published, out publishedWindow) && cachedSeq == published
                && (kind != "window" || publishedWindow == windowId))
            {
                png = cachedPng;
                geometry = cachedGeometry;
                return true;
            }
            byte[] pixels;
            int width, height;
            double originX, originY;
            long streamWindow;
            ulong seq;
            if (!ReadLatest(out pixels, out width, out height, out originX, out originY, out streamWindow, out seq))
                return false;
            if (kind == "window" && streamWindow != windowId)
                return false;
            if (kind == "desktop")
            {
                var canvas = System.Windows.Forms.SystemInformation.VirtualScreen;
                if ((int)Math.Round(originX) != canvas.X || (int)Math.Round(originY) != canvas.Y
                    || width != canvas.Width || height != canvas.Height)
                    return false;
                geometry = new NativeCaptureGeometry(canvas.X, canvas.Y, canvas.Width, canvas.Height, maxDimension);
            }
            else
                geometry = new NativeCaptureGeometry((int)Math.Round(originX), (int)Math.Round(originY), width, height, maxDimension);
            if (cachedPng != null && cachedSeq == seq && cachedMaxDimension == maxDimension && cachedGeometry != null
                && cachedGeometry.Width == geometry.Width && cachedGeometry.Height == geometry.Height)
            {
                png = cachedPng;
                geometry = cachedGeometry;
                return true;
            }
            png = Encode(pixels, width, height, geometry);
            if (png == null)
                return false;
            cachedSeq = seq;
            cachedMaxDimension = maxDimension;
            cachedPng = png;
            cachedGeometry = geometry;
            return true;
        }

        bool WaitFresh(Request r)
        {
            // SendInput returns before the application paints. Settle the
            // recent input grace, then accept a frame confirmed after that
            // input or wait briefly for one. WGC sends no frame for a static
            // window, so an older frame cannot tell "unchanged" from "not yet
            // repainted"; leave that case to a capture taken after the input.
            long inputUtcNs = Native.LastVisualInputUtcNs;
            Native.SettleRecentInput(r);
            long confirmed;
            if (ReadConfirmed(out confirmed) && (inputUtcNs == 0 || confirmed >= inputUtcNs))
                return true;
            int deadline = Environment.TickCount + 80;
            while (true)
            {
                r.Check();
                if (ReadConfirmed(out confirmed) && (inputUtcNs == 0 || confirmed >= inputUtcNs))
                    return true;
                if (Environment.TickCount - deadline >= 0)
                    return false;
                r.Wait(5);
            }
        }

        bool ReadConfirmed(out long confirmedNs)
        {
            confirmedNs = 0;
            if (!OpenMap())
                return false;
            try
            {
                using (var view = mappedFile.CreateViewAccessor(0, 256))
                {
                    if (view.ReadUInt32(0) != 0x31465543 || (view.ReadUInt32(76) & 1) != 0)
                        return false;
                    if (view.ReadUInt64(32) == 0)
                        return false;
                    confirmedNs = view.ReadInt64(48);
                    return confirmedNs > 0;
                }
            }
            catch (Exception)
            {
                return false;
            }
        }

        bool ReadSeq(out ulong seq, out long windowId)
        {
            seq = 0;
            windowId = 0;
            if (!OpenMap())
                return false;
            try
            {
                using (var view = mappedFile.CreateViewAccessor(0, 256))
                {
                    if (view.ReadUInt32(0) != 0x31465543 || (view.ReadUInt32(76) & 1) != 0)
                        return false;
                    seq = view.ReadUInt64(32);
                    windowId = (long)view.ReadUInt64(64);
                    return seq != 0;
                }
            }
            catch (Exception)
            {
                return false;
            }
        }

        bool ReadLatest(out byte[] pixels, out int width, out int height, out double originX, out double originY, out long windowId, out ulong seq)
        {
            pixels = null;
            width = height = 0;
            originX = originY = 0;
            windowId = 0;
            seq = 0;
            if (!OpenMap())
                return false;
            try
            {
                using (var header = mappedFile.CreateViewAccessor(0, 256))
                {
                    if (header.ReadUInt32(0) != 0x31465543 || (header.ReadUInt32(76) & 1) != 0)
                        return false;
                    width = (int)header.ReadUInt32(8);
                    height = (int)header.ReadUInt32(12);
                    int stride = (int)header.ReadUInt32(16);
                    int slots = (int)header.ReadUInt32(20);
                    int slotBytes = (int)header.ReadUInt32(112);
                    originX = header.ReadDouble(80);
                    originY = header.ReadDouble(88);
                    windowId = (long)header.ReadUInt64(64);
                    seq = header.ReadUInt64(32);
                    if (seq == 0 || width < 1 || height < 1 || stride != width * 4 || slots < 2)
                        return false;
                    int index = (int)((seq - 1) % (ulong)slots);
                    long offset = 256 + (long)index * slotBytes;
                    using (var slot = mappedFile.CreateViewAccessor(offset, slotBytes))
                    {
                        ulong gen = slot.ReadUInt64(0);
                        if (gen != 2 || slot.ReadUInt64(8) != seq)
                            return false;
                        pixels = new byte[stride * height];
                        if (!ReadPixels(offset + 160, pixels))
                            return false;
                        if (slot.ReadUInt64(0) != gen || slot.ReadUInt64(8) != seq)
                            return false;
                    }
                    return true;
                }
            }
            catch (Exception)
            {
                return false;
            }
        }

        bool ReadPixels(long offset, byte[] pixels)
        {
            using (var stream = mappedFile.CreateViewStream(offset, pixels.Length, MemoryMappedFileAccess.Read))
            {
                int got = 0;
                while (got < pixels.Length)
                {
                    int n = stream.Read(pixels, got, pixels.Length - got);
                    if (n <= 0)
                        return false;
                    got += n;
                }
            }
            return true;
        }

        static string Encode(byte[] pixels, int width, int height, NativeCaptureGeometry geometry)
        {
            using (var original = new Bitmap(width, height, PixelFormat.Format32bppArgb))
            {
                var data = original.LockBits(
                    new Rectangle(0, 0, width, height), ImageLockMode.WriteOnly, PixelFormat.Format32bppArgb);
                try
                {
                    int stride = width * 4;
                    if (data.Stride == stride)
                        Marshal.Copy(pixels, 0, data.Scan0, pixels.Length);
                    else
                    {
                        for (int row = 0; row < height; row++)
                            Marshal.Copy(pixels, row * stride, IntPtr.Add(data.Scan0, row * data.Stride), stride);
                    }
                }
                finally
                {
                    original.UnlockBits(data);
                }
                Bitmap scaled = null;
                try
                {
                    Bitmap output = original;
                    if (geometry.Width != width || geometry.Height != height)
                    {
                        scaled = new Bitmap(original, geometry.Width, geometry.Height);
                        output = scaled;
                    }
                    using (var stream = new MemoryStream())
                    {
                        output.Save(stream, ImageFormat.Png);
                        if (stream.Length > 32 * 1024 * 1024)
                            return null;
                        return Convert.ToBase64String(stream.ToArray());
                    }
                }
                finally
                {
                    if (scaled != null)
                        scaled.Dispose();
                }
            }
        }

        static Tuple<IntPtr, uint> Resolve(Dictionary<string, object> parameters)
        {
            string selector = parameters.ContainsKey("selector") ? Wire.Str(parameters, "selector") : "";
            string title = parameters.ContainsKey("title") ? parameters["title"] as string : null;
            IntPtr best = IntPtr.Zero;
            uint bestPid = 0;
            int bestArea = 0;
            foreach (IntPtr handle in Native.Windows())
            {
                uint pid;
                Native.GetWindowThreadProcessId(handle, out pid);
                string windowTitle = Native.Title(handle);
                string processName = "";
                try { processName = Process.GetProcessById((int)pid).ProcessName; }
                catch (Exception) { continue; }
                if (!Matches(selector, title, windowTitle, processName) || Native.IsIconic(handle)) continue;
                var rect = new Native.RECT();
                if (!Native.GetWindowRect(handle, out rect)) continue;
                int area = Math.Max(0, rect.Right - rect.Left) * Math.Max(0, rect.Bottom - rect.Top);
                if (area > bestArea)
                {
                    best = handle;
                    bestPid = pid;
                    bestArea = area;
                }
            }
            if (best == IntPtr.Zero)
                throw new Failure("stale_target", "no visible window matched this frame stream");
            return Tuple.Create(best, bestPid);
        }

        static bool Matches(string selector, string title, string windowTitle, string processName)
        {
            if (!string.IsNullOrEmpty(title) &&
                windowTitle.IndexOf(title, StringComparison.OrdinalIgnoreCase) < 0)
                return false;
            if (string.IsNullOrEmpty(selector)) return !string.IsNullOrEmpty(title);
            return windowTitle.IndexOf(selector, StringComparison.OrdinalIgnoreCase) >= 0 ||
                   processName.IndexOf(selector, StringComparison.OrdinalIgnoreCase) >= 0 ||
                   selector.IndexOf(processName, StringComparison.OrdinalIgnoreCase) >= 0;
        }
    }
}
