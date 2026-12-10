// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;

namespace ComputerUse.Windows
{
    // The existing write runtime borrows this port. Its implementation owns
    // only the persistent input pair, never operation journals or observations.
    internal interface INativeHeldDrag
    {
        bool Admit(string kind, Dictionary<string, object> parameters, bool global, Request request);
        object Execute(string kind, Dictionary<string, object> parameters,
                       Dictionary<string, object> target, Request request);
        object State(Dictionary<string, object> parameters, Request request);
    }

    internal interface INativeAppHeldDrag : INativeHeldDrag
    {
        object ExecuteApp(string kind, Dictionary<string, object> parameters,
                          Dictionary<string, object> target, Dictionary<string, object> endpoint, Request request);
    }
    internal interface INativeAppDragEndpoints
    {
        Dictionary<string, object> Resolve(Dictionary<string, object> target,
                                            Dictionary<string, object> parameters, Request request);
    }
    internal interface INativeAppDragContext
    {
        NativePointerPoint Resume(Dictionary<string, object> endpoint, Request request);
    }
    // Only thrown after the addressed message API was entered without an
    // acknowledgement. It must not be treated like a pre-dispatch rejection.
    internal sealed class NativeAppDragUncertain : Failure
    {
        internal NativeAppDragUncertain() : base("execution_unknown", "directed mouse message did not acknowledge within 100 ms") { }
    }
    internal sealed class NativeAppDragPosition
    {
        NativePointerPoint screen;
        int rootX, rootY;
        // Conservative cleanup can precede the first prepared DOWN message.
        internal NativeAppDragPosition(int x, int y, NativePointerPoint initial)
        { rootX = x; rootY = y; screen = initial; }
        internal NativePointerPoint Resume(int x, int y)
        {
            screen = new NativePointerPoint(screen.X + x - rootX, screen.Y + y - rootY);
            rootX = x; rootY = y;
            return screen;
        }
        internal NativePointerPoint MessagePoint(NativePointerPoint point, bool up, int x, int y,
                                                Func<NativePointerPoint, NativePointerPoint> screenToClient)
        {
            // Child HWND motion cannot change the virtual pointer. Only an
            // original root translation carries its saved reference point.
            if (up) point = Resume(x, y);
            screen = point; rootX = x; rootY = y;
            return screenToClient(point);
        }
    }
    internal sealed class NativeDragRecipientGone : Failure
    {
        internal NativeDragRecipientGone() : base("stale_target", "original directed drag recipient disappeared") { }
    }

    internal sealed class NativeDragRequest
    {
        internal readonly string Id;
        internal readonly int X, Y, Timeout;
        internal static bool IsHeld(string kind)
        {
            return kind == "drag_begin" || kind == "drag_move" || kind == "drag_end";
        }
        internal NativeDragRequest(string kind, Dictionary<string, object> parameters, bool permitsElement = false)
        {
            string required = kind == "drag_begin" ? "gestureId,timeoutMs" : "gestureId";
            bool point = kind != "drag_end";
            Wire.Keys(parameters, required + (point && !permitsElement ? ",x,y" : ""),
                      point && permitsElement ? "x,y" : "");
            if (parameters.ContainsKey("x") != parameters.ContainsKey("y"))
                throw new Failure("invalid_request", "a drag point requires both coordinates");
            Id = Wire.Str(parameters, "gestureId");
            Guid id;
            if (!Guid.TryParse(Id, out id))
                throw new Failure("invalid_request", "gestureId must be a UUID");
            if (kind != "drag_end" && parameters.ContainsKey("x"))
            {
                X = (int)Math.Floor(Wire.Num(parameters, "x", Int32.MinValue, Int32.MaxValue));
                Y = (int)Math.Floor(Wire.Num(parameters, "y", Int32.MinValue, Int32.MaxValue));
            }
            if (kind == "drag_begin")
                Timeout = (int)Wire.Num(parameters, "timeoutMs", 1000, 60000, true);
        }
    }
}
