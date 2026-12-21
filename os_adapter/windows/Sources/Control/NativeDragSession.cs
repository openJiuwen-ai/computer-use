// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading;

namespace ComputerUse.Windows
{
    internal interface INativeDragInput
    {
        IDisposable Acquire(Request request);
        void RequireIdle(Request request);
        void RequireDesktop();
        NativeCaptureGeometry Screen(NativePointerPoint[] points, Request request);
        int Send(NativePointerEvent[] events, Request request);
    }

    // Lives in the stable driver process, not the replaceable UIA worker.
    // This thread owns the Windows Mutex as well as every transition of the
    // mouse pair. No COM, capture or model work is queued on it.
    internal sealed class NativeDragSession : INativeAppHeldDrag, IDisposable
    {
        sealed class Work
        {
            internal Func<object> Run;
            internal object Result;
            internal Exception Error;
            internal readonly ManualResetEventSlim Done = new ManualResetEventSlim(false);
        }
        // The gesture and an independent, short-lived directed operation can
        // overlap. Dispose the underlying desktop mutex on its acquiring thread
        // only after both scopes end, including takeover while a write runs.
        sealed class SharedLease : IDisposable
        {
            readonly IDisposable owned;
            int references = 1;
            internal SharedLease(IDisposable owned) { this.owned = owned; }
            internal SharedLease Retain() { references++; return this; }
            public void Dispose()
            {
                // Failed cleanup is still owed. A later cleanup attempt may
                // retry disposal, never the already accepted button release.
                if (references == 1) owned.Dispose();
                references--;
            }
        }
        sealed class Held
        {
            internal string Id, Reason;
            internal int Timeout;
            internal double Deadline, RetryAfter;
            internal NativePointerPoint Point;
            internal NativeCaptureGeometry Canvas;
            internal SharedLease Lease;
            internal bool Pressed, Uncertain, Closing, Started, UncertainUp, CaptureUnknown;
            internal INativeDragInput Input;
            internal Dictionary<string, object> Scope;
            internal string ReleaseDispatch;
        }
        readonly BlockingCollection<Work> queue = new BlockingCollection<Work>();
        readonly Thread thread;
        readonly ManualResetEventSlim ready = new ManualResetEventSlim(false);
        Exception startupError;
        readonly Func<INativeDragInput> createInput;
        readonly Func<Dictionary<string, object>, Request, INativeDragInput> createAppInput;
        readonly object cancellationGate = new object();
        CancellationTokenSource active;
        INativeDragInput input;
        Held held, ended;
        readonly Func<Dictionary<string, object>, Dictionary<string, object>, bool> independent;
        volatile SharedLease companion;
        double companionUntil;
        bool stopping;
        internal static double Uptime { get { return Stopwatch.GetTimestamp() * 1000.0 / Stopwatch.Frequency; } }

        internal NativeDragSession(Func<INativeDragInput> createInput,
            Func<Dictionary<string, object>, Request, INativeDragInput> createAppInput = null,
            Func<Dictionary<string, object>, Dictionary<string, object>, bool> independent = null)
        {
            this.createInput = createInput;
            this.createAppInput = createAppInput;
            this.independent = independent;
            thread = new Thread(Loop) { IsBackground = true, Name = "Computer Use held input owner" };
            thread.Start();
            if (!ready.Wait(2000))
            {
                queue.CompleteAdding();
                throw new Failure("input_unavailable", "held input owner did not initialize within its startup budget");
            }
            ready.Dispose();
            if (startupError != null) throw startupError;
        }

        object Invoke(Func<object> action, Request request)
        {
            request.Check();
            var work = new Work { Run = action };
            try { queue.Add(work); }
            catch (InvalidOperationException) { throw new Failure("execution_unknown", "held input owner has closed"); }
            // Once admitted, collect its bounded cleanup receipt even if the
            // caller cancelled. The action checks the original request token.
            double limit = request.Deadline + 750;
            while (!work.Done.Wait(20))
            {
                if (request.Token.IsCancellationRequested) limit = Math.Min(limit, Wire.Now + 750);
                if (Wire.Now >= limit)
                    throw new Failure("execution_unknown", "held input owner did not return within cleanup allowance; input was not replayed");
            }
            work.Done.Dispose();
            if (work.Error != null) throw work.Error;
            return work.Result;
        }

