// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;

namespace ComputerUse.Windows
{
    // Runs in the existing UIA worker. Only validated scalar identity and
    // native-screen coordinates cross to the persistent input owner.
    internal sealed class NativeAppDragEndpoints : INativeAppDragEndpoints
    {
        readonly NativeReadStore windows;
        readonly NativeWindowsPointer pointer;
        internal NativeAppDragEndpoints(NativeReadStore windows, NativeWindowsPointer pointer)
        { this.windows = windows; this.pointer = pointer; }
        public Dictionary<string, object> Resolve(Dictionary<string, object> target,
            Dictionary<string, object> parameters, bool press, Request request)
        {
            var window = windows.Validate(target, request).Native;
            object pixel = parameters.ContainsKey("x") ? Wire.Obj("x", parameters["x"], "y", parameters["y"]) : null;
            var before = Native.Bounds(window.Handle);
            Window receiver = null;
            var point = press && target["node"] != null
                ? pointer.DragOrigin(target, request, out receiver)
                : pointer.Locate(target, pixel, request, directed: true);
            window.Validate();
            var after = Native.Bounds(window.Handle);
            if (before != after) throw new Failure("snapshot_expired", "directed window moved during point resolution");
            var endpoint = Wire.Obj("surface", target["surface"], "window", window.Handle.ToInt64().ToString(), "pid", window.Pid,
                "started", window.Started.ToString(), "x", point.X, "y", point.Y,
                "frame", Wire.Obj("x", after.X, "y", after.Y, "width", after.Width, "height", after.Height));
            if (receiver != null)
            {
                receiver.Validate();
                endpoint["recipient"] = Wire.Obj("handle", receiver.Handle.ToInt64().ToString(),
                    "pid", receiver.Pid, "started", receiver.Started.ToString());
            }
            return endpoint;
        }
    }
}
