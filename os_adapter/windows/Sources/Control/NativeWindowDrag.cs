// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;

namespace ComputerUse.Windows
{
    // A one-shot gesture uses the same stable owner as begin_drag. Only the UIA
    // worker resolves the original node identities and capture coordinates.
    internal sealed class NativeWindowDrag
    {
        readonly Dictionary<string, object> from, to, startPixel, endPixel;

        static Dictionary<string, object> Endpoint(Dictionary<string, object> scope, object raw,
                                                    out Dictionary<string, object> pixel)
        {
            var value = Wire.Object(raw);
            if (value.ContainsKey("element"))
            {
                Wire.Keys(value, "element");
                var binding = NativeBinding.Resolve(value["element"], Wire.Str(scope, "session"));
                foreach (string key in new[] { "instance", "surface", "rootWindow" })
                    if (!Equals(scope[key], binding[key]))
                        throw new Failure("stale_target", "both drag endpoints must retain the original window");
                if (binding["node"] == null) throw new Failure("invalid_request", "drag endpoint requires an element");
                pixel = Wire.Obj();
                return binding;
            }
            Wire.Keys(value, "x,y");
            if (scope["capture"] == null) throw new Failure("invalid_request", "drag pixels require their original image");
            Wire.Num(value, "x", 0, 4096);
            Wire.Num(value, "y", 0, 4096);
            pixel = value;
            return scope;
        }

        internal NativeWindowDrag(Dictionary<string, object> scope, Dictionary<string, object> intent)
        {
            var p = Wire.Object(intent["parameters"]);
            if (p.ContainsKey("from"))
            {
                Wire.Keys(p, "from,to");
                from = Endpoint(scope, p["from"], out startPixel);
                to = Endpoint(scope, p["to"], out endPixel);
                if (scope["node"] != null && !NativeWriteOperation.Same(scope, from))
                    throw new Failure("stale_target", "the pressed element differs from the original binding");
            }
            else
            {
                NativePointer.ValidateParameters(intent, false);
                if (scope["capture"] == null) throw new Failure("invalid_request", "drag pixels require their original image");
                from = to = scope;
                startPixel = Wire.Obj("x", p["fromX"], "y", p["fromY"]);
                endPixel = Wire.Obj("x", p["toX"], "y", p["toY"]);
            }
        }

        internal static object Inspect(NativeWriteOperation op, Dictionary<string, object> target, string[] within, Request r)
        {
            r.Check();
            if (!NativeWriteOperation.Same(op.Original, target) || within.Length != 0)
                throw new Failure("invalid_request", "drag cannot rebind its endpoints");
            return NativeWindowPoint.Offer(op, new NativeInputContract {
                Id = "primitive:" + Guid.NewGuid().ToString("N"), Unit = "pointer_sequence", Supported = true,
                Target = target, Within = within, WindowDrag = new NativeWindowDrag(target, op.Intent)
            }, r);
        }

        internal Dictionary<string, object> Resolve(INativeAppDragEndpoints resolver, Request request,
                                                    out Dictionary<string, object> parameters)
        {
            // Resolve the drop location first. Only DOWN must establish an
            // input receiver, and it is the last UIA lookup before the lease.
            var end = resolver.Resolve(to, endPixel, false, request);
            var start = resolver.Resolve(from, startPixel, true, request);
            foreach (string key in new[] { "window", "pid", "started", "surface" })
                if (!Equals(start[key], end[key]))
                    throw new Failure("stale_target", "the drag endpoints now belong to different windows");
            // The two lookups may straddle a translation. The endpoint
            // contracts carry screen coordinates and their own frame origins.
            var a = Wire.Object(start["frame"]);
            var b = Wire.Object(end["frame"]);
            if (!Equals(a["width"], b["width"]) || !Equals(a["height"], b["height"]))
                throw new Failure("snapshot_expired", "window resized during drag endpoint resolution");
            int x = NativeAppDragPosition.Translate((int)end["x"], (int)b["x"], (int)a["x"]);
            int y = NativeAppDragPosition.Translate((int)end["y"], (int)b["y"], (int)a["y"]);
            if (Equals(start["x"], x) && Equals(start["y"], y))
                throw new Failure("input_unavailable", "the resolved drag endpoints coincide");
            parameters = Wire.Obj("gestureId", Guid.NewGuid().ToString("D"),
                                  "x", start["x"], "y", start["y"], "toX", x, "toY", y,
                                  "timeoutMs", Math.Max(1000, Math.Min(60000, (int)(request.Deadline - Wire.Now))));
            return start;
        }
    }
}
