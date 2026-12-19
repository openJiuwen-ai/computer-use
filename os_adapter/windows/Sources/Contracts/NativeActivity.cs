// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Concurrent;
using System.Collections.Generic;

namespace ComputerUse.Windows
{
    // A producer owns only a bounded, nonblocking queue. No provider objects,
    // mutable command/receipt dictionaries or executable delegates cross it.
    internal sealed class NativeMailbox<T> : IDisposable
    {
        readonly BlockingCollection<T> items = new BlockingCollection<T>(32);
        internal IEnumerable<T> Read() { return items.GetConsumingEnumerable(); }

        internal void Post(T item)
        {
            // On .NET Framework even a zero-timeout TryAdd can spin when full.
            // Drop optional updates early. TryAdd still handles concurrent writers.
            if (items.IsAddingCompleted || items.Count >= items.BoundedCapacity) return;
            try { items.TryAdd(item, 0); }
            catch (InvalidOperationException) { } // Concurrent retirement loses the notification.
        }

        public void Dispose() { items.CompleteAdding(); }
    }

    // Value copy on enqueue. Only inspections reuse a serialized worker reply.
    // Other methods publish selected scalars, never a screenshot or inserted text.
    internal struct NativeActivity
    {
        internal string Kind, Operation, Intent, Surface, Node, Button, Direction, Shortcut, Inspection;
        internal int X, Y, Count;
        internal bool Global;
        internal long Handle, Started;
        internal uint Pid;

        static string Text(Dictionary<string, object> data, string key)
        {
            object value;
            return data.TryGetValue(key, out value) ? value as string : null;
        }

        internal static void Completed(NativeMailbox<NativeActivity> events, string method, string operation,
                                       Dictionary<string, object> parameters, object result, string line,
                                       Dictionary<string, Dictionary<string, object>> windows = null)
        {
            if (events == null) return;
            try
            {
                var item = new NativeActivity { Kind = method };
                if (method == "begin")
                {
                    if (!Equals(parameters["mode"], "write")) return;
                    var target = Wire.Object(parameters["target"]);
                    if (target.ContainsKey("application")) return;
                    var intent = Wire.Object(parameters["intent"]);
                    var options = Wire.Object(intent["parameters"]);
                    item.Operation = operation;
                    item.Intent = Text(intent, "kind");
                    item.Surface = Text(target, "surface");
                    item.Node = Text(target, "node");
                    item.Global = target.ContainsKey("global");
                    item.Button = Text(options, "button");
                    item.Direction = Text(options, "direction");
                    item.Count = options.ContainsKey("count") ? Convert.ToInt32(options["count"]) : 1;
                    string key = item.Intent == "key" ? Text(options, "key") : null;
                    if (key != null && key.Length > 1) item.Shortcut = key;
                }
                else if (method == "inspect") item.Inspection = line;
                else if (method == "capture")
                {
                    var capture = Wire.Object(result);
                    if (!Equals(Text(capture, "kind"), "capture")) return;
                    item.Surface = Text(Wire.Object(capture["binding"]), "surface");
                }
                else if (method == "execute")
                {
                    object error;
                    var receipt = result as Dictionary<string, object>;
                    if (receipt == null || !receipt.TryGetValue("errorCode", out error) || error == null) return;
                    item.Kind = "cancel";
                }
                else if (method != "finish") return;
                Dictionary<string, object> window;
                if (item.Surface != null && windows != null && windows.TryGetValue(item.Surface, out window))
                {
                    item.Handle = Convert.ToInt64(window["handle"]);
                    item.Pid = Convert.ToUInt32(window["pid"]);
                    item.Started = Convert.ToInt64(window["started"]);
                }
                events.Post(item);
            }
            catch (Exception) { } // Missing optional facts never invalidate a completed operation.
        }
    }
}