        void Loop()
        {
            try
            {
                try { input = createInput(); }
                catch (Exception error) { startupError = error; return; }
                finally { ready.Set(); }
                while (!queue.IsCompleted)
                {
                    Work work;
                    int wait = held == null || held.UncertainUp || !held.Pressed && !held.Uncertain ? 100
                        : (int)Math.Max(1, Math.Min(100, Math.Max(held.Deadline, held.RetryAfter) - Uptime));
                    bool scheduled = queue.TryTake(out work, wait);
                    if (held != null && !held.Closing)
                    {
                        var owner = held.Scope == null ? null : held.Input as INativeAppInputOwner;
                        if (owner != null && owner.TakenOver) Release("user_takeover");
                    }
                    if (scheduled)
                    {
                        try { work.Result = work.Run(); }
                        catch (Exception error) { work.Error = error; }
                        finally { work.Done.Set(); }
                    }
                    if (held != null && !held.UncertainUp && Uptime >= held.Deadline && Uptime >= held.RetryAfter)
                        Release("expired");
                    if (companion != null && Uptime >= companionUntil)
                        try { ReturnCompanion(); }
                        catch { companionUntil = Uptime + 250; }
                }
            }
            finally
            {
                queue.CompleteAdding();
                try { ReturnCompanion(); }
                catch { /* Process shutdown will release any abandoned mutex. */ }
                if (input != null) Release("connection_closed");
                // A failed UP remains unconfirmed; disposing the lease is
                // process shutdown containment, not evidence of a release.
                if (held != null && held.Lease != null)
                    try { held.Lease.Dispose(); }
                    catch { held.Uncertain = true; }
                Work work;
                while (queue.TryTake(out work))
                {
                    work.Error = new Failure("execution_unknown", "held input owner stopped");
                    work.Done.Set();
                }
            }
        }

        bool AdmitCore(string kind, Dictionary<string, object> parameters, bool global)
        {
            bool staged = NativeDragRequest.IsHeld(kind);
            bool bound = global && kind == "drag_begin" && parameters.ContainsKey("windowPoint");
            if (bound)
            {
                parameters = new Dictionary<string, object>(parameters);
                parameters.Remove("windowPoint");
            }
            var value = staged ? new NativeDragRequest(kind, parameters, !global || bound) : null;
            if (staged && !global && createAppInput == null)
                throw new Failure("unsupported_operation", "window-directed held input is unavailable");
            if (staged && held != null && (held.Scope == null) != global)
                throw new Failure("stale_target", "drag scope cannot switch between application and global input");
            if (held != null)
            {
                if (value == null || value.Id != held.Id || kind != "drag_end" &&
                    (kind != "drag_move" || held.Closing || Uptime >= held.Deadline))
                    throw new Failure("busy", "a held drag owns this desktop; release it before another write");
                return true;
            }
            if (kind == "drag_end" && ended != null && value.Id == ended.Id) return true;
            if (kind == "drag_move" || kind == "drag_end" || kind == "drag_begin" && ended != null && value.Id == ended.Id)
                throw new Failure("stale_target", "drag gesture ended or is unknown; no input sent");
            return staged || kind == "drag" && !global && createAppInput != null;
        }

        public bool Admit(string kind, Dictionary<string, object> parameters, bool global, Request request,
                          Dictionary<string, object> target = null)
        {
            return (bool)Invoke(() => {
                if (!global && target != null && held != null && held.Scope != null && independent != null &&
                    kind != "drag" && !NativeDragRequest.IsHeld(kind) && companion == null &&
                    !held.Closing && held.Pressed && Uptime < held.Deadline && independent(held.Scope, target))
                {
                    request.Check();
                    companionUntil = Uptime + Math.Max(1, request.Deadline - Wire.Now);
                    companion = held.Lease.Retain();
                    return true;
                }
                return AdmitCore(kind, parameters, global);
            }, request);
        }

        void ReturnCompanion()
        {
            var current = companion;
            if (current != null) current.Dispose();
            companion = null;
        }
        internal void EndCompanion()
        {
            if (companion == null || stopping) return;
            Invoke(() => { ReturnCompanion(); return null; }, new Request(CancellationToken.None, 750));
        }

