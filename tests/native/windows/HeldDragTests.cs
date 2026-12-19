// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;

namespace ComputerUse.Windows
{
    // Real owner thread/state machine, deterministic input port. These tests
    // do not claim Win32 SendInput or an interactive Windows session passed.
    internal static class HeldDragTests
    {
        static void Require(bool value, string message) { if (!value) throw new Exception(message); }
        static Request Request(CancellationToken token = default(CancellationToken)) { return new Request(token, 5000, true); }
        static Dictionary<string, object> Point(string id, int x = 40, int y = 50)
        { return Wire.Obj("gestureId", id, "x", x, "y", y); }
        static Dictionary<string, object> Begin(string id, int timeout = 3000)
        { var value = Point(id); value["timeoutMs"] = timeout; return value; }
        static Dictionary<string, object> State(NativeDragSession owner, string id)
        { return Wire.Object(owner.State(Wire.Obj("gestureId", id), Request())); }
        static Dictionary<string, object> Execute(NativeDragSession owner, string kind, Dictionary<string, object> p, Request request = null)
        { return Wire.Object(owner.Execute(kind, p, Wire.Obj("scope", "test"), request ?? Request())); }
        static void Failure(Action action, string code)
        {
            try { action(); }
            catch (Failure error) { Require(error.Code == code, "unexpected rejection " + error.Code); return; }
            throw new Exception("expected " + code);
        }
        sealed class Input : INativeDragInput
        {
            internal readonly List<NativePointerEvent> Events = new List<NativePointerEvent>();
            internal bool FailUp, ThrowAfterUp, FailDown, ThrowDown, FailMove, FailLease, Desktop = true, BlockNext;
            internal readonly ManualResetEventSlim Entered = new ManualResetEventSlim(false), Continue = new ManualResetEventSlim(false);
            internal int Acquired, Disposed, LeaseThread, Releases;
            internal readonly ManualResetEventSlim Moved = new ManualResetEventSlim(false);
            sealed class Lease : IDisposable
            {
                readonly Input input;
                internal Lease(Input input) { this.input = input; }
                public void Dispose()
                {
                    Require(Thread.CurrentThread.ManagedThreadId == input.LeaseThread, "Mutex lease released from a different thread");
                    if (input.FailLease) throw new Exception("test lease cleanup failed");
                    input.Disposed++;
                }
            }
            public IDisposable Acquire(Request request)
            { Acquired++; LeaseThread = Thread.CurrentThread.ManagedThreadId; return new Lease(this); }
            public void RequireIdle(Request request) { request.Check(); }
            public void RequireDesktop() { if (!Desktop) throw new Failure("desktop_unavailable", "test desktop disconnected"); }
            public NativeCaptureGeometry Screen(NativePointerPoint[] points, Request request)
            { return new NativeCaptureGeometry(-200, 0, 1400, 900, 1400); }
            public int Send(NativePointerEvent[] events, Request request)
            {
                if (BlockNext) { BlockNext = false; Entered.Set(); Continue.Wait(); }
                foreach (var value in events)
                {
                    if ((value.Flags & 2) != 0 && ThrowDown) throw new Exception("uncertain native down");
                    if ((value.Flags & 4) != 0 && FailUp || (value.Flags & 2) != 0 && FailDown || (value.Flags & 1) != 0 && FailMove) return 0;
                    lock (Events) Events.Add(value);
                    if ((value.Flags & 4) != 0) Releases++;
                    if ((value.Flags & 4) != 0 && ThrowAfterUp) throw new Exception("UP lost its reply");
                    if ((value.Flags & 1) != 0) Moved.Set();
                }
                return events.Length;
            }
        }

