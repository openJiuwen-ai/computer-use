// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO.MemoryMappedFiles;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.WindowsRuntime;
using System.Threading;
using Windows.Graphics.Capture;
using Windows.Graphics.DirectX;

namespace ComputerUse.Windows
{
    internal static partial class CaptureWorker
    {
        const int HeaderSize = 256;
        const int SlotMeta = 160;
        const int MaxDirty = 8;
        const uint Magic = 0x31465543;

        [StructLayout(LayoutKind.Sequential)]
        struct MonitorInfo
        {
            internal int Size;
            internal Rect Monitor;
            internal Rect Work;
            internal uint Flags;
        }

        [DllImport("user32.dll")]
        static extern IntPtr MonitorFromWindow(IntPtr window, uint flags);
        [DllImport("user32.dll")]
        static extern IntPtr GetDesktopWindow();
        [DllImport("user32.dll")]
        static extern bool GetMonitorInfo(IntPtr monitor, ref MonitorInfo info);

        static GraphicsCaptureItem MonitorItem(IntPtr monitor)
        {
            var iid = new Guid("79C3F95B-31F7-4EC2-A464-632EF5D30760");
            var factory = (CaptureInterop)WindowsRuntimeMarshal.GetActivationFactory(typeof(GraphicsCaptureItem));
            IntPtr pointer = factory.CreateForMonitor(monitor, ref iid);
            try
            {
                return (GraphicsCaptureItem)Marshal.GetObjectForIUnknown(pointer);
            }
            finally
            {
                Marshal.Release(pointer);
            }
        }

