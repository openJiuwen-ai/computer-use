// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.IO.Pipes;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;

namespace ComputerUse.Windows
{
    static class WindowsPointerTests
    {
        static void Require(bool ok, string label)
        {
            if (!ok) throw new InvalidOperationException(label);
        }

        static void StallConsumer()
        {
            var ready = new ManualResetEvent(false);
            var resume = new ManualResetEvent(false);
            var closed = new ManualResetEvent(false);
            var received = new List<int>();
            var queue = AgentPointerReader.Start<int>(items =>
            {
                ready.Set();
                resume.WaitOne();
                received.AddRange(items);
                closed.Set();
            });
            Require(ready.WaitOne(2000), "reader not running");
            try
            {
                var writer = new Thread(() =>
                {
                    for (int i = 0; i < 100000; i++) queue.Post(i);
                    queue.Dispose();
                });
                writer.Start();
                Require(writer.Join(2000), "a stalled UI blocked publication or close");
            }
            finally { resume.Set(); }
            Require(closed.WaitOne(2000) && received.SequenceEqual(Enumerable.Range(0, 32)),
                    "a saturated mailbox must preserve the first 32 notifications");
            using (var failed = AgentPointerReader.Start<int>(items => { throw new IOException("no renderer"); }))
                failed.Post(1);
        }

        static void MailboxRecoversAfterSaturation()
        {
            var queue = new NativeMailbox<int>();
            for (int i = 0; i <= 32; i++) queue.Post(i);
            Require(queue.Read().First() == 0, "oldest notification lost");
            queue.Post(33);
            queue.Dispose();
            Require(queue.Read().SequenceEqual(Enumerable.Range(1, 31).Concat(new[] { 33 })),
                    "a free slot must accept the next notification");
        }

        static void CheckWorkerPipe()
        {
            string session = Guid.NewGuid().ToString("N"), operation = Guid.NewGuid().ToString("N");
            string name = "ComputerUse.Pointer." + AgentPointerFrame.Tag(session);
            using (var server = new NamedPipeServerStream(name, PipeDirection.In, 1))
            using (var activity = AgentPointerFeedback.Connect(session))
            {
                var point = new NativeActivity { Kind = "click", Operation = operation, X = 21, Y = 39, Count = 2 };
                activity.Post(point);
                server.WaitForConnection();
                using (var input = new StreamReader(server))
                {
                    string json = input.ReadLine();
                    Require(!json.Contains(session) && !json.Contains(operation), "unredacted token");
                    var frame = Wire.Serializer().Deserialize<AgentPointerFrame>(json);
                    Require(frame.Id == AgentPointerFrame.Tag(operation) && frame.X == 21 && frame.Y == 39
                            && frame.Pulse && frame.Count == 2, "lost worker cue");
                    // Stop consuming. Filling the pipe must never stall the synthetic input owner.
                    var writer = new Thread(() =>
                    {
                        for (int i = 0; i < 50000; i++)
                            activity.Post(point);
                    });
                    writer.Start();
                    Require(writer.Join(2000), "worker waited on an unread UI pipe");
                }
            }
        }

        static object Property(string name, object data)
        {
            return Wire.Obj("key", new[] { "windows.uia", name }, "value", Wire.Obj("data", data));
        }

        static AgentPointerFrame Begin(AgentPointerProjection scene, string operation, Dictionary<string, object> parameters)
        {
            var queue = new NativeMailbox<NativeActivity>();
            parameters["mode"] = "write";
            NativeActivity.Completed(queue, "begin", operation, parameters, null, null);
            queue.Dispose();
            return scene.Project(queue.Read().Single());
        }

        static void CheckIsolation()
        {
            foreach (var field in typeof(NativeActivity).GetFields(
                System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance))
                Require(field.FieldType.IsPrimitive || field.FieldType == typeof(string), "mutable activity reference");

            var queue = new NativeMailbox<NativeActivity>();
            var options = Wire.Obj("key", "ctrl+c", "text", "privateInput");
            var target = Wire.Obj("surface", "s", "node", "n");
            var parameters = Wire.Obj("target", target, "mode", "write", "intent", Wire.Obj("kind", "key", "parameters", options));
            NativeActivity.Completed(queue, "begin", "id", parameters, null, "privateWire");
            var receipt = Wire.Obj("errorCode", "execution_unknown", "dispatch", "partial");
            NativeActivity.Completed(queue, "execute", "id", null, receipt, "privateReceipt");
            var capture = Wire.Obj("kind", "capture", "binding", target, "image", "privateImage");
            NativeActivity.Completed(queue, "capture", "id", null, capture, "privateImage");
            options["key"] = "modified";
            target["surface"] = "moved";
            receipt["errorCode"] = null;
            queue.Dispose();
            var facts = queue.Read().ToArray();
            Require(facts.Length == 3 && facts[0].Shortcut == "ctrl+c" && facts[1].Kind == "cancel"
                    && facts[2].Surface == "s" && facts.All(f => f.Inspection == null), "shared reply or command");
            queue.Post(new NativeActivity { Kind = "late" });
        }