        internal static void Run()
        {
            Basic();
            Expiry();
            Failures();
            Cancellation();
            DesktopLoss();
            RuntimeAndBridge();
            QueuedCancellation();
            UnresponsiveOwner();
            ProxyTransportFailure();
            ProxyLostReply();
            BridgeDisconnect("state");
            BridgeDisconnect("admit");
            BridgeDisconnect("execute");
            BridgeCleanupFailure();
            IdleBridgeExit();
            Console.WriteLine("Windows held drag owner: 15 scenarios passed (portable input port, actual runtime and IPC).");
        }
        static void Basic()
        {
            var input = new Input();
            using (var owner = new NativeDragSession(() => input))
            {
                string id = Guid.NewGuid().ToString();
                Require(owner.Admit("drag_begin", Begin(id), true, Request()), "begin must use owner lease");
                var started = Execute(owner, "drag_begin", Begin(id));
                Require(started["errorCode"] == null, "begin failed");
                var submitted = Wire.Object(Wire.Array(Wire.Object(started["impact"])["systemInput"])[0]);
                Require((int)submitted["accepted"] == input.Events.Count, "the first DOWN lost its accepted prefix");
                Require(input.Releases == 0 && input.Disposed == 0, "returning from begin released mouse or lease");
                int count = input.Events.Count;
                var first = State(owner, id);
                Require((string)first["state"] == "holding" && input.Events.Count == count, "state query performed input");
                Failure(() => owner.Admit("click", Wire.Obj(), false, Request()), "busy");
                Failure(() => owner.Admit("drag_move", Point(Guid.NewGuid().ToString()), true, Request()), "busy");
                Require(Execute(owner, "drag_move", Point(id, 85))["errorCode"] == null, "owned continuation failed");
                var moved = State(owner, id);
                Require((int)moved["remainingMs"] < (int)first["remainingMs"], "movement renewed deadline");
                Require(input.Acquired == 1 && input.Events.Count(e => (e.Flags & 2) != 0) == 1, "continuation reacquired lease or pressed again");
                Require((int)Wire.Object(moved["position"])["x"] == 85, "state did not retain physical position");
                var ended = Execute(owner, "drag_end", Wire.Obj("gestureId", id));
                var up = Wire.Object(Wire.Array(Wire.Object(ended["impact"])["systemInput"])[0]);
                Require((int)up["accepted"] == 1 && Equals(up["stage"], "input"), "UP belongs to the explicit release");
                var duplicate = Execute(owner, "drag_end", Wire.Obj("gestureId", id));
                Require(!Wire.Object(duplicate["impact"]).ContainsKey("systemInput"), "a duplicate release invented input");
                Require((string)duplicate["dispatch"] == "notDispatched" && (string)duplicate["confirmation"] == "confirmed",
                        "idempotent release claimed a new input dispatch");
                Require(input.Releases == 1 && input.Disposed == 1 && (string)State(owner, id)["state"] == "released", "release was not paired/idempotent");
                Failure(() => owner.Admit("drag_move", Point(id), true, Request()), "stale_target");
                Require((string)State(owner, Guid.NewGuid().ToString())["state"] == "unknown", "unknown ID borrowed another gesture");
                Require(!owner.Admit("click", Wire.Obj(), false, Request()), "completed gesture still blocked ordinary writes");
            }
        }
        static void Expiry()
        {
            var input = new Input();
            using (var owner = new NativeDragSession(() => input))
            {
                string id = Guid.NewGuid().ToString();
                Execute(owner, "drag_begin", Begin(id, 1000));
                // No tool/read calls drive expiry during this interval.
                Thread.Sleep(1200);
                var state = State(owner, id);
                Require((string)state["state"] == "expired" && input.Releases == 1 && input.Disposed == 1,
                        "independent deadline did not release the pair and its thread-owned lease");
                var result = Execute(owner, "drag_move", Point(id, 200));
                Require((string)result["errorCode"] == "stale_target" && input.Releases == 1, "expired move injected input");
                string newer = Guid.NewGuid().ToString();
                Execute(owner, "drag_begin", Begin(newer));
                Thread.Sleep(150);
                Require((string)State(owner, newer)["state"] == "holding", "old timer released new pair");
                owner.Stop("connection_closed");
                Require((string)State(owner, newer)["endReason"] == "connection_closed", "EOF cleanup lost reason");
            }
        }
        static void Failures()
        {
            var lost = new Input { ThrowAfterUp = true };
            using (var owner = new NativeDragSession(() => lost))
            {
                string id = Guid.NewGuid().ToString();
                Execute(owner, "drag_begin", Begin(id));
                var first = Execute(owner, "drag_end", Wire.Obj("gestureId", id));
                Require(lost.Releases == 1 && (string)first["dispatch"] == "unknown",
                        "global UP was repeated after losing its reply");
                var later = Execute(owner, "drag_end", Wire.Obj("gestureId", id));
                Require(lost.Releases == 1 && Equals(later["errorCode"], "execution_unknown") &&
                        Equals(State(owner, id)["state"], "unknown"),
                        "an unconfirmed global UP was replayed or reported as a successful release");
            }
            Require(lost.Releases == 1, "shutdown sent a second release after an unknown UP");
            var input = new Input { FailDown = true };
            using (var owner = new NativeDragSession(() => input))
            {
                string id = Guid.NewGuid().ToString();
                var result = Execute(owner, "drag_begin", Begin(id));
                Require((string)result["dispatch"] == "partial" && input.Releases == 0 && input.Disposed == 1,
                        "rejected DOWN fabricated a paired UP or erased the initial movement");
                Require((string)State(owner, id)["state"] == "unknown", "unstarted pair invented holding state");
                input.FailDown = false;
                id = Guid.NewGuid().ToString();
                Execute(owner, "drag_begin", Begin(id));
                input.FailUp = true;
                result = Execute(owner, "drag_end", Wire.Obj("gestureId", id));
                Require((string)result["cleanup"] == "failed" && (string)State(owner, id)["state"] == "holding",
                        "unaccepted UP was reported released");
                Failure(() => owner.Admit("drag_move", Point(id), true, Request()), "busy");
                input.FailUp = false;
                Execute(owner, "drag_end", Wire.Obj("gestureId", id));
                Require(input.Releases == 1 && (string)State(owner, id)["state"] == "released", "explicit cleanup retry could not recover");
                id = Guid.NewGuid().ToString();
                Execute(owner, "drag_begin", Begin(id));
                input.FailUp = true;
                Failure(() => owner.Stop("connection_closed"), "execution_unknown");
                Require((string)State(owner, id)["state"] == "holding", "Stop ignored failed UP and invented a terminal state");
                input.FailUp = false;
                owner.Stop("connection_closed");
                id = Guid.NewGuid().ToString();
                input.ThrowDown = true;
                result = Execute(owner, "drag_begin", Begin(id));
                Require((string)result["dispatch"] == "partial" && input.Releases == 3, "uncertain DOWN lost prefix or cleanup");
                input.ThrowDown = false;
                id = Guid.NewGuid().ToString();
                Execute(owner, "drag_begin", Begin(id));
                input.FailLease = true;
                var leaseResult = Execute(owner, "drag_end", Wire.Obj("gestureId", id));
                Require((string)leaseResult["dispatch"] == "partial" && (string)leaseResult["cleanup"] == "failed",
                        "lease failure erased the requested accepted UP from its receipt");
                Failure(() => owner.Stop("connection_closed"), "execution_unknown");
                Require((string)State(owner, id)["state"] == "released" && input.Releases == 4,
                        "lease cleanup failure erased the independently accepted UP");
                input.FailLease = false;
                owner.Stop("connection_closed");
                Require(input.Releases == 4, "retrying lease cleanup injected a second UP");
            }
        }
        static void Cancellation()
        {
            var input = new Input();
            using (var owner = new NativeDragSession(() => input))
            using (var cancellation = new CancellationTokenSource())
            {
                string id = Guid.NewGuid().ToString();
                Execute(owner, "drag_begin", Begin(id));
                cancellation.CancelAfter(65);
                var result = Execute(owner, "drag_move", Point(id, 900), Request(cancellation.Token));
                Require((string)result["errorCode"] == "cancelled" && (string)result["dispatch"] == "partial" && input.Releases == 1,
                        "cancelled movement lost partial facts or paired cleanup");
                Require((string)State(owner, id)["endReason"] == "cancelled", "cancelled state reason differs");
            }
        }
        static void QueuedCancellation()
        {
            var input = new Input { BlockNext = true };
            using (var owner = new NativeDragSession(() => input))
            using (var cancellation = new CancellationTokenSource())
            {
                string session = Guid.NewGuid().ToString(), id = Guid.NewGuid().ToString();
                using (var bridge = new NativeDragBridge(owner, session, true))
                {
                    bridge.Grant(0, Request(cancellation.Token));
                    var proxy = new NativeDragProxy(bridge.Name, session);
                    var first = new Thread(() => Execute(owner, "drag_begin", Begin(id)));
                    first.Start();
                    Require(input.Entered.Wait(1000), "fixture owner did not enter blocking native call");
                    Exception failure = null;
                    var second = new Thread(() =>
                    {
                        try { proxy.Execute("drag_move", Point(id, 100), Wire.Obj(), Request()); }
                        catch (Exception error) { failure = error; }
                    });
                    second.Start();
                    Thread.Sleep(70);
                    cancellation.Cancel();
                    input.Continue.Set();
                    Require(first.Join(1500) && second.Join(1500), "queued cancellation did not finish");
                    Require(failure is Failure && ((Failure)failure).Code == "cancelled", "private forwarding lost original parent cancellation");
                    Require(input.Events.Count == 2, "cancelled queued execute dispatched a late movement");
                    owner.Stop("cancelled");
                }
            }
        }
        static void UnresponsiveOwner()
        {
            var input = new Input { BlockNext = true };
            using (var owner = new NativeDragSession(() => input))
            {
                var watch = System.Diagnostics.Stopwatch.StartNew();
                try
                {
                    Failure(() => Execute(owner, "drag_begin", Begin(Guid.NewGuid().ToString()),
                        new Request(CancellationToken.None, 50, true)), "execution_unknown");
                    Require(watch.ElapsedMilliseconds < 1400, "owner wait ignored original deadline and cleanup allowance");
                }
                finally { input.Continue.Set(); }
                owner.Stop("operation_failed");
                Require(input.Events.Count(e => (e.Flags & 2) != 0) == 0, "expired blocked request later pressed the mouse");
            }
        }
        static void ProxyTransportFailure()
        {
            var proxy = new NativeDragProxy("cu-missing-" + Guid.NewGuid().ToString("N"), "s");
            var request = new Request(CancellationToken.None, 5000, true);
            Failure(() => proxy.Execute("drag_end", Wire.Obj("gestureId", Guid.NewGuid().ToString()),
                Wire.Obj(), request), "input_unavailable");
            Require(!request.Effect, "connect timeout invented a submitted input effect");
            request = new Request(CancellationToken.None, 0, true);
            Failure(() => proxy.Execute("drag_end", Wire.Obj("gestureId", Guid.NewGuid().ToString()),
                Wire.Obj(), request), "deadline_exceeded");
            Require(!request.Effect, "pre-submit deadline invented an input effect");
            using (var cancellation = new CancellationTokenSource())
            {
                cancellation.Cancel();
                foreach (bool priorEffect in new[] { false, true })
                {
                    request = new Request(cancellation.Token, 5000, true) { Effect = priorEffect };
                    Failure(() => proxy.Execute("drag_end", Wire.Obj("gestureId", Guid.NewGuid().ToString()),
                        Wire.Obj(), request), "cancelled");
                    Require(request.Effect == priorEffect, "pre-submit cancellation changed prior effects");
                }
            }
        }
        static void ProxyLostReply()
        {
            string name = "cu-" + Guid.NewGuid().ToString("N");
            using (var peer = new System.IO.Pipes.NamedPipeServerStream(name, System.IO.Pipes.PipeDirection.InOut,
                1, System.IO.Pipes.PipeTransmissionMode.Byte, System.IO.Pipes.PipeOptions.Asynchronous))
            {
                bool submitted = false;
                Exception serverError = null;
                var server = new Thread(() =>
                {
                    try
                    {
                        if (!peer.WaitForConnectionAsync().Wait(2000)) throw new Exception("no proxy connection");
                        var reader = new System.IO.StreamReader(peer);
                        var frame = Wire.Object(Wire.Serializer().DeserializeObject(reader.ReadLine()));
                        submitted = Equals(frame["method"], "execute");
                        Thread.Sleep(1200); // Past the request's 150ms budget and 750ms collection allowance.
                        peer.Dispose(); // The accepted command has no acknowledgement.
                    }
                    catch (Exception error) { serverError = error; }
                }) { IsBackground = true };
                server.Start();
                var request = new Request(CancellationToken.None, 150, true);
                var proxy = new NativeDragProxy(name, "s");
                Failure(() => proxy.Execute("drag_end", Wire.Obj("gestureId", Guid.NewGuid().ToString()),
                    Wire.Obj(), request), "execution_unknown");
                Require(server.Join(2500) && serverError == null && submitted, "peer did not receive the command");
                Require(request.Effect, "lost post-submit reply discarded possible input effects");
            }
        }
        static void BridgeDisconnect(string method)
        {
            var input = new Input();
            using (var owner = new NativeDragSession(() => input))
            using (var bridge = new NativeDragBridge(owner, "s", true))
            {
                string id = Guid.NewGuid().ToString();
                Execute(owner, "drag_begin", Begin(id, 5000));
                bridge.Grant(0, Request());
                input.BlockNext = true;
                Exception movementError = null;
                var moving = new Thread(() =>
                {
                    try { Execute(owner, "drag_move", Point(id, 60)); }
                    catch (Exception error) { movementError = error; }
                });
                moving.Start();
                try
                {
                    Require(input.Entered.Wait(1000), "fixture did not block the owner's active move");
                    using (var connection = new System.IO.Pipes.NamedPipeClientStream(".", bridge.Name,
                        System.IO.Pipes.PipeDirection.InOut))
                    {
                        connection.Connect(1000);
                        var writer = new System.IO.StreamWriter(connection) { AutoFlush = true };
                        object parameters = method == "state" ? Wire.Obj("gestureId", id)
                            : method == "admit" ? Wire.Obj("kind", "other", "parameters", Wire.Obj(), "global", false)
                            : Wire.Obj("kind", "drag_move", "parameters", Point(id, 80),
                                "target", Wire.Obj("scope", "test"));
                        writer.WriteLine(Wire.Json(Wire.Obj("session", "s", "request", 0, "method", method,
                            "parameters", parameters, "timeoutMs", 4000)));
                        // The actual bridge has parsed and queued this RPC. Close
                        // its client before the blocked owner can produce a reply.
                        var queue = typeof(NativeDragSession).GetField("queue",
                            System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic)
                            .GetValue(owner);
                        var count = queue.GetType().GetProperty("Count");
                        var until = System.Diagnostics.Stopwatch.StartNew();
                        while ((int)count.GetValue(queue, null) == 0 && until.ElapsedMilliseconds < 1000)
                            Thread.Sleep(1);
                        Require((int)count.GetValue(queue, null) != 0, "bridge did not queue the selected RPC");
                    }
                    input.Continue.Set();
                    Require(moving.Join(1500) && movementError == null, "original movement did not complete");
                    var proxy = new NativeDragProxy(bridge.Name, "s");
                    Dictionary<string, object> state = null;
                    Exception queryError = null;
                    var query = new Thread(() =>
                    {
                        try { state = Wire.Object(proxy.State(Wire.Obj("gestureId", id), Request())); }
                        catch (Exception error) { queryError = error; }
                    }) { IsBackground = true };
                    query.Start();
                    Require(query.Join(1500) && queryError == null,
                        "bridge could not serve the next request; release count=" + input.Releases);
                    bool inputCommand = method == "execute";
                    Require((string)state["state"] == (inputCommand ? "released" : "holding"),
                        "disconnected " + method + " changed the wrong held-input lifetime");
                    Require(input.Releases == (inputCommand ? 1 : 0), "disconnect cleanup did not match RPC effects");
                    if (!inputCommand)
                    {
                        string reason = method == "state" ? "cancelled" : "operation_failed";
                        owner.Stop(reason); // The parent's cancellation/retirement cleanup still owns termination.
                        state = State(owner, id);
                        Require((string)state["state"] == "released" && (string)state["endReason"] == reason &&
                            input.Releases == 1, "parent stop did not release the preserved gesture exactly once");
                    }
                }
                finally
                {
                    input.Continue.Set();
                    Require(moving.Join(1500), "fixture move did not stop");
                }
            }
        }
        static void IdleBridgeExit()
        {
            using (var owner = new NativeDragSession(() => new Input()))
            {
                var bridge = new NativeDragBridge(owner, "s", true);
                var flags = System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic;
                var listener = (Thread)typeof(NativeDragBridge).GetField("thread", flags).GetValue(bridge);
                // Exercise an actual completed exchange so the listener
                // will be waiting for the next client during Dispose.
                var proxy = new NativeDragProxy(bridge.Name, "s");
                var request = Request();
                bridge.Grant(request.NativeRequestId, request);
                try { proxy.State(Wire.Obj("gestureId", Guid.NewGuid().ToString()), request); }
                catch (Failure) { /* No drag was started. */ }
                finally { bridge.Dispose(); }
                Require(!listener.IsAlive, "idle private port remained blocked after disposal");
            }
        }

