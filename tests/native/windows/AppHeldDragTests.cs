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
        static void IndependentAddress()
        {
            var press = Wire.Obj("op", "reserve", "kind", "drag", "id", "gesture");
            var chord = Wire.Obj("op", "reserve", "kind", "key", "id", "other");
            var open = Wire.Obj("op", "reserve", "kind", "menu", "id", "popup");
            Func<Dictionary<string, object>, string> slot = cmd =>
                DirectedReservation.Choose(cmd, "other", "gesture", "popup", x => x);
            Check(slot(press) == "gesture" && slot(open) == "popup" && slot(chord) == "other",
                  "a keyboard reservation replaced a live drag or dismissed a menu");
            foreach (var op in new[] { "press", "move", "up", "cancel" })
                foreach (var id in new[] { "other", "gesture", "popup" })
                    Check(slot(Wire.Obj("op", op, "id", id)) == id, "a transient command consumed another release");
            var input = new Input();
            using (var owner = new NativeDragSession(() => null, (endpoint, r) => input,
                (first, second) => !Equals(first["instance"], second["instance"])))
            {
                string id = Guid.NewGuid().ToString();
                Check(Send(owner, "drag_begin", P(id))["errorCode"] == null, "begin independent test");
                var other = Target(window: "other");
                foreach (var candidate in new[] { Target(), other })
                {
                    try { owner.Admit("insert", Wire.Obj(), false, R(), candidate); throw new Exception("overlap"); }
                    catch (Failure blocked) { Check(blocked.Code == "busy", "a shared input queue is occupied"); }
                }
                other["instance"] = "another";
                foreach (string kind in new[] { "key", "insert", "paste", "replace", "action", "scroll", "click" })
                {
                    Check(owner.Admit(kind, Wire.Obj(), false, R(), other), "independent window lost " + kind);
                    owner.EndCompanion();
                    Check(Equals(State(owner, id)["state"], "holding") && input.Events.Count == 1 &&
                          input.Releases == 0, "an unrelated operation released the current press");
                }
                Check(owner.Admit("key", Wire.Obj(), false, R(), other), "missing interleaved lease");
                owner.Stop("user_takeover");
                owner.EndCompanion();
                Check(input.Releases == 1 && input.Events.Count == 2 && input.Events.Last().Flags == 4,
                      "an independently borrowed lease lost the single paired release");
            }
        }
        internal static void Run()
        {
            IndependentAddress();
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
            MovingEndpoints();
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
            var snapshot = capture.Checkpoint();
            snapshot["dpi"] = 96;
            var restored = NativePointerCapture.Restore(snapshot, "s");
            Check(Equals(restored.Checkpoint()["dpi"], 96), "the original window DPI was lost at the worker boundary");
            var scaled = new NativeCapturedWindowFrame(-120, -60, 450, 300, 144);
            var translated = NativeCapturedPointerFrame.Project(restored, scaled, start, directed: true);
            Check(translated.X == -90 && translated.Y == -15, "known per-monitor scaling did not preserve the original pixel");
            snapshot.Remove("dpi");
            foreach (var old in new[] { capture, NativePointerCapture.Restore(snapshot, "s") })
            {
                try
                {
                    NativeCapturedPointerFrame.Project(old, scaled, start, directed: true);
                    Check(false, "a resize without DPI evidence remapped the original pixel");
                }
                catch (Failure e) { Check(e.Code == "snapshot_expired", "missing DPI hid the resize"); }
            }
            try
            {
                NativeCapturedPointerFrame.Project(restored, new NativeCapturedWindowFrame(0, 0, 450, 330, 144), start, true);
                Check(false, "a simultaneous layout change was treated as a DPI translation");
            }
            catch (Failure e) { Check(e.Code == "snapshot_expired", "a nonuniform resize lost its cause"); }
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
        sealed class Moving : INativeAppDragEndpoints
        {
            internal int Width = 300;
            internal string Window = "17";
            public Dictionary<string, object> Resolve(Dictionary<string, object> target,
                Dictionary<string, object> p, bool press, Request r)
            {
                int x = press ? -160 : 30, y = press ? 40 : 20;
                return Wire.Obj("surface", "w", "window", press ? "17" : Window, "pid", 3, "started", "1",
                    "frame", Wire.Obj("x", x, "y", y, "width", press ? 300 : Width, "height", 100),
                    "x", x + (int)p["x"], "y", y + (int)p["y"]);
            }
        }

        static void MovingEndpoints()
        {
            var drag = new NativeWindowDrag(Target(), Wire.Obj("kind", "drag", "parameters",
                Wire.Obj("fromX", 20, "fromY", 30, "toX", 260, "toY", 72)));
            Dictionary<string, object> p;
            var endpoint = drag.Resolve(new Moving(), R(), out p);
            Check((int)p["x"] == -140 && (int)p["y"] == 70 && (int)p["toX"] == 100 &&
                (int)p["toY"] == 112 && Equals(endpoint["x"], p["x"]),
                "a translated window must carry both drag points to the last observed frame");
            try { drag.Resolve(new Moving { Width = 270 }, R(), out p); Check(false, "drag rebound a resized frame"); }
            catch (Failure e) { Check(e.Code == "snapshot_expired", "resize lost its cause"); }
            try { drag.Resolve(new Moving { Window = "22" }, R(), out p); Check(false, "drag changed window"); }
            catch (Failure e) { Check(e.Code == "stale_target", "window replacement lost its cause"); }
        }

        sealed class Endpoints : INativeAppDragEndpoints
        {
            internal bool Covered;
            public Dictionary<string, object> Resolve(Dictionary<string, object> target, Dictionary<string, object> p, bool press, Request r)
            {
                if (press && Covered) throw new InputAddressUnavailable("otherControl", "another control owns the start");
                return Wire.Obj("x", p["x"], "y", p["y"]);
            }
        }
        static void Bridge()
        {
            var input = new Input(); string session = Guid.NewGuid().ToString(), id = Guid.NewGuid().ToString();
            using (var owner = Owner(input))
            using (var bridge = new NativeDragBridge(owner, session, false))
            {
                bridge.Grant(0, R());
                var proxy = new NativeDragProxy(bridge.Name, session);
                var endpoints = new Endpoints();
                var writer = new NativeExecution(null, pointer: new NativePointer(null), heldDrag: proxy, appDrag: endpoints);
                Check(writer.Capabilities.Contains("nativeAppHeldDragV1"), "qualified endpoint capability missing");
                var target = Target(session);
                var drag = new NativeWriteOperation(target, Wire.Obj("kind", "drag", "parameters",
                    Wire.Obj("fromX", 5, "fromY", 7, "toX", 130, "toY", 10)));
                foreach (bool minimum in new[] { true, false })
                {
                    var request = R();
                    request.MinimumInput = minimum;
                    writer.Inspect(drag, target, new string[0], request);
                    Check(drag.Contracts.Count == 1 && drag.Contracts.Values.Single().WindowDrag != null,
                        "a drag with two image points must retain both endpoints on address inspection");
                }
                drag.DispatchEvidence = true;
                endpoints.Covered = true;
                var unavailable = Wire.Object(writer.Execute(drag, Wire.Obj("target", target, "kind", "pointer_sequence",
                    "primitiveId", drag.Contracts.Keys.Single(), "foreground", false), R()));
                Check(Equals(unavailable["dispatch"], "notDispatched") &&
                      Equals(unavailable["retryReason"], "routeUnavailable") && input.Events.Count == 0,
                      "a proven drag conflict needs a zero-input receipt before the owner is called");
                endpoints.Covered = false;
                var intent = Wire.Obj("kind", "drag_begin", "parameters", P(id));
                bool observed = false;
                int visualInputs = 0;
                var runtime = new NativeRuntime(session, null, writer, null, heldDrag: proxy,
                    noteVisualInput: (scope, intentKind) => {
                        Check(NativeWriteOperation.Same(scope, target) && intentKind == "drag_begin",
                              "Record the delivered target and its original operation.");
                        visualInputs++;
                    },
                    observeOwner: scope => { observed = NativeWriteOperation.Same(scope, target); return () => true; });
                var begun = Wire.Object(runtime.Perform("begin", Wire.Obj("mode", "write", "target", target, "intent", intent), R()));
                Check(observed, "a directed drag must observe ownership before resolution without keyboard negotiation");
                var command = Wire.Obj("operation", begun["operation"], "step", 1, "command",
                    Wire.Obj("kind", "app_drag", "primitiveId", "app_drag", "target", target, "foreground", false));
                var result = Wire.Object(runtime.Perform("execute", command, R()));
                runtime.Perform("execute", command, R());
                runtime.Perform("finish", Wire.Obj("operation", begun["operation"]), R());
                Check((string)result["dispatch"] == "dispatched" && input.Events.Count == 1, "real private app bridge failed");
                Check(visualInputs == 1, "A remote dispatch must start one rendering interval in the reader, even on journal replay.");
                Send(proxy, "drag_end", Wire.Obj("gestureId", id), target);
                Check(input.Events.Last().Flags == 4, "private bridge release failed");
            }
        }
    }
}
