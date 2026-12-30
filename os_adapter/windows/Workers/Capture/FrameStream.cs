// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO.MemoryMappedFiles;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.WindowsRuntime;
using System.Threading;
using System.Threading.Tasks;
using Windows.Graphics.Capture;
using Windows.Graphics.DirectX;
using Windows.Graphics.Imaging;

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
        static extern IntPtr MonitorFromPoint(Point point, uint flags);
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

        // A checkpoint can arrive between draining the pool and waiting.
        // Keep that wakeup without making a callback touch the pool or ring.
        sealed class FrameWake
        {
            readonly object gate = new object();
            bool ready;

            internal void Signal()
            {
                lock (gate)
                {
                    ready = true;
                    Monitor.Pulse(gate);
                }
            }

            internal void Wait(int milliseconds)
            {
                lock (gate)
                {
                    if (!ready) Monitor.Wait(gate, milliseconds);
                    ready = false;
                }
            }
        }

        static int StreamFrames()
        {
            MemoryMappedFile file = null;
            MemoryMappedViewAccessor view = null;
            Direct3D11CaptureFrame pending = null;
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
                bool screenCopy = kind == "desktop" && handle == IntPtr.Zero && regionW == 0 && regionH == 0
                    && p.ContainsKey("screenCopy") && Equals(p["screenCopy"], true);
                GraphicsCaptureItem item;
                IntPtr monitor = IntPtr.Zero;
                var area = Rectangle.Empty;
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
                    monitor = p.ContainsKey("monitorX")
                        ? MonitorFromPoint(new Point(Convert.ToInt32(p["monitorX"]), Convert.ToInt32(p["monitorY"])), 0)
                        : MonitorFromWindow(GetDesktopWindow(), 1);
                    var info = new MonitorInfo { Size = Marshal.SizeOf(typeof(MonitorInfo)) };
                    if (!GetMonitorInfo(monitor, ref info)) return 1;
                    area = info.Monitor.Value;
                    originX = info.Monitor.Left;
                    originY = info.Monitor.Top;
                    item = screenCopy ? null : MonitorItem(monitor);
                }
                var size = screenCopy ? default(global::Windows.Graphics.SizeInt32) : item.Size;
                int cropX = 0, cropY = 0;
                int width = screenCopy ? area.Width : size.Width;
                int height = screenCopy ? area.Height : size.Height;
                if (regionW > 0 && regionH > 0)
                {
                    cropX = Math.Max(0, regionX);
                    cropY = Math.Max(0, regionY);
                    width = Math.Min(regionW, width - cropX);
                    height = Math.Min(regionH, height - cropY);
                    originX += cropX;
                    originY += cropY;
                    if (width < 1 || height < 1) return 1;
                    kind = "region";
                }
                int stride = checked(width * 4);
                int slotBytes = checked(SlotMeta + stride * height);
                long bytes = HeaderSize + (long)slotBytes * slots;
                int stopped = 0;
                long requested = 0;
                var wake = new FrameWake();
                var waiter = new Thread(() =>
                {
                    try
                    {
                        string line;
                        long mark;
                        while ((line = Console.In.ReadLine()) != null && long.TryParse(line, out mark))
                        {
                            // Only this thread posts checkpoints. A retry from a slower
                            // reader must not replace a newer request awaiting capture.
                            if (mark > Interlocked.Read(ref requested))
                            {
                                Interlocked.Exchange(ref requested, mark);
                                wake.Signal();
                            }
                        }
                    }
                    catch (System.IO.IOException) { } // Parent pipe closed.
                    finally { Interlocked.Exchange(ref stopped, 1); wake.Signal(); }
                });
                waiter.IsBackground = true;
                waiter.Start();

                if (screenCopy)
                {
                    file = MemoryMappedFile.CreateNew(name, bytes);
                    view = file.CreateViewAccessor(0, bytes);
                    WriteHeader(view, width, height, stride, slots, kind, windowId, pid, originX, originY, slotBytes);
                    return CopyDesktop(view, monitor, area, fps, slots, slotBytes, ref stopped, ref requested);
                }
                var format = DirectXPixelFormat.B8G8R8A8UIntNormalized;
                byte[] previous = null;
                var pixels = new byte[stride * height];
                ulong seq = 0;
                long last = 0;
                var interval = Stopwatch.Frequency / Math.Max(1, fps);
                using (var pool = Direct3D11CaptureFramePool.CreateFreeThreaded(SharedDevice(), format, 2, size))
                using (var session = pool.CreateCaptureSession(item))
                {
                    pool.FrameArrived += (sender, args) => wake.Signal();
                    StartFrames(session);
                    // A blocked WGC startup can outlive termination of this process.
                    // Leave the subscription name free for the replacement producer.
                    file = MemoryMappedFile.CreateOrOpen(name, bytes);
                    view = file.CreateViewAccessor(0, bytes);
                    WriteHeader(view, width, height, stride, slots, kind, windowId, pid, originX, originY, slotBytes);
                    var warmup = Stopwatch.StartNew();
                    long next = Stopwatch.GetTimestamp();
                    bool ready = false;
                    while (Volatile.Read(ref stopped) == 0)
                    {
                        if (!ready && (seq != 0 || warmup.ElapsedMilliseconds >= 60))
                        {
                            Console.WriteLine("ready " + width + " " + height);
                            Console.Out.Flush();
                            ready = true;
                        }
                        if (handle != IntPtr.Zero && (!IsWindow(handle) || IsIconic(handle)))
                        {
                            view.Write(76, 1u);
                            return 0;
                        }
                        // A full WGC pool retains old frames. Drain it between
                        // publications, keeping the last sample if changes stop.
                        pending = Newest(pool, pending);
                        var mark = Interlocked.Exchange(ref requested, 0);
                        long now = Stopwatch.GetTimestamp();
                        if (now < next && mark <= last)
                        {
                            int left = (int)Math.Ceiling(1000.0 * (next - now) / Stopwatch.Frequency);
                            wake.Wait(Math.Min(15, left));
                            continue;
                        }
                        // WGC may stop producing entirely on a static display.
                        // Only a new sample can advance the confirmation time.
                        var current = pending;
                        pending = null;
                        bool needProbe = mark > last && handle == IntPtr.Zero &&
                            (current == null || current.SystemRelativeTime.Ticks * 100 < mark);
                        if (needProbe && current != null) current.Dispose();
                        using (var probe = needProbe
                            ? Direct3D11CaptureFramePool.CreateFreeThreaded(SharedDevice(), format, 1, size) : null)
                        using (var pulse = probe == null ? null : probe.CreateCaptureSession(item))
                        using (var frame = pulse == null ? current : Sample(probe, pulse, mark))
                        {
                            if (frame == null)
                            {
                                wake.Wait(15);
                                continue;
                            }
                            if (frame.ContentSize.Width != size.Width || frame.ContentSize.Height != size.Height)
                            {
                                view.Write(76, 3u);
                                return 0;
                            }
                            long captured = frame.SystemRelativeTime.Ticks * 100;
                            if (captured <= last) continue;
                            long stamp = FrameUtc(captured);
                            ReadPixels(frame, pixels, cropX, cropY, stride, height);
                            // Early confirmations must not push the regular schedule
                            // out. Resume from now after a long idle period.
                            if (now >= next)
                                next = now > next + interval ? now + interval : next + interval;
                            last = captured;
                            var dirty = Dirty(previous, pixels, width, height, stride);
                            if (dirty == null)
                            {
                                Confirm(view, seq, stamp, captured, false);
                                continue;
                            }
                            seq++;
                            Publish(view, slots, slotBytes, seq, stamp, captured, dirty, pixels);
                            var spare = previous;
                            previous = pixels;
                            pixels = spare ?? new byte[stride * height];
                        }
                    }
                }
                view.Write(76, 1u);
                return 0;
            }
            catch (Exception)
            {
                if (view != null) view.Write(76, 1u);
                return 1;
            }
            finally
            {
                if (pending != null) pending.Dispose();
                if (view != null) view.Dispose();
                if (file != null) file.Dispose();
            }
        }

        static bool SameDesktop(IntPtr monitor, Rectangle area)
        {
            var info = new MonitorInfo { Size = Marshal.SizeOf(typeof(MonitorInfo)) };
            return GetMonitorInfo(monitor, ref info) && info.Monitor.Value == area;
        }

        // Use the SDK desktop screenshot transport on the same physical
        // monitor as WGC. Publish only complete, freshly copied pixels.
        static int CopyDesktop(MemoryMappedViewAccessor view, IntPtr monitor, Rectangle area,
                               int fps, int slots, int slotBytes, ref int stopped, ref long requested)
        {
            int stride = checked(area.Width * 4);
            byte[] previous = null;
            var pixels = new byte[checked(stride * area.Height)];
            ulong seq = 0;
            long next = 0, last = 0;
            long interval = Stopwatch.Frequency / Math.Max(1, fps);
            while (Volatile.Read(ref stopped) == 0)
            {
                long now = Stopwatch.GetTimestamp();
                if (now < next && Interlocked.Read(ref requested) <= last)
                {
                    Thread.Sleep(1);
                    continue;
                }
                if (!SameDesktop(monitor, area))
                {
                    view.Write(76, 3u);
                    return 0;
                }
                // Timestamp the start of the copy, never its completion. A
                // checkpoint crossed by the copy still needs a later sample.
                last = QpcNanoseconds(now);
                long stamp = FrameUtc(last);
                var pinned = GCHandle.Alloc(pixels, GCHandleType.Pinned);
                try
                {
                    using (var image = new Bitmap(area.Width, area.Height, stride,
                        PixelFormat.Format32bppRgb, pinned.AddrOfPinnedObject()))
                    using (var graphics = Graphics.FromImage(image))
                        graphics.CopyFromScreen(area.Location, Point.Empty, area.Size);
                }
                finally { pinned.Free(); }
                if (!SameDesktop(monitor, area))
                {
                    view.Write(76, 3u);
                    return 0;
                }
                next = now + interval;
                var dirty = Dirty(previous, pixels, area.Width, area.Height, stride);
                if (dirty == null)
                {
                    Confirm(view, seq, stamp, last, false);
                    continue;
                }
                Publish(view, slots, slotBytes, ++seq, stamp, last, dirty, pixels);
                var spare = previous;
                previous = pixels;
                pixels = spare ?? new byte[pixels.Length];
                if (seq == 1)
                {
                    Console.WriteLine("ready " + area.Width + " " + area.Height);
                    Console.Out.Flush();
                }
            }
            view.Write(76, 1u);
            return 0;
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

        [DllImport("kernel32.dll")]
        static extern void GetSystemTimePreciseAsFileTime(out long fileTime);

        static long FrameUtc(long captured)
        {
            // SystemRelativeTime is the compositor's QPC timestamp. Charging
            // readback, comparison or publication time to it admits old pixels.
            long utc;
            GetSystemTimePreciseAsFileTime(out utc);
            var qpcNs = QpcNanoseconds(Stopwatch.GetTimestamp());
            return (utc - 116444736000000000L) * 100 - (qpcNs - captured);
        }

        static long QpcNanoseconds(long ticks)
        {
            return ticks / Stopwatch.Frequency * 1000000000L +
                ticks % Stopwatch.Frequency * 1000000000L / Stopwatch.Frequency;
        }

        static void StartFrames(GraphicsCaptureSession session)
        {
            if (global::Windows.Foundation.Metadata.ApiInformation.IsPropertyPresent(
                    "Windows.Graphics.Capture.GraphicsCaptureSession", "IsCursorCaptureEnabled"))
                session.IsCursorCaptureEnabled = false;
            session.StartCapture();
        }

        static Direct3D11CaptureFrame Newest(Direct3D11CaptureFramePool pool, Direct3D11CaptureFrame pending)
        {
            // At most two frames can have queued during readback.
            for (int i = 0; i < 2; i++)
            {
                var frame = pool.TryGetNextFrame();
                if (frame == null) break;
                if (pending != null) pending.Dispose();
                pending = frame;
            }
            return pending;
        }

        static Direct3D11CaptureFrame Sample(
            Direct3D11CaptureFramePool pool, GraphicsCaptureSession session, long checkpoint)
        {
            var wake = new FrameWake();
            pool.FrameArrived += (sender, args) => wake.Signal();
            StartFrames(session);
            var timer = Stopwatch.StartNew();
            while (timer.ElapsedMilliseconds < 120)
            {
                var frame = pool.TryGetNextFrame();
                if (frame != null)
                {
                    if (frame.SystemRelativeTime.Ticks * 100 >= checkpoint) return frame;
                    frame.Dispose();
                }
                wake.Wait(15);
            }
            return null;
        }

        [ComImport, Guid("5B0D3235-4DBA-4D44-865E-8F1D0E4FD04D")]
        [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IMemoryBufferByteAccess
        {
            void GetBuffer(out IntPtr data, out uint capacity);
        }

        static SoftwareBitmap Readback(Direct3D11CaptureFrame frame)
        {
            var copy = SoftwareBitmap.CreateCopyFromSurfaceAsync(frame.Surface, BitmapAlphaMode.Premultiplied);
            try
            {
                // A polling sleep can cost an entire scheduler tick even
                // when GPU readback finished in a fraction of that time.
                var completion = new TaskCompletionSource<bool>();
                copy.Completed = (work, status) => completion.TrySetResult(true);
                if (!completion.Task.Wait(2000))
                {
                    copy.Cancel();
                    throw new TimeoutException("frame readback timed out");
                }
                return copy.GetResults();
            }
            finally { copy.Close(); }
        }

        static void ReadPixels(Direct3D11CaptureFrame frame, byte[] pixels, int x, int y, int stride, int height)
        {
            using (var bitmap = Readback(frame))
            using (var buffer = bitmap.LockBuffer(BitmapBufferAccessMode.Read))
            using (var reference = buffer.CreateReference())
            {
                IntPtr data;
                uint capacity;
                ((IMemoryBufferByteAccess)reference).GetBuffer(out data, out capacity);
                var plane = buffer.GetPlaneDescription(0);
                int start = checked(plane.StartIndex + y * plane.Stride + x * 4);
                if (data == IntPtr.Zero || start < 0 || plane.Stride < x * 4 + stride ||
                    (long)start + (height - 1L) * plane.Stride + stride > capacity)
                    throw new InvalidOperationException("readback size mismatch");
                if (plane.Stride == stride)
                    Marshal.Copy(IntPtr.Add(data, start), pixels, 0, pixels.Length);
                else
                    for (int row = 0; row < height; row++)
                        Marshal.Copy(IntPtr.Add(data, checked(start + row * plane.Stride)), pixels, row * stride, stride);
            }
        }

        [DllImport("msvcrt.dll", CallingConvention = CallingConvention.Cdecl)]
        static extern int memcmp(IntPtr left, IntPtr right, UIntPtr count);

        static int[] Dirty(byte[] previous, byte[] current, int width, int height, int stride)
        {
            if (previous == null) return new[] { 0, 0, width, height };
            int left = width, top = height, right = 0, bottom = 0;
            var before = GCHandle.Alloc(previous, GCHandleType.Pinned);
            var after = GCHandle.Alloc(current, GCHandleType.Pinned);
            try
            {
                var a = before.AddrOfPinnedObject();
                var b = after.AddrOfPinnedObject();
                for (int y = 0; y < height; y++)
                {
                    int row = y * stride;
                    if (memcmp(IntPtr.Add(a, row), IntPtr.Add(b, row), (UIntPtr)stride) == 0) continue;
                    if (y < top) top = y;
                    bottom = y + 1;
                    int start = 0, end = stride;
                    while (start < left * 4 && previous[row + start] == current[row + start]) start++;
                    while (end > right * 4 && previous[row + end - 1] == current[row + end - 1]) end--;
                    left = start / 4;
                    right = (end + 3) / 4;
                }
            }
            finally
            {
                before.Free();
                after.Free();
            }
            return bottom == 0 ? null : new[] { left, top, right - left, bottom - top };
        }

        static void Confirm(MemoryMappedViewAccessor view, ulong seq, long stamp, long captured, bool changed)
        {
            // Keep both time bases paired with this version, even on static frames.
            view.Write(40, 0UL);
            view.Write(48, stamp);
            view.Write(120, captured);
            if (changed) view.Write(144, captured);
            view.Write(40, seq);
        }

        static void Publish(
            MemoryMappedViewAccessor view, int slots, int slotBytes,
            ulong seq, long stamp, long captured, int[] dirty, byte[] pixels)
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
            // Framework's SafeBuffer.WriteArray marshals each element. This
            // zero-offset view remains owned by this thread through publication.
            long address = view.SafeMemoryMappedViewHandle.DangerousGetHandle().ToInt64() + offset + SlotMeta;
            Marshal.Copy(pixels, 0, new IntPtr(address), pixels.Length);
            view.Write(offset, 2UL);
            view.Write(56, seq);
            Confirm(view, seq, stamp, captured, true);
            view.Write(32, seq);
        }
    }
}