        static void BridgeCleanupFailure()
        {
            var input = new Input();
            using (var owner = new NativeDragSession(() => input))
            using (var bridge = new NativeDragBridge(owner, "s", true))
            {
                string id = Guid.NewGuid().ToString();
                Execute(owner, "drag_begin", Begin(id));
                var flags = System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic;
                typeof(NativeDragBridge).GetMethod("RetireBridge", flags)
                    .Invoke(bridge, new object[] { new System.IO.IOException("test pipe reset failure") });
                Require((bool)typeof(NativeDragBridge).GetField("closed", flags).GetValue(bridge),
                    "failed pipe reset left the bridge reusable");
                Require(input.Releases == 1 && (string)State(owner, id)["state"] == "released",
                    "pipe retirement did not perform bounded owner cleanup");
            }
        }
        sealed class Objects : INativeObjectProvider
        {
            public IDisposable Acquire(Request request) { throw new Exception("UIA worker reacquired owner's desktop Mutex"); }
            public NativeObjectState Read(Dictionary<string, object> target, string[] within, Request request)
            { throw new NotSupportedException(); }
            public Action Prepare(NativeObjectState state, string unit, string action, string text, Request request)
            { throw new NotSupportedException(); }
        }
        sealed class Reader : INativeReadBackend, INativeCaptureBackend
        {
            public void Validate(Dictionary<string, object> target, Request request) { request.Check(); }
            public object Inspect(Dictionary<string, object> target, Dictionary<string, object> query, Request request)
            { return Wire.Obj(); }
            public void Release() { }
            public object Capture(Dictionary<string, object> target, string kind, int maxDimension, bool visualText, Request request)
            { return Wire.Obj("image", "fixture"); }
        }
        static void RuntimeAndBridge()
        {
            var input = new Input();
            string session = Guid.NewGuid().ToString(), id = Guid.NewGuid().ToString();
            using (var owner = new NativeDragSession(() => input))
            using (var bridge = new NativeDragBridge(owner, session, true))
            {
                bridge.Grant(0, Request());
                var proxy = new NativeDragProxy(bridge.Name, session);
                var reader = new Reader();
                var writer = new NativeExecution(new Objects(), heldDrag: proxy);
                var runtime = new NativeRuntime(session, reader, writer, reader, heldDrag: proxy);
                var target = Wire.Obj("session", session, "global", true);
                Func<string, Dictionary<string, object>, object> step = (kind, parameters) =>
                {
                    var begin = Wire.Object(runtime.Perform("begin", Wire.Obj("mode", "write", "target", target,
                        "intent", Wire.Obj("kind", kind, "parameters", parameters, "globalInput", true)), Request()));
                    var command = Wire.Obj("operation", begin["operation"], "step", 1,
                        "command", Wire.Obj("kind", "global_input", "primitiveId", "global", "target", target, "foreground", false));
                    var result = runtime.Perform("execute", command, Request());
                    runtime.Perform("execute", command, Request()); // Journal returns without dispatching twice.
                    runtime.Perform("finish", Wire.Obj("operation", begin["operation"]), Request());
                    return result;
                };
                Require(runtime.Capabilities.Contains("nativeHeldDragStateV1"), "runtime omitted held state capability");
                step("drag_begin", Begin(id));
                var readTarget = Wire.Obj("session", session, "instance", null, "rootWindow", null, "surface", null, "node", null, "capture", null);
                var operation = Wire.Object(runtime.Perform("begin", Wire.Obj("mode", "read", "target", readTarget,
                    "intent", Wire.Obj("kind", "read", "parameters", Wire.Obj())), Request()));
                runtime.Perform("capture", Wire.Obj("operation", operation["operation"], "target", readTarget, "kind", "desktop", "maxDimension", 1200), Request());
                runtime.Perform("finish", Wire.Obj("operation", operation["operation"]), Request());
                Require((string)Wire.Object(runtime.Perform("dragState", Wire.Obj("gestureId", id), Request()))["state"] == "holding",
                        "short RPC finish or read ended persistent gesture");
                Failure(() => writer.Acquire(Request()), "busy");
                step("drag_move", Point(id, 70));
                step("drag_end", Wire.Obj("gestureId", id));
                Require(input.Acquired == 1 && input.Releases == 1 && input.Events.Count(e => (e.Flags & 2) != 0) == 1,
                        "runtime/proxy duplicated input or reacquired lease");
                runtime.Close();
            }
        }
        static void DesktopLoss()
        {
            var input = new Input();
            using (var owner = new NativeDragSession(() => input))
            {
                string id = Guid.NewGuid().ToString();
                Execute(owner, "drag_begin", Begin(id));
                input.Desktop = false;
                var result = Execute(owner, "drag_move", Point(id, 300));
                Require((string)result["cleanup"] == "failed" && (string)State(owner, id)["state"] == "unknown" && input.Releases == 0,
                        "desktop loss fabricated delivery or crossed input desktop");
                input.Desktop = true;
                owner.Stop("operation_failed");
                Require(input.Releases == 1 && input.Disposed == 1, "restored original desktop could not clean up");
            }
        }
    }
}
