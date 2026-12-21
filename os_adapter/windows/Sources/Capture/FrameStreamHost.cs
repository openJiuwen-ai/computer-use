// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;

namespace ComputerUse.Windows
{
    // Owns one capture worker. The worker writes the ring; this process only
    // resolves the window and starts or stops that worker.
    internal sealed class FrameStreamHost
    {
        NativeChildProcess worker;
        Dictionary<string, object> started;

        internal object Run(Dictionary<string, object> parameters)
        {
            string action = Wire.Str(parameters, "action");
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
                throw new Failure("invalid_request", "frame stream action must be start or stop");
            Stop();
            string kind = Wire.Str(parameters, "kind");
            string name = Wire.Str(parameters, "name");
            int fps = (int)Wire.Num(parameters, "fps", 1, 60, true);
            var request = Wire.Obj("name", name, "kind", kind, "fps", fps, "slots", 3);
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
            worker = new NativeChildProcess("--frame-stream", exe);
            worker.Send(request);
            string ready = worker.Poll(4000);
            if (ready == null || !ready.StartsWith("ready ", StringComparison.Ordinal))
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

        internal void Stop()
        {
            if (worker == null) return;
            worker.Stop(500);
            worker.Dispose();
            worker = null;
            started = null;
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
