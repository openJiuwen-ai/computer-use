// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Pipes;
using System.Security.Cryptography;
using System.Text;
using System.Threading;

namespace ComputerUse.Windows
{
    // Only the subscriber starts threads. A failed or stalled subscriber cannot
    // call back into the producer, its input owner or the driver's stdout.
    internal static class AgentPointerReader
    {
        internal static NativeMailbox<T> Start<T>(Action<IEnumerable<T>> consume)
        {
            try
            {
                if (Environment.GetEnvironmentVariable("COMPUTER_USE_POINTER") == "0") return null;
                var events = new NativeMailbox<T>();
                new Thread(() =>
                {
                    try { consume(events.Read()); }
                    catch (Exception) { }
                    finally { events.Dispose(); }
                }) { IsBackground = true, Name = "Pointer notices" }.Start();
                return events;
            }
            catch (Exception) { return null; }
        }
    }

    // Only these anonymous display values cross the process boundary.
    internal sealed class AgentPointerFrame
    {
        public string Kind { get; set; }
        public string Id { get; set; }
        public string Role { get; set; }
        public string Button { get; set; }
        public string Direction { get; set; }
        public int Count { get; set; }
        public bool Physical { get; set; }
        public bool Drag { get; set; }
        public bool ContinuesHold { get; set; }
        public bool Pulse { get; set; }
        public bool WindowLocal { get; set; }
        public float? X { get; set; }
        public float? Y { get; set; }
        public AgentPointerSurface Window { get; set; }

        internal static string Tag(string value)
        {
            using (var sha = SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(value)), 0, 16).Replace("-", "");
        }
    }

    internal sealed class AgentPointerSurface
    {
        public long Handle { get; set; }
        public uint Pid { get; set; }
        public long Started { get; set; }
    }

    // Independent from the worker's stdout and process control. Only positions
    // and gesture hints travel from the worker directly to the UI.
    internal static class AgentPointerFeedback
    {
        internal static NativeMailbox<NativeActivity> Connect(string session)
        {
            return AgentPointerReader.Start<NativeActivity>(frames =>
            {
                string pipe = "ComputerUse.Pointer." + AgentPointerFrame.Tag(session);
                using (var stream = frames.GetEnumerator())
                {
                    if (!stream.MoveNext()) return;
                    using (var channel = new NamedPipeClientStream(".", pipe, PipeDirection.Out))
                    {
                        channel.Connect(5000);
                        using (var writer = new StreamWriter(channel, new UTF8Encoding(false)) { AutoFlush = true })
                            do
                            {
                                var item = stream.Current;
                                writer.WriteLine(Wire.Json(new AgentPointerFrame {
                                    Kind = "move", Id = AgentPointerFrame.Tag(item.Operation),
                                    X = item.X, Y = item.Y, Pulse = item.Kind == "click", Count = item.Count,
                                    Drag = item.Kind == "drag", Physical = true
                                }));
                            } while (stream.MoveNext());
                    }
                }
            });
        }
    }
}
