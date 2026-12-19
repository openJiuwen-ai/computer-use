// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Reflection;

namespace ComputerUse.Windows
{
    internal sealed class AgentPointerRoles
    {
        public Dictionary<string, int[]> glyphs { get; set; }
        public Dictionary<string, string> intents { get; set; }
        public Dictionary<string, string> keys { get; set; }
        public Dictionary<string, string> elements { get; set; }

        internal static AgentPointerRoles Load()
        {
            try
            {
                using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("AgentPointer.roles.json"))
                using (var reader = new StreamReader(stream))
                    return Wire.Serializer().Deserialize<AgentPointerRoles>(reader.ReadToEnd());
            }
            catch (Exception) { return new AgentPointerRoles(); }
        }

        internal static string Lookup(Dictionary<string, string> map, object key)
        {
            string value;
            if (map == null || key == null) return null;
            string name = key.ToString();
            return map.TryGetValue(name, out value) || map.TryGetValue(name.ToLowerInvariant(), out value)
                ? value : null;
        }
    }

    // Private decoded data belongs to this relay alone.
    // The UI gets no application names, typed values, key codes or node references.
    internal sealed class AgentPointerProjection
    {
        sealed class Location
        {
            internal string Surface, Role;
            internal float X, Y;
            internal bool WindowLocal;
            internal double At;
        }

        readonly AgentPointerRoles roles = AgentPointerRoles.Load();
        readonly Dictionary<string, AgentPointerSurface> windows = new Dictionary<string, AgentPointerSurface>();
        readonly Dictionary<string, Location> nodes = new Dictionary<string, Location>();
        readonly Dictionary<string, string> roots = new Dictionary<string, string>();
        string operation, surface, intent, role;
        bool selected;
        int count;

        internal void Checkpoint(object rows)
        {
            windows.Clear();
            foreach (var row in Wire.Array(rows))
            {
                var item = Wire.Object(row);
                windows[(string)item["surface"]] = new AgentPointerSurface {
                    Handle = Convert.ToInt64(item["handle"]), Pid = Convert.ToUInt32(item["pid"]),
                    Started = Convert.ToInt64(item["started"])
                };
            }
        }

        static string Text(Dictionary<string, object> record, string key)
        {
            object value;
            return record.TryGetValue(key, out value) ? value as string : null;
        }

        AgentPointerSurface Window(string scope)
        {
            AgentPointerSurface result;
            return scope != null && windows.TryGetValue(scope, out result) ? result : null;
        }

        void Index(string scope, Dictionary<string, object> graph)
        {
            var pool = graph.ContainsKey("propertyPool") ? Wire.Array(graph["propertyPool"]) : null;
            var window = Window(scope);
            string root;
            roots.TryGetValue(scope, out root);
            var observed = new List<Location>();
            PointF? origin = null;
            double now = Wire.Now;
            foreach (var value in Wire.Array(graph["nodes"]).Take(4096))
            {
                var row = Wire.Object(value);
                if (!Equals(row["kind"], "element") || row["properties"] == null) continue;
                object rectangle = null, controlType = null, handle = null;
                bool offscreen = false, hasRect = false, disabled = false, gridRow = false, gridColumn = false;
                foreach (var entry in Wire.Array(row["properties"]))
                {
                    var property = NativeObservationGraph.PropertyRecord(entry, pool);
                    var key = Wire.Array(property["key"]);
                    if (!Equals(key[0], "windows.uia")) continue;
                    object data = property["value"] == null ? null : Wire.Object(property["value"])["data"];
                    if (Equals(key[1], "BoundingRectangle")) { hasRect = true; rectangle = data; }
                    if (Equals(key[1], "ControlType")) controlType = data;
                    if (Equals(key[1], "NativeWindowHandle")) handle = data;
                    if (Equals(key[1], "IsOffscreen")) offscreen = Equals(data, true);
                    if (Equals(key[1], "IsEnabled")) disabled = Equals(data, false);
                    if (Equals(key[1], "GridItem.Row")) gridRow = data is int && (int)data >= 0;
                    if (Equals(key[1], "GridItem.Column")) gridColumn = data is int && (int)data >= 0;
                }
                string id = (string)row["id"];
                if (!hasRect && !offscreen) continue;
                nodes.Remove(id);
                if (offscreen || rectangle == null) continue;
                var rect = Wire.Array(Wire.Object(rectangle)["fields"]).Select(Wire.Array)
                    .ToDictionary(item => (string)item[0], item => Convert.ToSingle(Wire.Object(item[1])["data"]));
                if (!(rect["width"] > 0 && rect["height"] > 0)) continue;
                if (id == root || (window != null && handle != null && Convert.ToInt64(handle) == window.Handle))
                    origin = new PointF(rect["x"], rect["y"]);
                if (nodes.Count >= 8192) nodes.Clear();
                var cue = AgentPointerRoles.Lookup(roles.elements, controlType);
                if (gridRow && gridColumn && cue == null) cue = "cell";
                if (disabled) cue = "not-allowed";
                nodes[id] = new Location {
                    X = rect["x"] + rect["width"] / 2, Y = rect["y"] + rect["height"] / 2,
                    Surface = scope, Role = cue, At = now
                };
                observed.Add(nodes[id]);
            }

            // Prefer the HWND's rectangle from this very UIA publication. For a subtree
            // without its root, sample once on this background relay, never at write time.
            if (observed.Count == 0 || window == null) return;
            if (!origin.HasValue)
            {
                try { origin = Native.Bounds(new IntPtr(window.Handle)).Location; }
                catch (Exception) { return; }
            }
            foreach (var location in observed)
            {
                location.X -= origin.Value.X;
                location.Y -= origin.Value.Y;
                location.WindowLocal = true;
            }
        }

        AgentPointerFrame Aim(string kind, string node)
        {
            var frame = new AgentPointerFrame { Kind = kind, Window = Window(surface), Role = role,
                Id = operation, Count = count };
            Location item;
            if (node != null && nodes.TryGetValue(node, out item) && item.Surface == surface &&
                frame.Window != null && Wire.Now - item.At <= 30000)
            {
                frame.WindowLocal = item.WindowLocal;
                frame.X = item.X;
                frame.Y = item.Y;
                frame.Role = role ?? item.Role;
                frame.Pulse = intent == "click" || intent == "scroll";
                selected = true;
            }
            return frame;
        }

        internal AgentPointerFrame Project(NativeActivity item)
        {
            if (item.Surface != null && item.Handle != 0)
                windows[item.Surface] = new AgentPointerSurface { Handle = item.Handle, Pid = item.Pid, Started = item.Started };
            switch (item.Kind)
            {
                case "inspect":
                    var message = Wire.Object(Wire.Serializer().DeserializeObject(item.Inspection));
                    if (message.ContainsKey("windowCheckpoint")) Checkpoint(message["windowCheckpoint"]);
                    return Observe(message["result"]);
                case "capture": return ObservedWindow(item.Surface);
                case "begin":
                    operation = AgentPointerFrame.Tag(item.Operation);
                    intent = item.Intent;
                    surface = item.Surface;
                    role = AgentPointerRoles.Lookup(roles.intents, intent);
                    if (intent == "key") role = AgentPointerRoles.Lookup(roles.keys, item.Shortcut);
                    selected = intent.StartsWith("drag_", StringComparison.Ordinal);
                    count = item.Count;
                    var frame = Aim("begin", selected ? null : item.Node);
                    frame.ContinuesHold = intent == "drag_move" || intent == "drag_end";
                    frame.Physical = item.Global;
                    frame.Button = item.Button ?? "left";
                    frame.Direction = item.Direction;
                    return frame;
                case "finish": return End(true);
                case "failed": return End(false);
                case "cancel": return new AgentPointerFrame { Kind = "cancel" };
                default: return new AgentPointerFrame { Kind = item.Kind, X = item.X, Y = item.Y, Physical = true };
            }
        }

        internal AgentPointerFrame Observe(object raw)
        {
            var result = Wire.Object(raw);
            var kind = Text(result, "kind");
            string scope;
            if (kind == "surfaces")
            {
                foreach (var row in Wire.Array(result["surfaces"]).Select(Wire.Object))
                {
                    if (roots.Count >= 8192) roots.Clear();
                    roots[(string)row["surface"]] = Text(row, "node");
                }
                return null;
            }
            if (kind == "observation")
            {
                var details = Wire.Array(Wire.Object(result["read"])["details"]).Select(Wire.Array);
                var entry = details.FirstOrDefault(item => Equals(item[0], "surface"));
                if (entry == null) return null;
                scope = Text(Wire.Object(entry[1]), "data");
                if (scope == null) return null;
                Index(scope, result);
            }
            else if (kind == "inputContext" && operation != null && !selected)
            {
                var binding = Wire.Object(result["binding"]);
                if (Text(binding, "surface") != surface) return null;
                string node = Text(binding, "node");
                if (node == null && (role == "text" || intent == "focus" || intent == "key"))
                {
                    var input = Wire.Object(result["input"]);
                    node = Text(input, "editor") ?? Text(input, "focusedNode");
                }
                return node == null ? null : Aim("aim", node);
            }
            else return null;
            return ObservedWindow(scope);
        }

        AgentPointerFrame ObservedWindow(string scope)
        {
            var window = Window(scope);
            return window == null ? null : new AgentPointerFrame { Kind = "observe", Window = window };
        }

        internal AgentPointerFrame End(bool success)
        {
            if (operation == null) return null;
            var frame = new AgentPointerFrame { Kind = success ? "end" : "failed", Id = operation };
            operation = null;
            return frame;
        }
    }
}
