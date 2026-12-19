// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;

namespace ComputerUse.Windows
{
    internal static class DirectedInputTests
    {
        sealed class Point : INativeWindowPoint, INativeWindowPair, INativePointerEntry, INativePointerDelivery
        {
            readonly PointerDelivery use = new PointerDelivery();
            public PointerDelivery Delivery { get { return use; } }
            public string EntryEffect { get { return Events.Count == 0 ? null : "invoked"; } }
            internal bool Owner = true;
            internal int Cancelled, Prepared, ExpireOn;
            internal bool RevokeOnRefresh;
            public void CancelPair() { Cancelled++; }
            internal readonly List<uint> Events = new List<uint>();
            internal readonly List<bool> ResolveChild = new List<bool>();
            internal Action<uint> After;
            public void Refresh(Request request, bool resolveChild)
            {
                request.Check();
                ResolveChild.Add(resolveChild);
                if (RevokeOnRefresh) Owner = false;
            }
            public bool DoubleClicks { get { return true; } }
            public void Send(uint message, int buttons, int timeout, Action entering)
            {
                Prepared++; // A captured surface can receive MOVE before entering DOWN.
                entering();
                if (Prepared == ExpireOn) new DirectedDeadline(100, () => true).Remaining(110, timeout);
                Events.Add(message);
                if (After != null) After(message);
            }
        }

        static void Check(bool ok, string reason) { if (!ok) throw new Exception(reason); }

        static NativeWriteOperation Op(Point point, string kind, Dictionary<string, object> args)
        {
            return new NativeWriteOperation(Wire.Obj(), Wire.Obj("kind", kind, "parameters", args),
                clickV1: kind == "click", sameOwner: () => point.Owner);
        }

        static void Click(int stop)
        {
            var point = new Point { Owner = stop != 0 };
            point.After = message => { if (point.Events.Count == stop) point.Owner = false; };
            var op = Op(point, "click", Wire.Obj("count", 2));
            var r = new Request(CancellationToken.None, 2000);
            var contract = new NativeInputContract { WindowPoint = point };
            op.Click.StartAttempt();
            try { NativeWindowMessageClick.Execute(op, contract, r, Wire.Obj()); }
            catch (InputTakenOver) { }
            Check(point.Events.Count == (Math.Min(stop, 4)),
                  "a directed click continued after the user took over at event " + stop);
            Check(stop > 3 || op.InputRevoked, "takeover was available for another route");
            Check(stop != 0 || !op.Click.HasRequestedInput && !r.Dispatched, "phantom mouse input");
            Check(point.Cancelled == (stop == 1 || stop == 3 ? 1 : 0),
                  "an interrupted DOWN was completed as a click or cancelled twice");
        }

        static void PointReceiver(bool wheel, bool element)
        {
            var point = new Point();
            var op = Op(point, wheel ? "scroll" : "click", wheel ? Wire.Obj("pages", 2, "direction", "down")
                                                                  : Wire.Obj("count", 2));
            var request = new Request(CancellationToken.None, 2000);
            var contract = new NativeInputContract {
                Target = Wire.Obj("node", element ? "button" : null, "capture", element ? null : "image"),
                WindowPoint = point
            };
            if (wheel) NativeWindowWheel.Execute(op, contract, request, Wire.Obj());
            else
            {
                op.Click.StartAttempt();
                NativeWindowMessageClick.Execute(op, contract, request, Wire.Obj());
            }
            Check(point.ResolveChild.SequenceEqual(new[] { !element, false }) &&
                  point.Events.Count == (wheel ? 2 : 4),
                  "only the first message at a window image point may resolve the current child");
        }

        static void RevokeBeforePreparation(bool wheel)
        {
            var point = new Point { RevokeOnRefresh = true };
            var op = Op(point, wheel ? "scroll" : "click", Wire.Obj("pages", 1, "direction", "down"));
            var r = new Request(CancellationToken.None, 1000);
            var contract = new NativeInputContract { WindowPoint = point };
            if (wheel) NativeWindowWheel.Execute(op, contract, r, Wire.Obj());
            else
            {
                op.Click.StartAttempt();
                try { NativeWindowMessageClick.Execute(op, contract, r, Wire.Obj()); }
                catch (InputTakenOver) { }
            }
            Check(op.InputRevoked && point.Prepared == 0 && !r.Effect && !r.Dispatched,
                  "local capture preparation survived takeover during refresh");
        }

