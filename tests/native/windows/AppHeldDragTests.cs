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
        class Input : INativeDragInput
        {
            internal readonly List<NativePointerEvent> Events = new List<NativePointerEvent>();
            internal readonly List<double> Deadlines = new List<double>();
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
            public int Send(NativePointerEvent[] values, Request request)
            {
                Deadlines.Add(request == null ? Double.PositiveInfinity : request.Deadline);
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
        sealed class CapturedInput : Input, INativePointerEntry, INativeAppDragReservation
        {
            public void Reserve(Request request, int duration) { request.Check(); }
            public bool TakenOver { get { return false; } }
            public bool CancelPair() { throw new Exception("normal drag must release"); }
            internal bool NativeCapture;
            public string HandoffEffect { get { return "invoked"; } }
            public string EntryEffect { get { return NativeCapture ? null : "invoked"; } }
        }
        sealed class TimedOutRelease : Input, INativeAppInputOwner
        {
            internal int Cancels;
            public bool TakenOver { get { return false; } }
            public bool CancelPair() { Cancels++; return true; }
        }
        static NativeDragSession Owner(Input input)
        { return new NativeDragSession(() => null, (endpoint, r) => input); }
        static Dictionary<string, object> Send(INativeAppHeldDrag owner, string kind, Dictionary<string, object> p,
            Dictionary<string, object> target = null, Request r = null)
        { return Wire.Object(owner.ExecuteApp(kind, p, target ?? Target(), Wire.Obj(), r ?? R())); }
        internal static void Run()
        {
            Input input = new CapturedInput();
            using (var owner = Owner(input))
            {
                var p = P(Guid.NewGuid().ToString());
                p["toX"] = 66; p["toY"] = 42;
                Check(owner.Admit("drag", p, false, R()), "the stable owner must hold the one-shot lease");
                var receipt = Send(owner, "drag", p);
                Check(Equals(receipt["dispatch"], "dispatched") && input.Events.First().Flags == 2 &&
                    input.Events.Last().Flags == 4 && input.Events.Last().X == 66 && input.Releases == 1,
                    "one-shot drag must use addressed down, movement and exactly one paired release");
                Check(Wire.Array(receipt["preparation"]).SequenceEqual(new object[] { "dragHandoff", "localMouseEntry" }),
                    "drag must expose the handoff display, capture and hover as preparation");
                var effects = Wire.Array(Wire.Object(receipt["impact"])["effects"]).Select(Wire.Object).ToArray();
                Check(effects.Length == 3 && Equals(effects[0]["mechanism"], "dragHandoff") &&
                      Equals(effects[0]["state"], "invoked") && Equals(effects[1]["mechanism"], "SetCapture + WM_MOUSEMOVE"),
                      "the handoff display was missing from the order of effects");
            }
            input = new CapturedInput { NativeCapture = true };
            using (var owner = Owner(input))
            {
                var p = P(Guid.NewGuid().ToString());
                p["toX"] = 66; p["toY"] = 42;
                var receipt = Send(owner, "drag", p);
                Check(receipt.ContainsKey("preparation") &&
                    Wire.Array(receipt["preparation"]).SequenceEqual(new object[] { "dragHandoff" }),
                    "a drag relying on application capture must report its handoff without claiming hover preparation");
                var effects = Wire.Array(Wire.Object(receipt["impact"])["effects"]).Select(Wire.Object).ToArray();
                Check(effects.Length == 2 && Equals(effects[0]["mechanism"], "dragHandoff") &&
                      Equals(effects[1]["stage"], "input"), "handoff-only receipt lost the actual preparation order");
            }
            input = new Input();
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
                Send(owner, "drag_begin", P(id)); input.Gone = true;
                var end = Send(owner, "drag_end", Wire.Obj("gestureId", id));
                Check((string)end["dispatch"] == "notDispatched" && (string)end["confirmation"] == "confirmed", "lost receiver fabricated UP");
                Check((string)State(owner, id)["releaseDispatch"] == "notDispatched" && input.Events.Count == 1 && input.Releases == 1,
                    "lost receiver retargeted or kept lease");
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
            var timedOut = new TimedOutRelease { UncertainUp = true };
            var guarded = Owner(timedOut);
            try
            {
                var id = Guid.NewGuid().ToString();
                Send(guarded, "drag_begin", P(id));
                var result = Send(guarded, "drag_end", Wire.Obj("gestureId", id));
                var status = State(guarded, id);
                Check(Equals(result["dispatch"], "unknown") && Equals(result["cleanup"], "complete") &&
                      timedOut.Cancels == 1 && timedOut.Releases == 1 && Equals(status["state"], "unknown") &&
                      status["releaseDispatch"] == null, "uncertain UP must clean the reservation and retain uncertainty");
                Check(!guarded.Admit("click", Wire.Obj(), false, R()), "a confirmed cancellation blocked unrelated input");
                Send(guarded, "drag_end", Wire.Obj("gestureId", id));
                Check(timedOut.Events.Count(e => e.Flags == 4) == 1, "repeated release sent UP after cancellation");
            }
            finally { try { guarded.Dispose(); } catch (Failure) { } }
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
            var deleted = new Directed();
            using (var owner = Owner(deleted))
            {
                string id = Guid.NewGuid().ToString();
                Send(owner, "drag_begin", P(id));
                deleted.Gone = true;
                Send(owner, "drag_end", Wire.Obj("gestureId", id));
                Check(deleted.Cancelled == 1 && deleted.Releases == 1 && deleted.Events.Count == 1 &&
                    Equals(State(owner, id)["releaseDispatch"], "notDispatched"),
                    "a destroyed child left its directed pair in the sender");
            }
            Takeover();
            ChangedDuringTakeover();
            StepBudget();
            Coordinates();
            DirectedWindowPixels();
            InitialCleanupPosition();
            Bridge();
            Console.WriteLine("Windows App held owner and coordinate checks passed.");
        }
        sealed class Directed : Input, INativeAppInputOwner
        {
            internal volatile bool User;
            internal readonly ManualResetEventSlim Closed = new ManualResetEventSlim();
            internal int Cancelled;
            public bool TakenOver { get { return User; } }
            internal bool LostCaptureIdentity;
            public bool CancelPair() { Cancelled++; Closed.Set(); return !LostCaptureIdentity; }
        }
        static void ChangedDuringTakeover()
        {
            var input = new Directed { LostCaptureIdentity = true };
            using (var owner = Owner(input))
            {
                string id = Guid.NewGuid().ToString();
                Send(owner, "drag_begin", P(id, timeout: 10000));
                input.User = true;
                Check(input.Closed.Wait(1200), "did not end the original reservation");
                var state = State(owner, id);
                Check(Equals(state["state"], "unknown") && Equals(state["releaseDispatch"], "notDispatched"),
                    "a capture transfer at activation was reported as a confirmed cancellation");
                var end = Send(owner, "drag_end", Wire.Obj("gestureId", id));
                Check(Equals(end["errorCode"], "execution_unknown") && Equals(end["dispatch"], "notDispatched")
                      && Equals(end["cleanup"], "failed") && input.Events.Count == 1 && input.Cancelled == 1
                      && input.Releases == 1, "a retry did not preserve the capture uncertainty or repeated input");
                input.User = input.LostCaptureIdentity = false;
                var fresh = Guid.NewGuid().ToString();
                Send(owner, "drag_begin", P(fresh));
                Send(owner, "drag_end", Wire.Obj("gestureId", fresh));
                Check(input.Events.Count == 3 && input.Releases == 2 && input.Cancelled == 1,
                      "an ended reservation blocked the next independent pair");
            }
        }
        static void StepBudget()
        {
            var input = new Directed();
            using (var owner = Owner(input))
            {
                string id = Guid.NewGuid().ToString();
                var start = new Request(CancellationToken.None, 4000);
                Send(owner, "drag_begin", P(id, timeout: 8000), r: start);
                var move = new Request(CancellationToken.None, 2000);
                Send(owner, "drag_move", Move(id, 60), r: move);
                var end = new Request(CancellationToken.None, 500);
                Send(owner, "drag_end", Wire.Obj("gestureId", id), r: end);
                Check(input.Deadlines.Count >= 3 && input.Deadlines.First() == start.Deadline &&
                    input.Deadlines.Skip(1).Take(input.Deadlines.Count - 2).All(value => value == move.Deadline) &&
                    input.Deadlines.Last() == end.Deadline,
                    "a held input event did not receive the budget of its own call");
            }
        }
        static void Takeover()
        {
            foreach (bool moving in new[] { false, true })
            {
                var input = new Directed();
                using (var owner = Owner(input))
                {
                    string id = Guid.NewGuid().ToString();
                    Send(owner, "drag_begin", P(id, timeout: 10000));
                    if (moving)
                    {
                        input.Moving = () => input.User = true;
                        var moved = Send(owner, "drag_move", Move(id, 150));
                        Check(Equals(moved["dispatch"], "partial") && moved["errorCode"] != null,
                              "drag after takeover should retain its accepted prefix");
                    }
                    else input.User = true;
                    Check(input.Closed.Wait(1200), "held pointer ignored user takeover while waiting for the next RPC");
                    var state = State(owner, id);
                    Check(Equals(state["state"],"released") && Equals(state["endReason"],"user_takeover")
                        && Equals(state["releaseDispatch"], "notDispatched"), "takeover reported a fabricated UP");
                    Check(Equals(Send(owner, "drag_end", Wire.Obj("gestureId",id))["dispatch"], "notDispatched")
                        && input.Events.Count == (moving ? 2 : 1) && input.Cancelled == 1 && input.Releases == 1,
                        "a stale client resumed or replayed a relinquished button");
                }
            }
        }
        static void DirectedWindowPixels()
        {
            var display = new NativeCaptureGeometry(0, 0, 800, 600, 800);
            var image = new NativeCaptureGeometry(100, 100, 300, 200, 300);
            var capture = new NativePointerCapture(Target(), image, display, "primary", new[] { display });
            var moved = new NativeCapturedWindowFrame(-120, -60, 300, 200);
            var start = capture.Point(20, 30);
            var client = NativeCapturedPointerFrame.Project(capture, moved, start, directed: true);
            Check(client.X == -100 && client.Y == -30, "a directed window pixel was clipped to the display");
            try
            {
                NativeCapturedPointerFrame.Project(capture, moved, start);
                throw new Exception("the global pointer accepted a point outside the desktop");
            }
            catch (Failure ex) { Check(ex.Code == "invalid_request", "global pointer lost the display error"); }
            var inside = NativeCapturedPointerFrame.Project(capture, moved, capture.Point(140, 80));
            Check(inside.X == 20 && inside.Y == 20, "an on-display global pixel was lost");
            try
            {
                NativeCapturedPointerFrame.Project(capture, moved, new NativePointerPoint(99, 100), directed: true);
                throw new Exception("a directed point escaped its retained image");
            }
            catch (Failure ex) { Check(ex.Code == "invalid_request", "directed pointer lost the image error"); }
            try
            {
                var resized = new NativeCapturedWindowFrame(-120, -60, 301, 200);
                NativeCapturedPointerFrame.Project(capture, resized, start, directed: true);
                throw new Exception("a resized window retained stale directed pixels");
            }
            catch (Failure ex) { Check(ex.Code == "snapshot_expired", "directed pointer lost the resize error"); }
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
            public Dictionary<string, object> Resolve(Dictionary<string, object> target, Dictionary<string, object> p, bool press, Request r)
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
                bool observed = false;
                var runtime = new NativeRuntime(session, null, writer, null, heldDrag: proxy,
                    observeOwner: scope => { observed = NativeWriteOperation.Same(scope, target); return () => true; });
                var begun = Wire.Object(runtime.Perform("begin", Wire.Obj("mode", "write", "target", target, "intent", intent), R()));
                Check(observed, "a directed drag must observe ownership before resolution without keyboard negotiation");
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
