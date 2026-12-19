// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;

namespace ComputerUse.Windows
{
    // Actual shared owner/bridge/operation spine with a controlled directed
    // port. These are mechanism tests, not evidence of real HWND delivery.
    internal static class AppHeldDragTests
    {
        static void Check(bool value, string detail) { if (!value) throw new Exception(detail); }
        static Request R(CancellationToken token = default(CancellationToken)) { return new Request(token, 5000, false); }
        static Dictionary<string, object> Target(string session = "s", string window = "w")
        { return Wire.Obj("session", session, "instance", "i", "rootWindow", window, "surface", window, "node", null, "capture", "c"); }
        static Dictionary<string, object> P(string id, int x = 10, int timeout = 2000)
        { return Wire.Obj("gestureId", id, "x", x, "y", 40, "timeoutMs", timeout); }
        static Dictionary<string, object> Move(string id, int x = 30)
        { return Wire.Obj("gestureId", id, "x", x, "y", 40); }
        static Dictionary<string, object> State(INativeHeldDrag owner, string id)
        { return Wire.Object(owner.State(Wire.Obj("gestureId", id), R())); }
        sealed class Input : INativeDragInput
        {
            internal readonly List<NativePointerEvent> Events = new List<NativePointerEvent>();
            internal bool Gone, UncertainDown, UncertainUp, Unavailable, FailScreen;
            internal Action Moving;
            internal int Releases, Thread;
            internal NativeAppDragPosition Position;
            internal NativePointerPoint LastMessagePoint;
            internal bool MoveRootBeforeDown;
            internal int RootX, RootY;
            sealed class Lease : IDisposable
            {
                readonly Input input;
                internal Lease(Input input) { this.input = input; }
                public void Dispose() { Check(input.Thread == System.Threading.Thread.CurrentThread.ManagedThreadId, "lease owner changed"); input.Releases++; }
            }
            public IDisposable Acquire(Request r) { Thread = System.Threading.Thread.CurrentThread.ManagedThreadId; return new Lease(this); }
            public void RequireIdle(Request r) { r.Check(); RequireDesktop(); }
            public void RequireDesktop() { if (Gone) throw new NativeDragRecipientGone(); if (Unavailable) throw new Failure("input_unavailable", "lifetime tracking unavailable"); }
            public NativeCaptureGeometry Screen(NativePointerPoint[] points, Request r)
            { RequireDesktop(); if (FailScreen) throw new Failure("snapshot_expired", "step resolution failed"); return new NativeCaptureGeometry(0, 0, 1, 1, 1); }
            public int Send(NativePointerEvent[] values)
            {
                RequireDesktop();
                foreach (var value in values)
                {
                    Check(value.Flags == 1 || value.Flags == 2 || value.Flags == 4, "directed route used normalized global input");
                    if (Position != null)
                    {
                        if (value.Flags == 2 && MoveRootBeforeDown)
                        {
                            RootX += 20; RootY += 30;
                            throw new Failure("snapshot_expired", "root moved before DOWN coordinate preparation");
                        }
                        LastMessagePoint = Position.MessagePoint(new NativePointerPoint(value.X, value.Y),
                            value.Flags == 4, RootX, RootY, point => point);
                    }
                    Events.Add(value);
                    if (value.Flags == 4 && UncertainUp) throw new NativeAppDragUncertain();
                    if (value.Flags == 2 && UncertainDown) throw new Failure("execution_unknown", "unconfirmed directed down");
                    if (value.Flags == 1 && Moving != null) Moving();
                }
                return values.Length;
            }
        }
        static NativeDragSession Owner(Input input)
        { return new NativeDragSession(() => null, (endpoint, r) => input); }
        static Dictionary<string, object> Send(INativeAppHeldDrag owner, string kind, Dictionary<string, object> p,
            Dictionary<string, object> target = null, Request r = null)
        { return Wire.Object(owner.ExecuteApp(kind, p, target ?? Target(), Wire.Obj(), r ?? R())); }
        internal static void Run()
        {
            var input = new Input();
            using (var owner = Owner(input))
            {
                string id = Guid.NewGuid().ToString();
                Check(Send(owner, "drag_begin", P(id))["errorCode"] == null, "app begin should work with global input disabled");
                Check(input.Events.Count == 1 && input.Events[0].Flags == 2, "app begin must send only addressed DOWN");
                Check((string)State(owner, id)["scope"] == "app", "app state scope missing");
                var wrong = Send(owner, "drag_move", Move(id), Target(window: "different"));
                Check((string)wrong["dispatch"] == "notDispatched" && input.Events.Count == 1 &&
                    (string)State(owner, id)["state"] == "holding", "wrong-window request changed original pair");
                Check(Send(owner, "drag_move", Move(id, 36))["errorCode"] == null, "directed move failed");
                Check(input.Events.Last().X == 36, "directed screen coordinate was normalized");
                Check((string)Send(owner, "drag_end", Wire.Obj("gestureId", id))["dispatch"] == "dispatched", "explicit up missing");
                int count = input.Events.Count;
                Check((string)Send(owner, "drag_end", Wire.Obj("gestureId", id))["dispatch"] == "notDispatched" &&
                    count == input.Events.Count, "duplicate end replayed UP");
                Check((string)State(owner, id)["releaseDispatch"] == "dispatched" && input.Releases == 1, "release state/lease differs");
            }
            input = new Input();
            using (var owner = Owner(input))
            {
                string id = Guid.NewGuid().ToString();
                Send(owner, "drag_begin", P(id, timeout: 1000));
                Thread.Sleep(1150);
                Check((string)State(owner, id)["state"] == "expired" && input.Events.Count == 2, "directed deadline did not independently release");
            }
            input = new Input();
            using (var owner = Owner(input))
            {
                string id = Guid.NewGuid().ToString();
                var events = owner.Activity = new NativeMailbox<NativeActivity>();
                Send(owner, "drag_begin", P(id)); input.Gone = true;
                var end = Send(owner, "drag_end", Wire.Obj("gestureId", id));
                Check((string)end["dispatch"] == "notDispatched" && (string)end["confirmation"] == "confirmed", "lost receiver fabricated UP");
                Check((string)State(owner, id)["releaseDispatch"] == "notDispatched" && input.Events.Count == 1 && input.Releases == 1,
                    "lost receiver retargeted or kept lease");
                events.Dispose();
                Check(events.Read().Select(item => item.Kind).SequenceEqual(new[] { "press", "recipientGone" }),
                      "a vanished drag receiver generated a successful release cue");
            }
            input = new Input();
            using (var owner = Owner(input))
            using (var cancel = new CancellationTokenSource())
            {
                string id = Guid.NewGuid().ToString(); Send(owner, "drag_begin", P(id));
                input.Moving = cancel.Cancel;
                var move = Send(owner, "drag_move", Move(id, 200), r: R(cancel.Token));
                Check((string)move["dispatch"] == "partial" && (string)move["errorCode"] == "cancelled", "cancel lost dispatched prefix");
                Check(input.Events.Last().Flags == 4 && (string)State(owner, id)["endReason"] == "cancelled", "cancel cleanup not paired");
            }
            input = new Input { UncertainDown = true };
            using (var owner = Owner(input))
            {
                var begin = Send(owner, "drag_begin", P(Guid.NewGuid().ToString()));
                Check((string)begin["dispatch"] != "notDispatched" && (string)begin["errorCode"] == "execution_unknown" &&
                    input.Events.Last().Flags == 4, "uncertain down lost effect or skipped directed cleanup");
            }
            input = new Input();
            using (var owner = Owner(input))
            {
                Send(owner, "drag_begin", P(Guid.NewGuid().ToString()));
                owner.Stop("connection_closed");
                Check(input.Events.Last().Flags == 4 && input.Releases == 1, "disconnect did not release original pair");
            }
            input = new Input();
            var uncertain = Owner(input);
            try
            {
                string id = Guid.NewGuid().ToString(); Send(uncertain, "drag_begin", P(id, timeout: 1000)); input.UncertainUp = true;
                var end = Send(uncertain, "drag_end", Wire.Obj("gestureId", id));
                Check((string)end["dispatch"] == "unknown" && (string)end["cleanup"] == "failed" &&
                    (string)State(uncertain, id)["state"] == "unknown" && State(uncertain, id)["releaseDispatch"] == null,
                    "unconfirmed UP incorrectly reported no input or complete cleanup");
                Check(input.Events.Count(e => e.Flags == 4) == 1, "uncertain UP was immediately replayed");
                Thread.Sleep(1300);
                Send(uncertain, "drag_end", Wire.Obj("gestureId", id));
                Check(input.Events.Count(e => e.Flags == 4) == 1, "deadline or explicit retry replayed uncertain UP");
            }
            finally
            {
                try { uncertain.Dispose(); } catch (Failure e) { Check(e.Code == "execution_unknown", "unexpected shutdown failure"); }
            }
            Check(input.Events.Count(e => e.Flags == 4) == 1 && input.Releases == 1,
                "shutdown replayed uncertain UP or failed to contain lease");
            input = new Input();
            using (var owner = Owner(input))
            {
                string id = Guid.NewGuid().ToString(); Send(owner, "drag_begin", P(id)); input.Unavailable = true;
                Send(owner, "drag_end", Wire.Obj("gestureId", id));
                Check(input.Events.Count == 1, "lost lifetime tracking dispatched UP");
                input.Unavailable = false;
                Check((string)Send(owner, "drag_end", Wire.Obj("gestureId", id))["dispatch"] == "dispatched",
                    "pre-dispatch failure incorrectly latched uncertain UP");
            }
            input = new Input();
            using (var owner = Owner(input))
            {
                string id = Guid.NewGuid().ToString(); Send(owner, "drag_begin", P(id)); input.FailScreen = true;
                var result = Send(owner, "drag_move", Move(id));
                var effects = (List<object>)Wire.Object(result["impact"])["effects"];
                Check((string)result["dispatch"] == "partial" && (string)Wire.Object(effects[0])["state"] == "notInvoked" &&
                    (string)Wire.Object(effects[1])["state"] == "invoked", "cleanup UP fabricated a move input effect");
            }
            Coordinates();
            InitialCleanupPosition();
            Bridge();
            Console.WriteLine("Windows App held owner: 12 scenarios passed; controlled ports, not real desktop acceptance.");
        }
        static void Coordinates()
        {
            var position = new NativeAppDragPosition(50, 60, new NativePointerPoint(200, 220));
            int childX = 100, childY = 120;
            Func<NativePointerPoint, NativePointerPoint> map = screen =>
                new NativePointerPoint(screen.X - childX, screen.Y - childY);
            position.MessagePoint(new NativePointerPoint(200, 220), false, 50, 60, map);
            childX += 30; childY += 20; // the same child moves while handling MOVE
            var resumed = position.Resume(50, 60);
            Check(resumed.X == 200 && resumed.Y == 220, "child motion moved virtual pointer");
            var up = position.MessagePoint(new NativePointerPoint(0, 0), true, 50, 60, map);
            Check(up.X == 70 && up.Y == 80, "UP retained stale child coordinates");
            childX += 10; childY += 15; // independent root translation
            resumed = position.Resume(60, 75);
            Check(resumed.X == 210 && resumed.Y == 235, "root translation lost reference point");
            up = position.MessagePoint(new NativePointerPoint(0, 0), true, 60, 75, map);
            Check(up.X == 70 && up.Y == 80, "root translation was applied twice");
        }
        static void InitialCleanupPosition()
        {
            var input = new Input { Position = new NativeAppDragPosition(50, 60, new NativePointerPoint(200, 220)),
                RootX = 50, RootY = 60, MoveRootBeforeDown = true };
            using (var owner = Owner(input))
            {
                var point = P(Guid.NewGuid().ToString(), 200);
                point["y"] = 220;
                var result = Send(owner, "drag_begin", point);
                Check((string)result["errorCode"] == "snapshot_expired" && (string)result["cleanup"] == "complete",
                    "pre-DOWN geometry failure lost cleanup facts");
                Check(input.Events.Count == 1 && input.Events[0].Flags == 4, "preflight failure sent a DOWN");
                Check(input.LastMessagePoint.X == 220 && input.LastMessagePoint.Y == 250,
                    "first cleanup UP used the default origin instead of the retained virtual point");
            }
        }
        sealed class Endpoints : INativeAppDragEndpoints
        {
            public Dictionary<string, object> Resolve(Dictionary<string, object> target, Dictionary<string, object> p, Request r)
            { return Wire.Obj("x", p["x"], "y", p["y"]); }
        }
        static void Bridge()
        {
            var input = new Input(); string session = Guid.NewGuid().ToString(), id = Guid.NewGuid().ToString();
            using (var owner = Owner(input))
            using (var bridge = new NativeDragBridge(owner, session, false))
            {
                bridge.Grant(0, R());
                var proxy = new NativeDragProxy(bridge.Name, session);
                var writer = new NativeExecution(null, heldDrag: proxy, appDrag: new Endpoints());
                Check(writer.Capabilities.Contains("nativeAppHeldDragV1"), "qualified endpoint capability missing");
                var target = Target(session);
                var intent = Wire.Obj("kind", "drag_begin", "parameters", P(id));
                var runtime = new NativeRuntime(session, null, writer, null, heldDrag: proxy);
                var begun = Wire.Object(runtime.Perform("begin", Wire.Obj("mode", "write", "target", target, "intent", intent), R()));
                var command = Wire.Obj("operation", begun["operation"], "step", 1, "command",
                    Wire.Obj("kind", "app_drag", "primitiveId", "app_drag", "target", target, "foreground", false));
                var result = Wire.Object(runtime.Perform("execute", command, R()));
                runtime.Perform("execute", command, R());
                runtime.Perform("finish", Wire.Obj("operation", begun["operation"]), R());
                Check((string)result["dispatch"] == "dispatched" && input.Events.Count == 1, "real private app bridge failed");
                Send(proxy, "drag_end", Wire.Obj("gestureId", id), target);
                Check(input.Events.Last().Flags == 4, "private bridge release failed");
            }
        }
    }
}