        static void UnknownRelease()
        {
            var point = new Point();
            point.After = message => {
                if (message == 0x202) throw new Failure("execution_unknown", "unacknowledged UP");
            };
            var op = Op(point, "click", Wire.Obj("count", 2));
            op.Click.StartAttempt();
            try
            {
                NativeWindowMessageClick.Execute(op, new NativeInputContract { WindowPoint = point },
                    new Request(CancellationToken.None, 1000), Wire.Obj());
                throw new Exception("a timed-out release was reported as a completed click");
            }
            catch (Failure error) { Check(error.Code == "execution_unknown", "changed UP failure"); }
            Check(point.Events.SequenceEqual(new uint[] { 0x201, 0x202 }) && point.Cancelled == 1 &&
                  op.Click.CallInFlight && op.Cleanup == "complete",
                  "an uncertain release must retire its pair independently of delivery without replaying UP");
        }

        static void ConfirmedEmptyDispatch(int eventIndex, bool wheel)
        {
            var point = new Point { ExpireOn = eventIndex };
            var op = Op(point, wheel ? "scroll" : "click",
                        wheel ? Wire.Obj("pages", 2, "direction", "down") : Wire.Obj("count", 2));
            var contract = new NativeInputContract { WindowPoint = point };
            var r = new Request(CancellationToken.None, 2000);
            var result = Wire.Obj("dispatch", "notDispatched");
            bool previous = eventIndex > 1;
            if (wheel)
            {
                NativeWindowWheel.Execute(op, contract, r, result);
                Check(Equals(result["dispatch"], previous ? "partial" : "notDispatched") &&
                      op.Dispatched == previous, "an expired wheel page became a sent event");
            }
            else
            {
                op.Click.StartAttempt();
                try { NativeWindowMessageClick.Execute(op, contract, r, result); }
                catch (Failure error) { Check(error.Code == "deadline_exceeded", "unexpected refusal"); }
                Check(!op.Click.CallInFlight && op.Click.Dispatch == (previous ? "partial" : "notDispatched") &&
                      op.Click.AcceptedEvents == eventIndex - 1 && point.Cancelled == 1,
                      "a recovery notice without a sent event became unknown or lost earlier clicks");
                var evidence = Wire.Object(op.Click.Evidence(Wire.Obj(), "windows.windowMessage", null));
                var delivery = Wire.Object(evidence["transportEvidence"]);
                Check(Equals(delivery["kind"], previous ? "posted" : "none") &&
                      Equals(delivery["callEntered"], previous) && Equals(delivery["callReturned"], previous) &&
                      op.Click.AttemptedEvents == eventIndex - 1, "unsent event counted as a transport entry");
                var cleanup = Wire.Array(Wire.Object(result["impact"])["effects"]).Select(Wire.Object)
                    .Single(effect => Equals(effect["stage"], "cleanup"));
                Check(Equals(cleanup["mechanism"], "DirectedInput.Cancel") && Equals(cleanup["state"], "invoked"),
                      "cancelling the reservation was reported as a mouse message");
            }
            Check(point.Events.Count == eventIndex - 1 && r.Dispatched == previous,
                  "a refused event changed the accepted count or paired with a synthetic release");
        }

        static void MessagePointReceipts()
        {
            var receipt = new PointerDelivery();
            var effects = new List<object>();
            receipt.Record(effects);
            Check(effects.Count == 0, "idle recipient reported a message point");
            receipt.MessagePoint(false);
            receipt.MessagePoint(true);
            receipt.Record(effects);
            Check(effects.Count == 1 && Equals(Wire.Object(effects[0])["state"], "invoked") &&
                  Equals(Wire.Object(effects[0])["mechanism"], "PostThreadMessageW(WM_MOUSEMOVE)"),
                  "posting a message point claimed a receiver read or hid an earlier post");
            effects.Clear();
            receipt.Record(effects);
            Check(effects.Count == 0, "position facts leaked into the next command");
            receipt.MessagePoint(false);
            receipt.Record(effects);
            Check(effects.Count == 1 && Equals(Wire.Object(effects[0])["state"], "possible"),
                  "a lost reply confirmed a message point");
            effects.Clear();
            var entry = Wire.Obj("stage", "preparation");
            var press = Wire.Obj("stage", "input");
            effects.Add(entry);
            effects.Add(press);
            receipt.MessagePoint(true);
            receipt.Record(effects);
            Check(effects.Count == 3 && effects[0] == entry && effects[2] == press &&
                  Equals(Wire.Object(effects[1])["stage"], "preparation"),
                  "the thread message appeared after the input it prepared");
        }