        public object State(Dictionary<string, object> parameters, Request request)
        {
            var id = new NativeDragRequest("drag_end", parameters).Id;
            return Invoke(() =>
            {
                var value = held != null && held.Id == id ? held : ended != null && ended.Id == id ? ended : null;
                double sampled = Uptime;
                bool unknown = value == null || !value.Started || value.Uncertain || value.CaptureUnknown;
                bool closed = value != null && (value != held || value.Closing && !value.Pressed && !value.Uncertain);
                return Wire.Obj("gestureId", id, "state", unknown ? "unknown" : !closed ? "holding"
                                : value.Reason == "expired" ? "expired" : "released",
                    "remainingMs", unknown ? null : (object)(!closed ? Math.Max(0, (int)(value.Deadline - sampled)) : 0),
                    "timeoutMs", unknown ? null : (object)value.Timeout,
                    "endReason", unknown || !closed ? null : value.Reason,
                    "position", unknown ? null : Wire.Obj("x", value.Point.X, "y", value.Point.Y),
                    "sampledAtUptimeMs", sampled, "scope", value != null && value.Scope != null ? "app" : "global",
                    "releaseDispatch", value == null ? null : value.ReleaseDispatch);
            }, request);
        }

        NativePointerEvent Move(NativePointerPoint point, NativeCaptureGeometry canvas)
        {
            if (held != null && held.Scope != null) return new NativePointerEvent(1, point.X, point.Y);
            var normalized = NativePointerCapture.Normalize(point, canvas);
            return new NativePointerEvent(0xc001, normalized.X, normalized.Y);
        }

        bool TakeoverPending()
        {
            var owner = held == null || held.Scope == null ? null : held.Input as INativeAppInputOwner;
            return owner != null && owner.TakenOver;
        }

        // Only called on the owner thread; failed cleanup keeps the lease and
        // forbids movement until a later explicit/automatic cleanup succeeds.
        bool Release(string reason, Request request = null, NativeSystemInput cleanup = null)
        {
            if (held == null) return true;
            if (held.UncertainUp) return false; // An unacknowledged UP is never replayed.
            if (TakeoverPending()) held.Reason = "user_takeover";
            else if (!held.Closing) held.Reason = reason;
            held.Closing = true;
            bool needsUp = held.Pressed || held.Uncertain;
            var owner = held.Scope == null ? null : held.Input as INativeAppInputOwner;
            bool cancel = owner != null && (!needsUp || held.Reason != "explicit_release" && held.Reason != "expired");
            if (needsUp && !cancel)
            {
                bool submitting = false;
                try
                {
                    held.Input.RequireDesktop();
                    // An explicit UP is part of this request. Only an automatic
                    // release without a caller has its own cleanup allowance.
                    var release = request ?? new Request(CancellationToken.None, 1000);
                    var events = new[] { new NativePointerEvent(4, held.Point.X, held.Point.Y) };
                    submitting = true;
                    int sent = held.Scope != null ? held.Input.Send(events, release)
                        : (cleanup ?? release.SystemInput).Send(request == null ? "cleanup" : "input", 1,
                            () => held.Input.Send(events, release));
                    if (sent < 0 || sent > 1)
                        throw new Failure("execution_unknown", "invalid release event count");
                    submitting = false;
                    if (sent != 1)
                    {
                        held.RetryAfter = Uptime + 250;
                        return false;
                    }
                }
                catch (InputTakenOver)
                {
                    held.Reason = "user_takeover";
                    cancel = true;
                }
                catch (NativeAppDragUncertain)
                {
                    held.Uncertain = true;
                    held.UncertainUp = true;
                    held.RetryAfter = Uptime + 250;
                    // Release delivery remains unknown. A separate owner
                    // can still confirm cancellation of the reservation,
                    // allowing unrelated input without ever replaying UP.
                    if (owner != null)
                    {
                        try
                        {
                            owner.CancelPair();
                            held.Lease.Dispose();
                            held.Lease = null;
                            ended = held;
                            held = null;
                        }
                        catch { return false; }
                    }
                    return false;
                }
                catch (NativeDragRecipientGone)
                {
                    cancel = true;
                }
                catch (DirectedNotSent)
                {
                    // Retire the original reservation, never retry this UP.
                    cancel = true;
                }
                catch
                {
                    held.Uncertain = true;
                    held.RetryAfter = Uptime + 250;
                    if (submitting && held.Scope == null)
                    {
                        // The provider may have committed UP before losing
                        // its reply. Retire our lease without a second UP.
                        held.UncertainUp = true;
                        try { held.Lease.Dispose(); }
                        catch { return false; }
                        held.Lease = null;
                        ended = held;
                        held = null;
                    }
                    return false;
                }
            }
            if (cancel)
            {
                // The original HWND can disappear before the owner sees UP.
                // End the private reservation too, without rebinding a child.
                // The sender can confirm it has stopped without being able to
                // attribute the new capture. Retire the lease in that case.
                try { if (owner != null && !owner.CancelPair()) held.CaptureUnknown = true; }
                catch
                {
                    held.Uncertain = held.UncertainUp = true;
                    return false;
                }
                held.ReleaseDispatch = "notDispatched";
            }
            var closed = held;
            if (closed.ReleaseDispatch == null) closed.ReleaseDispatch = needsUp ? "dispatched" : "notDispatched";
            closed.Pressed = false;
            closed.Uncertain = false;
            try { closed.Lease.Dispose(); }
            catch { closed.RetryAfter = Uptime + 250; return false; }
            closed.Lease = null;
            held = null;
            ended = closed;
            return !closed.CaptureUnknown;
        }

