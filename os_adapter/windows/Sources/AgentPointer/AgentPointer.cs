// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Reflection;
using System.Threading;

namespace ComputerUse.Windows
{
    // The only driver-side entry points. No IPC, window queries, graph decoding
    // or UI callbacks on the request or held-input thread.
    internal sealed class AgentPointer : IDisposable
    {
        delegate AgentPointerFrame Project(AgentPointerProjection scene);
        readonly AgentPointerMailbox<Project> notices;
        volatile Process child;
        volatile bool closed;

        internal AgentPointer(string session)
        {
            notices = new AgentPointerMailbox<Project>(items => Reduce(session, items));
        }

        internal void Checkpoint(object rows)
        {
            notices.Post(scene => { scene.Checkpoint(rows); return null; });
        }

        internal void Begin(string operation, Dictionary<string, object> parameters)
        {
            notices.Post(scene => scene.Begin(operation, parameters));
        }

        internal void Observe(string method, object result)
        {
            notices.Post(scene => scene.Observe(method, result));
        }

        internal void Held(NativePointerPoint point, string phase)
        {
            notices.Post(scene => new AgentPointerFrame { Kind = phase, X = point.X, Y = point.Y, Physical = true });
        }

        internal void End(bool success = true)
        {
            notices.Post(scene => scene.End(success));
        }

        internal void Receipt(object result)
        {
            notices.Post(scene =>
            {
                var receipt = result as Dictionary<string, object>;
                object error;
                return receipt != null && receipt.TryGetValue("errorCode", out error) && error != null
                    ? new AgentPointerFrame { Kind = "cancel" } : null;
            });
        }

        internal void Cancel()
        {
            notices.Post(scene => new AgentPointerFrame { Kind = "cancel" });
        }

        // A stalled stdin pipe must never retain a queue of observation or capture replies.
        // Only compact display frames reach the I/O thread.
        void Reduce(string session, IEnumerable<Project> items)
        {
            var scene = new AgentPointerProjection();
            using (var frames = new AgentPointerMailbox<AgentPointerFrame>(queue => Forward(session, queue)))
                foreach (var item in items)
                {
                    if (closed) return;
                    AgentPointerFrame frame;
                    try { frame = item(scene); }
                    catch (Exception) { continue; }
                    if (frame != null) frames.Post(frame);
                }
        }

        void Forward(string session, IEnumerable<AgentPointerFrame> frames)
        {
            using (var process = new Process())
            {
                process.StartInfo = new ProcessStartInfo(Assembly.GetExecutingAssembly().Location,
                    "--agent-pointer " + AgentPointerFrame.Tag(session))
                {
                    CreateNoWindow = true, UseShellExecute = false, RedirectStandardInput = true,
                    RedirectStandardOutput = true, RedirectStandardError = true
                };
                foreach (var frame in frames)
                {
                    if (closed) return;
                    if (child == null)
                    {
                        if (frame.Kind == "cancel" || frame.Kind == "end") continue;
                        if (!process.Start()) return;
                        child = process;
                    }
                    process.StandardInput.WriteLine(Wire.Json(frame));
                    process.StandardInput.Flush();
                }
                if (child != null) process.StandardInput.Close();
            }
        }

        public void Dispose()
        {
            if (closed) return;
            closed = true;
            notices.Dispose();
            var process = child;
            if (process == null) return;
            try
            {
                ThreadPool.QueueUserWorkItem(unused =>
                {
                    try { if (!process.WaitForExit(500)) process.Kill(); }
                    catch (Exception) { }
                });
            }
            catch (Exception) { }
        }
    }
}