        static void CheckProjection()
        {
            var scene = new AgentPointerProjection();
            var window = Wire.Obj("handle", 112, "pid", 23, "started", "50000", "surface", "privateSurface",
                                  "name", "privateTitle");
            var capture = Wire.Obj("kind", "capture", "binding", Wire.Obj("surface", "privateSurface"));
            var checkpoint = new Dictionary<string, Dictionary<string, object>> { { "privateSurface", window } };
            var captured = new NativeMailbox<NativeActivity>();
            NativeActivity.Completed(captured, "capture", null, null, capture, "privateImage", checkpoint);
            captured.Dispose();
            window["handle"] = 115;
            var snapshot = captured.Read().Single();
            Require(snapshot.Inspection == null && scene.Project(snapshot).Window.Handle == 112,
                    "capture before inspection or retaining mutable checkpoint");
            window["handle"] = 112;
            var rect = Wire.Obj("fields", new object[] {
                new object[] { "x", Wire.Obj("data", 10) }, new object[] { "y", Wire.Obj("data", 20) },
                new object[] { "width", Wire.Obj("data", 100) }, new object[] { "height", Wire.Obj("data", 40) }
            });
            var row = Wire.Obj("kind", "element", "id", "privateNode", "properties", new object[] {
                Property("BoundingRectangle", rect), Wire.Obj("property", 0), Property("Name", "privateTitle")
            });
            var details = new object[] { new object[] { "surface", Wire.Obj("data", "privateSurface") } };
            var graph = Wire.Obj("kind", "observation", "nodes", new object[] { row }, "read", Wire.Obj("details", details),
                                 "propertyPool", new object[] { Property("ControlType", 50004) });
            var queue = new NativeMailbox<NativeActivity>();
            var line = Wire.Json(Wire.Obj("windowCheckpoint", new object[] { window }, "result", graph));
            NativeActivity.Completed(queue, "inspect", null, null, graph, line);
            queue.Dispose();
            row["id"] = "changed";
            Require(scene.Project(queue.Read().Single()).Window.Handle == 112, "frozen observation");
            row["id"] = "privateNode";
            var target = Wire.Obj("surface", "privateSurface", "node", "privateNode");
            foreach (string kind in new[] { "click", "insert", "replace", "paste", "key", "openMenu" })
            {
                var parameters = Wire.Obj("text", "privateInput", "key", "ctrl+c");
                var intent = Wire.Obj("kind", kind, "parameters", parameters);
                var cue = Begin(scene, "privateOperation", Wire.Obj("target", target, "intent", intent));
                string json = Wire.Json(cue);
                Require(!json.Contains("private") && !json.Contains("ctrl+c"), "payload leak");
                var value = Wire.Serializer().Deserialize<AgentPointerFrame>(json);
                Require(value.X == 60 && value.Y == 40 && value.Window.Pid == 23, "position");
                Require(value.Role == (kind == "key" ? "copy" : kind == "openMenu" ? "context-menu" : "text"), "role");
                Require(value.Pulse == (kind == "click"), "unexpected click");
                Require(scene.End(true).Id == cue.Id, "incorrect operation");
            }
            // Observe an element before the top-level window in the same graph. A subsequent
            // checkpoint after a move must not reinterpret the old screen point in the new frame.
            var outer = Wire.Obj("fields", new object[] {
                new object[] { "x", Wire.Obj("data", 20) }, new object[] { "y", Wire.Obj("data", -40) },
                new object[] { "width", Wire.Obj("data", 500) }, new object[] { "height", Wire.Obj("data", 300) }
            });
            var root = Wire.Obj("kind", "element", "id", "root", "properties", new object[] {
                Property("BoundingRectangle", outer), Property("NativeWindowHandle", 112)
            });
            graph["nodes"] = new object[] { row, root };
            scene.Observe(graph);
            scene.Checkpoint(new object[] { window });
            var write = Wire.Obj("kind", "insert", "parameters", Wire.Obj());
            var moved = Begin(scene, "moved", Wire.Obj("target", target, "intent", write));
            Require(moved.X == 40 && moved.Y == 80 && moved.Role == "text", "stale screen coordinates after move");
            var screen = new Rectangle(120, -40, 500, 300);
            moved = Wire.Serializer().Deserialize<AgentPointerFrame>(Wire.Json(moved));
            Require(AgentPointerDisplay.TargetPoint(moved, screen, true) == new PointF(40, 80),
                    "moved control should be visible 40 points from the left edge");
            var physical = new AgentPointerFrame { Kind = "move", X = 160, Y = 40 };
            Require(AgentPointerDisplay.TargetPoint(physical, screen, true) == new PointF(40, 80),
                    "worker dispatch is still in screen coordinates");
            Require(AgentPointerDisplay.TargetPoint(physical, screen, false) == new PointF(160, 40),
                    "desktop dispatch was translated");
            scene.End(true);
            // A window directory also identifies the root when UIA omitted its native handle.
            var surface = Wire.Obj("surface", "privateSurface", "node", "root");
            scene.Observe(Wire.Obj("kind", "surfaces", "surfaces", new object[] { surface }));
            root["properties"] = new object[] { Property("BoundingRectangle", outer) };
            scene.Observe(graph);
            var byRoot = Begin(scene, "root", Wire.Obj("target", target, "intent", write));
            Require(AgentPointerDisplay.TargetPoint(byRoot, screen, true) == new PointF(40, 80),
                    "window directory root lost");
            scene.End(true);
            Require(AgentPointerCursor.Resolve(null, "not-allowed", true, true, false, false, 2) == "no-drop", "rejection");
            var click = Wire.Obj("kind", "click", "parameters", Wire.Obj());
            var args = Wire.Obj("target", target, "intent", click);
            row["properties"] = new object[] {
                Property("BoundingRectangle", rect), Property("ControlType", 50029), Property("GridItem.Row", 0)
            };
            scene.Observe(graph);
            Require(Begin(scene, "row", args).Role == null, "a data item alone need not be a cell");
            row["properties"] = new object[] {
                Property("BoundingRectangle", rect), Property("GridItem.Row", 0), Property("GridItem.Column", 0)
            };
            scene.Observe(graph);
            Require(Begin(scene, "cell", args).Role == "cell", "grid coordinates");
            row["properties"] = new object[] {
                Property("BoundingRectangle", rect), Property("ControlType", 50000), Property("IsEnabled", false)
            };
            scene.Observe(graph);
            Require(Begin(scene, "button", args).Role == "not-allowed", "disabled control");
            Require(AgentPointerCursor.Resolve(null, null, false, false, false, true, 0) == "drop", "drop");
            Require(AgentPointerCursor.Resolve("link", null, false, false, false, false, .65) == "progress", "busy");
            Require(AgentPointerCursor.Resolve("text", null, false, false, false, false, 1.8) == "wait", "wait");
            foreach (string role in new[] { "copy", "zoom-in", "zoom-out", "context-menu", "help" })
                Require(AgentPointerCursor.Resolve(role, "link", false, false, false, false, 0) == role, "shortcut");
            foreach (string kind in new[] { "drag_move", "drag_end", "click" })
            {
                var intent = Wire.Obj("kind", kind, "parameters", Wire.Obj());
                var cue = Begin(scene, "op", Wire.Obj("target", target, "intent", intent));
                Require(cue.ContinuesHold == (kind != "click"), "stale hold");
            }
        }