        public object Execute(string kind, Dictionary<string, object> parameters,
                              Dictionary<string, object> target, Request request)
        {
            return Invoke(() => ExecuteCore(kind, parameters, target, null, request), request);
        }

        public object ExecuteApp(string kind, Dictionary<string, object> parameters,
            Dictionary<string, object> target, Dictionary<string, object> endpoint, Request request)
        {
            return Invoke(() => ExecuteCore(kind, parameters, target, endpoint, request, true), request);
        }
        static bool SameScope(Dictionary<string, object> a, Dictionary<string, object> b)
        {
            foreach (var key in new[] { "session", "instance", "rootWindow", "surface" })
                if (!a.ContainsKey(key) || !b.ContainsKey(key) || !Equals(a[key], b[key])) return false;
            return true;
        }
        object ExecuteCore(string kind, Dictionary<string, object> parameters,
                           Dictionary<string, object> target, Dictionary<string, object> endpoint, Request request,
                           bool directed = false)
        {
            request.Check(); // A queued command never receives a fresh budget after expiry/cancellation.
            var effects = new List<object>();
            var receipt = Wire.Obj("target", target, "dispatch", "notDispatched", "confirmation", "unavailable",
                "detail", "No held pointer input dispatched.", "preparation", new string[0], "cleanup", "complete",
                "errorCode", null, "retryReason", null, "context", null);
            string transport = directed ? "process" : "globalHID";
            string mechanism = directed ? "SendMessageTimeoutW" : "SendInput";
            int accepted = 0;
            INativeDragInput prepared = null, recipient = null;
            bool inFlight = false, ownsScope = false, cleanupDispatched = false;
            CancellationTokenSource cancel;
            lock (cancellationGate) active = cancel = CancellationTokenSource.CreateLinkedTokenSource(request.Token);
            var r = new Request(cancel.Token, 0, request.GlobalInputAllowed)
                { Deadline = request.Deadline };
            Action<NativePointerEvent[]> send = events =>
            {
                if (TakeoverPending()) throw new InputTakenOver();
                held.Input.RequireDesktop();
                recipient = held.Input;
                r.Sending();
                inFlight = true;
                bool pressing = Array.Exists(events, e => (e.Flags & 2) != 0);
                if (pressing) held.Uncertain = true;
                int count;
                try
                {
                    count = directed ? held.Input.Send(events, r)
                        : r.SystemInput.Send("input", events.Length, () => held.Input.Send(events, r));
                }
                catch (DirectedNotSent)
                {
                    inFlight = false;
                    if (pressing) held.Uncertain = false;
                    throw;
                }
                if (count < 0 || count > events.Length) throw new Failure("execution_unknown", "invalid native held event count");
                inFlight = false;
                if (pressing)
                {
                    held.Uncertain = false;
                    for (int index = 0; index < count; index++)
                        if ((events[index].Flags & 2) != 0) { held.Pressed = true; held.Started = true; }
                }
                accepted += count;
                if (count != events.Length)
                    throw new Failure(accepted == 0 ? "input_unavailable" : "execution_unknown", mechanism + " accepted only " + count + " of " + events.Length + " held events");
            };
            try
            {
                if (!directed) NativeGlobalInput.Require(r.GlobalInputAllowed);
                AdmitCore(kind, parameters, !directed);
                var current = held ?? (ended != null && ended.Id == Wire.Str(parameters, "gestureId") ? ended : null);
                if (current != null && ((current.Scope != null) != directed || directed && !SameScope(current.Scope, target)))
                    throw new Failure("stale_target", "drag continuation must retain its original application window");
                ownsScope = true;
                bool single = directed && kind == "drag";
                var value = new NativeDragRequest(kind, parameters);
                r.Check();
                if (kind == "drag_begin" || single)
                {
                    var point = new NativePointerPoint(value.X, value.Y);
                    var selected = directed ? createAppInput(endpoint, r) : input;
                    var lease = selected.Acquire(r);
                    try
                    {
                        selected.RequireIdle(r);
                        var canvas = selected.Screen(new[] { point }, r);
                        held = new Held { Id = value.Id, Point = point, Timeout = value.Timeout,
                                          Deadline = Uptime + value.Timeout, Canvas = canvas, Lease = new SharedLease(lease), Input = selected,
                                          Scope = directed ? new Dictionary<string, object>(target) : null };
                    }
                    catch { lease.Dispose(); throw; }
                    if (!directed) { send(new[] { Move(point, held.Canvas) }); r.Wait(15); }
                    var reservation = selected as INativeAppDragReservation;
                    if (reservation != null)
                    {
                        prepared = selected;
                        reservation.Reserve(r, value.Timeout);
                    }
                    held.Deadline = Uptime + value.Timeout;
                    send(new[] { new NativePointerEvent(2, point.X, point.Y) });
                }
                if (kind == "drag_move" || single)
                {
                    var appContext = held.Input as INativeAppDragContext;
                    if (directed && !single && appContext != null) held.Point = appContext.Resume(endpoint, r);
                    var from = held.Point;
                    var to = single ? new NativePointerPoint(value.EndX, value.EndY) : new NativePointerPoint(value.X, value.Y);
                    var canvas = held.Input.Screen(new[] { from, to }, r);
                    if (canvas.X != held.Canvas.X || canvas.Y != held.Canvas.Y ||
                        canvas.NativeWidth != held.Canvas.NativeWidth || canvas.NativeHeight != held.Canvas.NativeHeight)
                        throw new Failure("stale_target", "display topology changed during the held drag");
                    double distance = Math.Sqrt(Math.Pow((double)to.X - from.X, 2) + Math.Pow((double)to.Y - from.Y, 2));
                    int count = Math.Max(1, (int)Math.Min(60, Math.Ceiling(distance / 8)));
                    for (int step = 1; step <= count; step++)
                    {
                        r.Wait(12);
                        if (Uptime >= held.Deadline)
                        {
                            Release("expired");
                            throw new Failure("stale_target", "drag gesture expired; no further movement sent");
                        }
                        var point = new NativePointerPoint((int)Math.Round(from.X + ((double)to.X - from.X) * step / count),
                                                           (int)Math.Round(from.Y + ((double)to.Y - from.Y) * step / count));
                        send(new[] { Move(point, canvas) });
                        held.Point = point;
                    }
                }
                if (kind == "drag_end" || single)
                {
                    var ending = held ?? current;
                    if (held == null && ending.UncertainUp)
                        throw new Failure("execution_unknown", "the earlier release was not acknowledged; no second UP was sent");
                    bool completed = true;
                    if (held != null)
                    {
                        recipient = ending.Input;
                        bool sendsUp = ending.Pressed || ending.Uncertain;
                        if (sendsUp) r.Sending();
                        completed = Release("explicit_release", r);
                        if (sendsUp && !ending.Pressed && !ending.Uncertain && ending.ReleaseDispatch != "notDispatched") accepted++;
                    }
                    if (ending.CaptureUnknown)
                    {
                        receipt["cleanup"] = "failed";
                        throw new Failure("execution_unknown", "capture changed during handoff; original cancellation unconfirmed, no mouse-up sent");
                    }
                    if (single && ending.ReleaseDispatch == "notDispatched")
                        throw new Failure("stale_target", "original drag recipient disappeared before release");
                    if (!completed)
                    {
                        inFlight = ending.Uncertain;
                        if (!directed && ending.UncertainUp) receipt["cleanup"] = "failed";
                        throw new Failure("execution_unknown", "mouse-up or input lease cleanup was not confirmed");
                    }
                }
                receipt["dispatch"] = accepted == 0 ? "notDispatched" : "dispatched";
                if (accepted == 0) receipt["confirmation"] = "confirmed";
                receipt["detail"] = accepted == 0 ? "Gesture already ended; no input repeated."
                    : PointerDelivery.DragMechanism(recipient, mechanism) + " accepted " + accepted + " held pointer events.";
                if (directed && kind == "drag_end" && ended != null && ended.ReleaseDispatch == "notDispatched")
                    receipt["detail"] = ended.Reason == "user_takeover"
                        ? "Directed drag relinquished to the user; no mouse-up dispatched."
                        : "Original directed recipient unavailable; no mouse-up dispatched.";
            }
            catch (Exception error)
            {
                var failure = error as Failure;
                receipt["errorCode"] = failure == null ? "execution_unknown" : failure.Code;
                receipt["dispatch"] = accepted > 0 ? "partial" : inFlight ? "unknown" : "notDispatched";
                receipt["detail"] = error.Message + "; accepted events: " + accepted + ".";
                if (ownsScope && held != null && held.Id == Wire.Str(parameters, "gestureId"))
                {
                    var closing = held;
                    bool needsUp = closing.Pressed || closing.Uncertain;
                    bool clean = Release(error is InputTakenOver ? "user_takeover" :
                        failure != null && failure.Code == "cancelled" ? "cancelled" : "operation_failed",
                        cleanup: r.SystemInput);
                    bool released = needsUp && clean && closing.ReleaseDispatch == "dispatched";
                    receipt["cleanup"] = clean ? "complete" : "failed";
                    if (directed && released) { cleanupDispatched = true; receipt["dispatch"] = "partial"; }
                    effects.Add(Wire.Obj("stage", "cleanup", "device", "mouse", "transport", transport, "mechanism", mechanism,
                        "state", released ? "invoked" : clean ? "notInvoked" : "possible"));
                }
            }
            finally
            {
                lock (cancellationGate) { active = null; cancel.Dispose(); }
                request.Effect |= accepted > 0 || inFlight || cleanupDispatched;
                request.Dispatched |= accepted > 0 || inFlight || cleanupDispatched;
            }
            effects.Insert(0, Wire.Obj("stage", "input", "device", "mouse", "transport", transport,
                "mechanism", PointerDelivery.DragMechanism(recipient, mechanism),
                "state", inFlight ? "possible" : accepted > 0 ? "invoked" : "notInvoked"));
            bool entry = NativePointerEntry.Record(effects, prepared);
            PointerDelivery.Record(effects, recipient ?? prepared);
            var reserved = prepared as INativeAppDragReservation;
            if (reserved != null && reserved.HandoffEffect != null)
            {
                request.Effect = true;
                receipt["preparation"] = entry ? new[] { "dragHandoff", "localMouseEntry" } : new[] { "dragHandoff" };
                effects.Insert(0, Wire.Obj("stage", "preparation", "device", "mouse", "transport", "process",
                    "mechanism", "dragHandoff", "state", reserved.HandoffEffect));
            }
            else if (entry)
            {
                request.Effect = true;
                receipt["preparation"] = new[] { "localMouseEntry" };
            }
            receipt["impact"] = Wire.Obj("coverage", "complete", "effects", effects, "foregroundChanged", "unknown", "clipboardRestoration", "notUsed");
            if (!directed) r.SystemInput.Include(receipt);
            return receipt;
        }

        internal void Stop(string reason)
        {
            lock (cancellationGate) if (active != null) active.Cancel();
            if (stopping) return;
            if (!(bool)Invoke(() => { ReturnCompanion(); return Release(reason); }, new Request(CancellationToken.None, 1500)))
                throw new Failure("execution_unknown", "held mouse-up or input lease cleanup was not confirmed");
        }
        public void Dispose()
        {
            if (stopping) return;
            try { Stop("connection_closed"); }
            finally
            {
                stopping = true;
                queue.CompleteAdding();
                thread.Join(1500);
            }
        }
    }
}
