// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.IO.Pipes;
using System.Security.Cryptography;
using System.Text;
using System.Threading;

namespace ComputerUse.Windows
{
    // Neither end has a return channel. The driver publishes into a bounded
    // mailbox. Only its background consumer can touch a file, pipe or process.
    internal sealed class AgentPointerMailbox<T> : IDisposable
    {
        readonly BlockingCollection<T> items = new BlockingCollection<T>(32);
        volatile bool closed;

        internal AgentPointerMailbox(Action<IEnumerable<T>> consume)
        {
            try
            {
                if (Environment.GetEnvironmentVariable("COMPUTER_USE_POINTER") == "0")
                {
                    closed = true;
                    return;
                }
                new Thread(() =>
                {
                    try { consume(items.GetConsumingEnumerable()); }
                    catch (Exception) { }
                    finally { closed = true; }
                }) { IsBackground = true, Name = "Pointer notices" }.Start();
            }
            catch (Exception) { closed = true; }
        }

        internal void Post(T item)
        {
            if (closed) return;
            try { items.TryAdd(item, 0); }
            catch (Exception) { }
        }

        public void Dispose()
        {
            closed = true;
            try { items.CompleteAdding(); }
            catch (Exception) { }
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
        static AgentPointerMailbox<AgentPointerFrame> output;

        internal static IDisposable Connect(string session)
        {
            return output = new AgentPointerMailbox<AgentPointerFrame>(frames =>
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
                                var frame = stream.Current;
                                frame.Id = AgentPointerFrame.Tag(frame.Id);
                                writer.WriteLine(Wire.Json(frame));
                            } while (stream.MoveNext());
                    }
                }
            });
        }

        internal static void Point(string operation, NativePointerPoint point, bool pulse, int count, bool dragging)
        {
            if (output != null)
                output.Post(new AgentPointerFrame { Kind = "move", Id = operation, X = point.X, Y = point.Y,
                    Pulse = pulse, Count = count, Drag = dragging, Physical = true });
        }
    }
}