        static void QueuedClickReceipt()
        {
            int state;
            Check(PointerFrame.Mapped(0, 0) && PointerFrame.Mapped(-1, 0) && PointerFrame.Mapped(3, 5) &&
                  !PointerFrame.Mapped(0, 5), "A zero pixel mapping can succeed, including at a shared screen origin.");
            Check(PointerFrame.Message(0x201, 0x202, true, false, 5, out state) == 0xa1 && state == 5 &&
                  PointerFrame.Message(0x201, 0x202, false, false, 5, out state) == 0xa0 && state == 5 &&
                  PointerFrame.Message(0x201, 0x202, false, true, 5, out state) == 0xa2 && state == 5,
                  "A non-client MOVE must not terminate or restart the same button sequence.");
            Check(PointerFrame.Message(0x201, 0x202, false, false, null, out state) == 0x200 && state == 1 &&
                  PointerFrame.Message(0x201, 0x202, false, true, null, out state) == 0x202 && state == 0,
                  "Only the remaining suffix uses client coordinates when the original window takes capture.");
            Check(PointerFrame.Message(0x209, 0x208, true, false, PointerFrame.Pending, out state) == 0xa9 && state == 0 &&
                  PointerFrame.Message(0x204, 0x205, false, true, 5, out state) == 0xa5 && state == 5,
                  "A frame gesture retains middle double-click, right release and unresolved hit semantics.");
            Check(PointerFrame.Refresh(PointerFrame.Pending, 2) == 2 &&
                  PointerFrame.Refresh(5, PointerFrame.Pending) == 5 &&
                  PointerFrame.Refresh(0, PointerFrame.Pending) == 0,
                  "a timed-out non-client hit test must retain or acquire an independent frame hit");
            foreach (int? changed in new int?[] { null, 20, 0 })
            {
                try
                {
                    PointerFrame.Refresh(2, changed);
                    throw new Exception("a confirmed different region cannot receive an old frame press");
                }
                catch (Failure failure) { if (failure.Code != "input_unavailable") throw; }
            }
            Check(PointerDelivery.PreferQueue(0x201, true, null) &&
                  PointerDelivery.PreferQueue(0x201, true, "1") &&
                  !PointerDelivery.PreferQueue(0x201, true, "0") &&
                  !PointerDelivery.PreferQueue(0x201, false, null) &&
                  !PointerDelivery.PreferQueue(0x204, true, null),
                  "a single background surface must be able to pump the original button pair by default");
            var point = new Point();
            point.Delivery.QueuedButtons = true;
            var op = Op(point, "click", Wire.Obj());
            var receipt = Wire.Obj();
            op.Click.StartAttempt();
            NativeWindowMessageClick.Execute(op, new NativeInputContract { WindowPoint = point },
                new Request(CancellationToken.None, 1000), receipt);
            var effects = (List<object>)Wire.Object(receipt["impact"])["effects"];
            var input = effects.Select(Wire.Object).Single(e => Equals(e["stage"], "input"));
            Check(Equals(input["mechanism"], "PostMessageW") && !((string)receipt["detail"]).Contains("processed"),
                  "a queued button claimed synchronous processing");
            Check(op.Click.AcceptedEvents == 2 && op.Click.Dispatch == "dispatched",
                  "the queued pair lost its two dispatch acknowledgements");
        }

        static void QueuedDragReceipts()
        {
            var point = new Point();
            var use = point.Delivery;
            use.QueuedButtons = true;
            var effects = new List<object>();
            const string sent = "SendMessageTimeoutW";
            const string released = "SendNotifyMessageW(WM_MOUSEMOVE) + PostMessageW";
            use.DragCommand("press");
            Check(PointerDelivery.DragMechanism(point, sent) == "PostMessageW", "press used the wrong transport");
            use.Record(effects);
            use.DragCommand("up");
            Check(PointerDelivery.DragMechanism(point, sent) == "PostMessageW", "stationary release added a MOVE");
            use.Record(effects);
            use.DragCommand("press");
            use.Record(effects);
            use.DragCommand("move");
            Check(PointerDelivery.DragMechanism(point, sent) == sent, "a held move repeated the press");
            use.Record(effects);
            use.DragCommand("up");
            Check(PointerDelivery.DragMechanism(point, sent) == released, "a held release lost its endpoint");
            use.Record(effects);
            use.DragCommand("press");
            use.DragCommand("move");
            use.DragCommand("up");
            Check(PointerDelivery.DragMechanism(point, sent) == sent + " + " + released,
                  "a single drag lost one of its transports");
            use.Record(effects);
            use.QueuedFrame = true;
            foreach (var operation in new[] { "press", "move", "move", "up" })
            {
                use.DragCommand(operation);
                Check(PointerDelivery.DragMechanism(point, sent) == "PostMessageW",
                      "a frame " + operation + " claimed a synchronous or duplicate client event");
                use.Record(effects);
            }
        }