        static int StreamFrames()
        {
            MemoryMappedFile file = null;
            MemoryMappedViewAccessor view = null;
            try
            {
                var p = Wire.Object(Wire.Serializer().DeserializeObject(Console.ReadLine()));
                string name = (string)p["name"];
                string kind = (string)p["kind"];
                int fps = Convert.ToInt32(p["fps"]);
                int slots = Convert.ToInt32(p["slots"]);
                IntPtr handle = p.ContainsKey("handle") ? new IntPtr(Convert.ToInt64(p["handle"])) : IntPtr.Zero;
                int regionX = p.ContainsKey("x") ? Convert.ToInt32(p["x"]) : 0;
                int regionY = p.ContainsKey("y") ? Convert.ToInt32(p["y"]) : 0;
                int regionW = p.ContainsKey("width") ? Convert.ToInt32(p["width"]) : 0;
                int regionH = p.ContainsKey("height") ? Convert.ToInt32(p["height"]) : 0;
                GraphicsCaptureItem item;
                double originX = 0, originY = 0;
                uint pid = 0;
                ulong windowId = 0;
                if (handle != IntPtr.Zero)
                {
                    GetWindowThreadProcessId(handle, out pid);
                    item = WindowItem(handle);
                    Rect bounds;
                    if (DwmGetWindowAttribute(handle, 9, out bounds, Marshal.SizeOf(typeof(Rect))) != 0)
                        bounds = new Rect();
                    originX = bounds.Left;
                    originY = bounds.Top;
                    windowId = (ulong)handle.ToInt64();
                }
                else
                {
                    IntPtr monitor = MonitorFromWindow(GetDesktopWindow(), 1);
                    var info = new MonitorInfo { Size = Marshal.SizeOf(typeof(MonitorInfo)) };
                    if (!GetMonitorInfo(monitor, ref info)) return 1;
                    originX = info.Monitor.Left;
                    originY = info.Monitor.Top;
                    item = MonitorItem(monitor);
                }
                var size = item.Size;
                int cropX = 0, cropY = 0, width = size.Width, height = size.Height;
                if (regionW > 0 && regionH > 0)
                {
                    cropX = Math.Max(0, regionX);
                    cropY = Math.Max(0, regionY);
                    width = Math.Min(regionW, size.Width - cropX);
                    height = Math.Min(regionH, size.Height - cropY);
                    originX += cropX;
                    originY += cropY;
                    if (width < 1 || height < 1) return 1;
                    kind = "region";
                }
                int stride = width * 4;
                int slotBytes = SlotMeta + stride * height;
                long bytes = HeaderSize + (long)slotBytes * slots;
                file = MemoryMappedFile.CreateOrOpen(name, bytes);
                view = file.CreateViewAccessor(0, bytes);
                WriteHeader(view, width, height, stride, slots, kind, windowId, pid, originX, originY, slotBytes);
                int stopped = 0;
                var waiter = new Thread(() =>
                {
                    try { Console.In.ReadLine(); }
                    catch (Exception) { }
                    Interlocked.Exchange(ref stopped, 1);
                });
                waiter.IsBackground = true;
                waiter.Start();
                var format = DirectXPixelFormat.B8G8R8A8UIntNormalized;
                byte[] previous = null;
                ulong seq = 0;
                long next = 0;
                long interval = Math.Max(1, 1000 / Math.Max(1, fps));
                using (var pool = Direct3D11CaptureFramePool.CreateFreeThreaded(SharedDevice(), format, 2, size))
                using (var session = pool.CreateCaptureSession(item))
                {
                    if (global::Windows.Foundation.Metadata.ApiInformation.IsPropertyPresent(
                            "Windows.Graphics.Capture.GraphicsCaptureSession", "IsCursorCaptureEnabled"))
                        session.IsCursorCaptureEnabled = false;
                    session.StartCapture();
                    var warmup = Stopwatch.StartNew();
                    while (seq == 0 && warmup.ElapsedMilliseconds < 60 && Volatile.Read(ref stopped) == 0)
                    {
                        using (var initial = pool.TryGetNextFrame())
                        {
                            if (initial == null)
                            {
                                Thread.Sleep(2);
                                continue;
                            }
                            if (initial.ContentSize.Width != size.Width || initial.ContentSize.Height != size.Height)
                                break;
                            byte[] pixels = Crop(initial, cropX, cropY, width, height);
                            long stamp = (DateTime.UtcNow - new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc)).Ticks * 100;
                            var dirty = Dirty(previous, pixels, width, height, stride);
                            seq++;
                            Publish(view, slots, slotBytes, stride, height, seq, stamp, dirty, pixels);
                            previous = pixels;
                            next = Environment.TickCount + interval;
                        }
                    }
                    Console.WriteLine("ready " + width + " " + height);
                    Console.Out.Flush();
                    while (Volatile.Read(ref stopped) == 0)
                    {
                        if (handle != IntPtr.Zero && (!IsWindow(handle) || IsIconic(handle)))
                        {
                            view.Write(76, 1u);
                            return 0;
                        }
                        long now = Environment.TickCount;
                        if (now < next)
                        {
                            Thread.Sleep(1);
                            continue;
                        }
                        using (var frame = pool.TryGetNextFrame())
                        {
                            if (frame == null)
                            {
                                Thread.Sleep(1);
                                continue;
                            }
                            if (frame.ContentSize.Width != size.Width || frame.ContentSize.Height != size.Height)
                            {
                                view.Write(76, 3u);
                                return 0;
                            }
                            byte[] pixels = Crop(frame, cropX, cropY, width, height);
                            next = now + interval;
                            long stamp = (DateTime.UtcNow - new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc)).Ticks * 100;
                            if (previous != null && Same(previous, pixels))
                            {
                                view.Write(40, seq);
                                view.Write(48, stamp);
                                continue;
                            }
                            var dirty = Dirty(previous, pixels, width, height, stride);
                            seq++;
                            Publish(view, slots, slotBytes, stride, height, seq, stamp, dirty, pixels);
                            previous = pixels;
                        }
                    }
                }
                view.Write(76, 1u);
                return 0;
            }
            catch (Exception)
            {
                return 1;
            }
            finally
            {
                if (view != null) view.Dispose();
                if (file != null) file.Dispose();
            }
        }

        static void WriteHeader(
            MemoryMappedViewAccessor view, int width, int height, int stride, int slots, string kind,
            ulong windowId, uint pid, double originX, double originY, int slotBytes)
        {
            uint code = kind == "desktop" ? 1u : kind == "app" ? 2u : kind == "window" ? 3u : 4u;
            view.Write(0, Magic);
            view.Write(4, 1u);
            view.Write(8, (uint)width);
            view.Write(12, (uint)height);
            view.Write(16, (uint)stride);
            view.Write(20, (uint)slots);
            view.Write(24, 1u);
            view.Write(28, code);
            view.Write(64, windowId);
            view.Write(72, pid);
            view.Write(80, originX);
            view.Write(88, originY);
            view.Write(96, 1d);
            view.Write(104, 1d);
            view.Write(112, (uint)slotBytes);
            view.Write(116, (uint)SlotMeta);
        }

        static byte[] Crop(Direct3D11CaptureFrame frame, int x, int y, int width, int height)
        {
            using (var bitmap = FrameBitmap(frame, Stopwatch.StartNew()))
            {
                var data = bitmap.LockBits(
                    new Rectangle(0, 0, bitmap.Width, bitmap.Height), ImageLockMode.ReadOnly, PixelFormat.Format32bppPArgb);
                try
                {
                    var pixels = new byte[width * height * 4];
                    for (int row = 0; row < height; row++)
                        Marshal.Copy(IntPtr.Add(data.Scan0, (y + row) * data.Stride + x * 4), pixels, row * width * 4, width * 4);
                    return pixels;
                }
                finally
                {
                    bitmap.UnlockBits(data);
                }
            }
        }

        static bool Same(byte[] left, byte[] right)
        {
            if (left.Length != right.Length) return false;
            for (int i = 0; i < left.Length; i++)
                if (left[i] != right[i]) return false;
            return true;
        }

        static int[] Dirty(byte[] previous, byte[] current, int width, int height, int stride)
        {
            if (previous == null) return new[] { 0, 0, width, height };
            int left = width, top = height, right = 0, bottom = 0;
            for (int y = 0; y < height; y++)
            {
                int row = y * stride;
                for (int x = 0; x < width; x++)
                {
                    int i = row + x * 4;
                    if (previous[i] == current[i] && previous[i + 1] == current[i + 1] &&
                        previous[i + 2] == current[i + 2] && previous[i + 3] == current[i + 3])
                        continue;
                    if (x < left) left = x;
                    if (y < top) top = y;
                    if (x + 1 > right) right = x + 1;
                    if (y + 1 > bottom) bottom = y + 1;
                }
            }
            if (right <= left || bottom <= top) return new[] { 0, 0, width, height };
            return new[] { left, top, right - left, bottom - top };
        }

        static void Publish(
            MemoryMappedViewAccessor view, int slots, int slotBytes, int stride, int height,
            ulong seq, long stamp, int[] dirty, byte[] pixels)
        {
            int index = (int)((seq - 1) % (ulong)slots);
            long offset = HeaderSize + (long)index * slotBytes;
            view.Write(offset, 1UL);
            view.Write(offset + 8, seq);
            view.Write(offset + 16, stamp);
            int count = dirty.Length / 4;
            if (count > MaxDirty) count = MaxDirty;
            view.Write(offset + 24, (uint)count);
            view.Write(offset + 28, 1u);
            for (int i = 0; i < count; i++)
            {
                view.Write(offset + 32 + i * 16, dirty[i * 4]);
                view.Write(offset + 36 + i * 16, dirty[i * 4 + 1]);
                view.Write(offset + 40 + i * 16, dirty[i * 4 + 2]);
                view.Write(offset + 44 + i * 16, dirty[i * 4 + 3]);
            }
            view.WriteArray(offset + SlotMeta, pixels, 0, pixels.Length);
            view.Write(offset, 2UL);
            view.Write(56, seq);
            view.Write(40, seq);
            view.Write(48, stamp);
            view.Write(32, seq);
        }
    }
}
