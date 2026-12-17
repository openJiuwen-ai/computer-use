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
            internal Action<uint> After;
            public void Refresh(Request request)
            {
                request.Check();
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
        }

        internal static void Run()
        {
            MessagePointReceipts();
            QueuedClickReceipt();
            QueuedDragReceipts();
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
            Check(!QueueRecipient.Conflicts(editor, IntPtr.Zero, IntPtr.Zero) &&
                  !QueueRecipient.Conflicts(editor, editor, other) &&
                   QueueRecipient.Conflicts(editor, other, editor) &&
                   QueueRecipient.Conflicts(editor, IntPtr.Zero, other),
                  "an empty inactive focus overruled a retained editor or live focus lost priority");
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