        internal static void Run()
        {
            foreach (bool wheel in new[] { false, true })
                foreach (bool element in new[] { false, true }) PointReceiver(wheel, element);
            MessagePointReceipts();
            QueuedClickReceipt();
            QueuedDragReceipts();
            var local = new Failure("input_unavailable", "queue changed during reservation");
            var before = DirectedNotSent.FromOwner(local, "press", false, true) as DirectedNotSent;
            Check(before != null && before.PointPosted == true && before.Code == local.Code,
                  "an owner-side failure before DOWN lost its zero-dispatch proof or marker");
            Check(DirectedNotSent.FromOwner(local, "press", true, false) == local &&
                  DirectedNotSent.FromOwner(local, "up", false, false) == local &&
                  DirectedNotSent.FromOwner(local, "move", false, false) == local &&
                  DirectedNotSent.FromOwner(new InputTakenOver(), "press", false, false) is InputTakenOver,
                  "an unresolved delivery or revoked owner was marked as a retryable press");
            DirectedDeadline.BeforeWrite(new Request(CancellationToken.None, 1000));
            try { DirectedDeadline.BeforeWrite(new Request(CancellationToken.None, -1)); throw new Exception("late write"); }
            catch (DirectedNotSent e) { if (e.Code != "deadline_exceeded") throw; }
            try { DirectedDeadline.BeforeWrite(new Request(new CancellationToken(true), 500)); throw new Exception("cancelled write"); }
            catch (DirectedNotSent e) { if (e.Code != "cancelled") throw; }
            bool owner = true;
            var expiry = new DirectedDeadline(540, () => owner);
            if (expiry.Remaining(240, 500) != 300 || expiry.Remaining(420, 100) != 100)
                throw new Exception("queue preparation time was added back to the command budget");
            try { expiry.Remaining(540, 500); throw new Exception("a late press proceeded"); }
            catch (Failure e) { if (e.Code != "deadline_exceeded") throw; }
            owner = false;
            Check(expiry.ObservationBudget(539) == 1 && expiry.ObservationBudget(541) == 0,
                  "post-dispatch observation gained a new deadline or reclassified a delivered event");
            try { expiry.Remaining(300, 500); throw new Exception("an orphan press proceeded"); }
            catch (Failure e) { if (e.Code != "input_unavailable") throw; }
            ConfirmedEmptyDispatch(1, false);
            ConfirmedEmptyDispatch(2, false);
            ConfirmedEmptyDispatch(3, false);
            ConfirmedEmptyDispatch(1, true);
            ConfirmedEmptyDispatch(2, true);
            RevokeBeforePreparation(false);
            RevokeBeforePreparation(true);
            UnknownRelease();
            var editor = new IntPtr(17);
            var other = new IntPtr(18);
            // A foreground event arrived before the real switch. The next
            // operation starts after it, then the editor signals local activation.
            IntPtr current = editor;
            var history = new ForegroundHistory(() => current);
            long baseline, count;
            history.Sample(out count);
            current = other;
            history.Sample(out baseline);
            Check(history.Sample(out count) == other && count == baseline, "late event revoked a new operation");
            current = IntPtr.Zero;
            history.Sample(out count);
            Check(count == baseline, "a missing observation is not an ownership transition");
            current = editor;
            history.Sample(out count);
            current = other;
            history.Sample(out count);
            Check(count == baseline + 2, "a real change and return was lost");
            uint? activity = 1;
            bool pressed = false;
            var watch = history.Observe(editor, () => activity, () => pressed);
            current = new IntPtr(19);
            activity = 2;
            Check(watch(), "user typing in a different foreground window revoked the editor");
            current = editor;
            history.Sample(out count);
            activity = null;
            Check(watch(), "missing activity or a programmatic activation was treated as user input");
            activity = 3;
            Check(!watch(), "new activity while the user has the target was ignored");
            current = other;
            Check(!watch(), "a real takeover was forgotten after leaving the editor");
            watch = history.Observe(editor, () => activity, () => pressed);
            pressed = true;
            history.Sample(out count);
            pressed = false;
            Check(!watch(), "a user press on the target between dispatches was lost");
            var movement = new PointerEntry();
            Check(!movement.Observe(false, false, 0, 0) && !movement.Observe(false, true, 4, 5) &&
                  !movement.Observe(false, false, 0, 0) && !movement.Observe(false, true, 4, 5) &&
                  movement.Observe(false, true, 6, 5) && !movement.Observe(false, true, 6, 5) &&
                  movement.Observe(false, true, 4, 5) && new PointerEntry().Observe(true, false, 0, 0),
                  "only a real press or observed movement should transfer a held pointer");
            int checkedOwner = 0;
            var busyQueue = PointerEntry.TryCapture<object>(
                () => { throw new Failure("input_unavailable", "cannot borrow this queue"); },
                () => checkedOwner++);
            Check(busyQueue == null && checkedOwner == 1, "an optional capture consumed the original address");
            Check(PointerEntry.TryCapture<object>(() => null, () => checkedOwner++) == null && checkedOwner == 2,
                  "a queue that cannot associate needs the same final target check");
            foreach (Failure terminal in new Failure[] { new InputTakenOver(),
                new Failure("cancelled", "stop"), new Failure("execution_unknown", "cleanup pending"),
                new Failure("stale_target", "window closed"), new DirectedNotSent("input_unavailable", "peer closed") })
            {
                bool stopped = false;
                try { PointerEntry.TryCapture<object>(() => { throw terminal; }, () => checkedOwner++); }
                catch (Failure error) { stopped = error == terminal; }
                Check(stopped && checkedOwner == 2, "a terminal failure fell through to an unsafe press");
            }
            var nested = new DragCaptureTransfer(editor, 4);
            nested.Changed(8, other, 99, 3);
            Check(!nested.Owns(other, 4, 3), "a parallel queue became a drag cleanup target");
            nested.Changed(9, editor, 4, 1);
            nested.Changed(8, other, 4, 3);
            Check(nested.Owns(other, 4, 3) && !nested.Owns(other, 4, 4) && !nested.Owns(other, 5, 3),
                  "the in-flight drag must own exactly one capture lifetime");
            nested.Changed(9, other, 4, 3);
            nested.Changed(8, other, 4, 3);
            Check(!nested.Owns(other, 4, 3), "a new capture on the same HWND became a cancellation target");
            var late = new DragCaptureTransfer(editor, 4);
            late.Changed(8, other, 4, 3);
            Check(!late.Owns(other, 4, 3), "a later capture without the original release was attributed to MOVE");
            Check(!QueueRecipient.Conflicts(editor, IntPtr.Zero, IntPtr.Zero) &&
                  !QueueRecipient.Conflicts(editor, editor, other) &&
                   QueueRecipient.Conflicts(editor, other, editor) &&
                   QueueRecipient.Conflicts(editor, IntPtr.Zero, other),
                  "an empty inactive focus overruled a retained editor or live focus lost priority");
            Check(!QueueRecipient.Conflicts(other, editor, editor, other) &&
                   QueueRecipient.Conflicts(editor, editor, editor, other),
                   "a modal menu lost the application key to the editor behind it");
            Check(!QueueRecipient.PointerConflict(null, false, IntPtr.Zero) &&
                  !QueueRecipient.PointerConflict(null, false, editor) &&
                  !QueueRecipient.PointerConflict(editor, false, editor) &&
                  QueueRecipient.PointerConflict(other, false, editor) &&
                  QueueRecipient.PointerConflict(IntPtr.Zero, true, IntPtr.Zero),
                  "an unavailable queue dropped an addressed mouse pair, or a conflicting capture was ignored");
            Click(0); Click(1); Click(2); Click(3); Click(5);
            var p = new Point();
            p.After = message => p.Owner = false;
            var op = Op(p, "scroll", Wire.Obj("direction", "down", "pages", 3));
            var receipt = Wire.Obj();
            NativeWindowWheel.Execute(op, new NativeInputContract { WindowPoint = p },
                                      new Request(CancellationToken.None, 2000), receipt);
            Check(p.Events.Count == 1 && op.InputRevoked && Equals(receipt["dispatch"], "partial"),
                  "wheel continued across the ownership boundary");
            Check(receipt.ContainsKey("preparation") && Wire.Array(receipt["preparation"]).Single().Equals("localMouseEntry"),
                  "the interrupted wheel omitted its captured approach");
        }
    }
}