        static void CheckGraphics()
        {
            var rules = AgentPointerRoles.Load();
            Require(rules.glyphs != null && rules.glyphs.Count == 30, "resources");
            using (var cursor = new AgentPointerCursor())
            foreach (float dpi in new[] { 1f, 1.25f, 1.5f, 2f })
            foreach (string name in rules.glyphs.Keys)
            {
                float scale = dpi * (float)AgentPointerAssets.DisplayScale;
                int side = (int)Math.Ceiling(AgentPointerArtwork.Bounds.Width * scale) + 1;
                using (var image = new Bitmap(side, side, PixelFormat.Format32bppPArgb))
                using (var g = Graphics.FromImage(image))
                {
                    g.TranslateTransform(side / 2f, side / 2f);
                    g.ScaleTransform(scale, scale);
                    Require(cursor.Draw(g, name, 2, false), "missing glyph " + name);
                    Require(image.GetPixel(side / 2, side / 2).A > 0, "transparent hotspot " + name);
                }
            }
        }

        delegate bool WindowCallback(IntPtr handle, IntPtr data);
        [DllImport("user32.dll")]
        static extern bool EnumWindows(WindowCallback callback, IntPtr data);

        static void CheckNoRendererWindows()
        {
            // Include hidden helpers: a stalled GDI+ window delays RawView, too.
            using (var self = Process.GetCurrentProcess())
            {
                bool complete = EnumWindows((handle, data) => Native.PID(handle) != self.Id, IntPtr.Zero);
                Require(complete, "renderer exposed a top-level HWND to desktop UI Automation");
            }
        }

        static void Main()
        {
            bool windows = Environment.OSVersion.Platform == PlatformID.Win32NT;
            if (windows) Require(AgentPointerRenderer.Initialize(), "renderer helpers not isolated");
            StallConsumer();
            MailboxRecoversAfterSaturation();
            CheckWorkerPipe();
            CheckProjection();
            CheckIsolation();
            CheckGraphics();
            if (windows) CheckNoRendererWindows();
            Console.WriteLine("Pointer mailbox, projected text/roles and 120 rendered symbols passed.");
        }
    }
}
