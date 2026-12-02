// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
using System;
using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using Windows.Graphics.Capture;
using Windows.Graphics.DirectX;

namespace ComputerUse.Windows
{
    internal static partial class CaptureWorker
    {
        static int StreamPreview()
        {
            try
            {
                var p = Wire.Object(Wire.Serializer().DeserializeObject(Console.ReadLine()));
                var handle = new IntPtr(Convert.ToInt64(p["handle"]));
                uint pid;
                GetWindowThreadProcessId(handle, out pid);
                if (pid != Convert.ToUInt32(p["pid"])) return 1;
                using (var owner = Process.GetProcessById((int)pid))
                using (var socket = new TcpClient())
                {
                    if (owner.StartTime.ToUniversalTime().Ticks != Int64.Parse((string)p["started"])) return 1;
                    var item = WindowItem(handle);
                    int closed = 0;
                    item.Closed += (sender, arg) => Interlocked.Exchange(ref closed, 1);
                    Console.WriteLine("bound");
                    Console.Out.Flush();
                    string authorization = Console.ReadLine();
                    if (authorization == null || Volatile.Read(ref closed) != 0) return 1;
                    p = Wire.Object(Wire.Serializer().DeserializeObject(authorization));
                    socket.Connect(IPAddress.Loopback, Convert.ToInt32(p["port"]));
                    socket.SendTimeout = 2000;
                    var net = socket.GetStream();
                    var header = Encoding.ASCII.GetBytes(p["key"] + "\n" +
                        Convert.ToBase64String(Encoding.UTF8.GetBytes((string)p["name"])) + "\n");
                    net.Write(header, 0, header.Length);
                    while (IsIconic(handle))
                    {
                        if (Volatile.Read(ref closed) != 0 || owner.HasExited || !IsWindow(handle)) return 0;
                        Thread.Sleep(120);
                    }
                    var size = item.Size;
                    var geometry = new NativeCaptureGeometry(0, 0, size.Width, size.Height, 800);
                    var format = DirectXPixelFormat.B8G8R8A8UIntNormalized;
                    using (var pool = Direct3D11CaptureFramePool.CreateFreeThreaded(SharedDevice(), format, 2, size))
                    using (var session = pool.CreateCaptureSession(item))
                    {
                        if (global::Windows.Foundation.Metadata.ApiInformation.IsPropertyPresent(
                                "Windows.Graphics.Capture.GraphicsCaptureSession", "IsCursorCaptureEnabled"))
                            session.IsCursorCaptureEnabled = false;
                        session.StartCapture();
                        bool blank = false;
                        while (Volatile.Read(ref closed) == 0 && !owner.HasExited && IsWindow(handle))
                        {
                            Thread.Sleep(120);
                            if (IsIconic(handle))
                            {
                                if (!blank) net.Write(new byte[4], 0, 4);
                                blank = true;
                                continue;
                            }
                            if (blank)
                            {
                                // Discard buffers queued before minimization. Only frames
                                // from the restored compositor surface can clear the blank.
                                size = item.Size;
                                geometry = new NativeCaptureGeometry(0, 0, size.Width, size.Height, 800);
                                pool.Recreate(SharedDevice(), format, 2, size);
                                blank = false;
                                continue;
                            }
                            var resized = false;
                            using (var frame = pool.TryGetNextFrame())
                            {
                                if (frame == null) continue;
                                resized = size.Width != frame.ContentSize.Width || size.Height != frame.ContentSize.Height;
                                size = frame.ContentSize;
                                if (!resized)
                                {
                                    byte[] jpeg = PreviewJpeg(frame, geometry);
                                    if (Volatile.Read(ref closed) != 0 || IsIconic(handle)) continue;
                                    var prefix = BitConverter.GetBytes(IPAddress.HostToNetworkOrder(jpeg.Length));
                                    net.Write(prefix, 0, prefix.Length);
                                    net.Write(jpeg, 0, jpeg.Length);
                                }
                            }
                            if (resized)
                            {
                                geometry = new NativeCaptureGeometry(0, 0, size.Width, size.Height, 800);
                                pool.Recreate(SharedDevice(), format, 2, size);
                            }
                        }
                    }
                }
                return 0;
            }
            catch (Exception) { return 1; }
        }
    }
}
