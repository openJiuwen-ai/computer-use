// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Threading;

namespace ComputerUse.Windows
{
    // A reservation is read-only. The caller marks the first possible
    // dispatch immediately before sending the separate press command.
    internal sealed class DirectedInputClient
    {
        readonly Func<Dictionary<string, object>, Request, object> call;
        readonly string id = Guid.NewGuid().ToString("N");
        readonly Window root, receiver;
        readonly string surface;
        bool reserved, document;
        PointerDelivery delivery;
        DirectedInputPeer inputOwner, driver;
        EventWaitHandle handoff;
        internal bool TakenOver { get { return handoff != null && handoff.WaitOne(0); } }
        NativeWindowKey keyReceipt;
        internal static string SignalName(string id)
        {
            return @"Local\ComputerUse.DragHandoff." + Guid.ParseExact(id, "N").ToString("N");
        }
        void Finish()
        {
            reserved = false;
            if (inputOwner != null) { inputOwner.Dispose(); inputOwner = null; }
            if (driver != null) { driver.Dispose(); driver = null; }
            if (handoff != null)
            {
                handoff.Dispose();
                handoff = null;
            }
        }
        internal string HandoffEffect { get; private set; }
        internal string EntryEffect { get; private set; }

        internal DirectedInputClient(Func<Dictionary<string, object>, Request, object> call, string surface,
                                     Window root, Window receiver)
        {
            this.call = call;
            this.surface = surface;
            this.root = root;
            this.receiver = receiver;
        }

        internal static object Identity(Window window)
        {
            window.Validate();
            return Wire.Obj("handle", window.Handle.ToInt64().ToString(), "pid", (long)window.Pid,
                            "started", window.Started.ToString());
        }

        // A one-shot pair starts at reservation in the owner. Its outer
        // bound must also allow for launch and the initial pipe round trip.
        Dictionary<string, object> Open(string kind, int duration = DirectedReservation.SetupMs + DirectedReservation.PairMs)
        {
            return Wire.Obj("op", "reserve", "kind", kind, "root", Identity(root), "source", Identity(receiver),
                            "expires", NativeDragSession.Uptime + duration);
        }

        object Post(Dictionary<string, object> command, int timeout, Request request)
        {
            command["id"] = id;
            var envelope = Wire.Obj("command", command, "timeout", timeout);
            // Only the request-scoped UIA proxy needs the parent checkpoint
            // key. Held drags are already in the stable driver.
            if (surface != null && Equals(command["op"], "reserve")) envelope["surface"] = surface;
            return call(envelope, request ?? new Request(CancellationToken.None, 1000));
        }

        void ReservePointer(Dictionary<string, object> command, Request request, PointerDelivery use)
        {
            var response = Post(command, 500, request);
            reserved = true;
            delivery = use;
            // Only a drag can request an input handoff surface. It may
            // rely on capture established by the application during DOWN.
            var plan = response is bool ? null : Wire.Object(response);
            use.QueuedButtons = plan != null && Wire.Bool(plan, "queuedButtons");
            bool prepare = plan == null ? (bool)response : Wire.Bool(plan, "entry");
            bool show = plan != null && Wire.Bool(plan, "handoff");
            if (!prepare && !show) return;
            request.Check();
            var journal = request.ClickPreparation;
            var entry = !prepare || journal == null ? null : journal.Preparing("localMouseEntry");
            // Capture and a client MOVE can change hover state. Preserve
            // this even if the caller never gets as far as the first DOWN.
            if (show) HandoffEffect = "possible";
            if (prepare) EntryEffect = "possible";
            request.Effect = true;
            var prepared = SendEvent(Wire.Obj("op", "prepare"), 500, request);
            if (show && Wire.Bool(Wire.Object(prepared), "shown")) HandoffEffect = "invoked";
            if (prepare) EntryEffect = Wire.Str(Wire.Object(prepared), "entryEffect");
            if (entry != null)
            {
                entry.Dispatch = EntryEffect == "invoked" ? "dispatched" :
                    EntryEffect == "notInvoked" ? "notDispatched" : "unknown";
                entry.Observation = EntryEffect == "invoked" ? "confirmed" :
                    EntryEffect == "notInvoked" ? "unavailable" : "unknown";
            }
        }

        static void Anchor(Dictionary<string, object> command, NativePointerPoint point, System.Drawing.Rectangle frame)
        {
            command["x"] = point.X;
            command["y"] = point.Y;
            command["frame"] = Wire.Obj("x", frame.X, "y", frame.Y, "width", frame.Width, "height", frame.Height);
        }
        internal void Mouse(uint press, NativePointerPoint point, Request request, PointerDelivery use,
                            System.Drawing.Rectangle frame, int heldMs = 0,
                            bool single = true, int? frameHit = null)
        {
            var command = heldMs == 0 ? Open("click") : Open("drag", heldMs + 2000);
            command["press"] = (int)press;
            Anchor(command, point, frame);
            use.QueuedFrame = frameHit.HasValue;
            if (frameHit.HasValue) command["frameHit"] = frameHit.Value;
            else if (PointerDelivery.PreferQueue(
                press, single, Environment.GetEnvironmentVariable("COMPUTER_USE_WINDOWS_QUEUED_POINTER")))
                command["queuedButtons"] = true;
            // A brief entry and exit can fall entirely between driver
            // samples. Retain the owner's handoff decision for this pair.
            if (heldMs > 0)
                handoff = new EventWaitHandle(false, EventResetMode.ManualReset, SignalName(id));
            try { ReservePointer(command, request, use); }
            finally { if (!reserved) Finish(); }
        }
        internal void Wheel(NativePointerPoint point, int delta, uint message, Request request, PointerDelivery use,
                            System.Drawing.Rectangle frame)
        {
            var command = Open("wheel");
            if (message == 0x20e) command["horizontal"] = true;
            command["delta"] = delta;
            Anchor(command, point, frame);
            ReservePointer(command, request, use);
        }
        internal void BeginMenu(NativeMenuItem item, Request request, Action entering)
        {
            var command = Open("menu", 60000);
            if (!item.Top)
                command["popup"] = Wire.Obj("site", item.Site.ToInt64().ToString(), "menu", item.Menu.ToInt64().ToString());
            Post(command, 500, request);
            reserved = true;
            PrepareActivation(request, entering);
        }

        internal bool Repositioned { get; private set; }
        internal string MenuFocus { get; private set; }

        void PrepareActivation(Request request, Action entering)
        {
            // An interrupted exchange may have entered WM_ACTIVATE. A
            // completed reuse changes neither focus nor the input receipt.
            bool changed = true;
            try
            {
                var effects = Wire.Object(Post(Wire.Obj("op", "prepare"), 500, request));
                changed = Wire.Bool(effects, "activated");
                Repositioned = Wire.Bool(effects, "repositioned");
                MenuFocus = effects["menuFocus"] as string;
            }
            catch (DirectedNotSent) { changed = false; throw; }
            finally { if (changed) entering(); }
        }

        internal bool ReturnMenu(Request request)
        {
            if (!reserved) return false;
            try { return (bool)Post(Wire.Obj("op", "returnMenu"), 500, request); }
            finally { Finish(); }
        }

        internal bool MenuContains(NativeMenuItem item, Request request)
        {
            return reserved && (bool)Post(Wire.Obj("op", "menuContains", "site", item.Site.ToInt64().ToString(),
                                                   "menu", item.Menu.ToInt64().ToString()), 500, request);
        }

        internal bool SelectMenu(NativeMenuItem item, Request request)
        {
            if (!reserved) throw new Failure("stale_target", "the menu owner has been released");
            return (bool)Post(item.Command(), 500, request);
        }

        internal string ClipboardSession { get { CheckActivation(); return id; } }
        internal string PasteSession
        {
            get {
                if (!reserved || keyReceipt == null || !keyReceipt.TemporaryPaste)
                    throw new Failure("input_unavailable", "the addressed paste reservation ended");
                return id;
            }
        }

        internal void Activate(NativeWindowKey key, Request request, Action entering)
        {
            document = true;
            int duration = (int)Math.Max(1, Math.Min(120000, request.Deadline - Wire.Now));
            var command = key == null ? Open("documentText", duration) : KeyCommand(key, key.TemporaryPaste ? "documentPaste" : "documentKey");
            var peers = Wire.Object(Post(command, 500, request));
            reserved = true;
            inputOwner = new DirectedInputPeer((int)Wire.Num(peers, "owner", 1, Int32.MaxValue, true));
            driver = new DirectedInputPeer((int)Wire.Num(peers, "driver", 1, Int32.MaxValue, true));
            CheckActivation();
            PrepareActivation(request, entering);
        }
        internal void CheckActivation()
        {
            if (!reserved || inputOwner == null || driver == null || inputOwner.HasExited || driver.HasExited)
                throw new Failure("execution_unknown", "the original document input owner exited; no more input sent");
        }

        Dictionary<string, object> KeyCommand(NativeWindowKey key, string kind)
        {
            var command = Open(kind);
            command["code"] = (int)key.Code; command["data"] = key.Data; command["queued"] = key.Queued;
            command["modifiers"] = key.Modifiers;
            command["accelerator"] = key.Accelerator;
            keyReceipt = key;
            return command;
        }
        internal void Keyboard(NativeWindowKey key, Request request)
        {
            Post(KeyCommand(key, key.TemporaryPaste ? "pasteKey" : "key"), 500, request);
            reserved = true;
        }
        object SendEvent(Dictionary<string, object> command, int timeout, Request request)
        {
            if (delivery == null)
            {
                var reply = Post(command, timeout, request);
                if (keyReceipt != null && Equals(command["op"], "press") && !(reply is bool))
                {
                    var mode = Wire.Object(reply);
                    keyReceipt.ModifierDelivery = Wire.Str(mode, "modifierDelivery");
                    keyReceipt.Queued = Wire.Bool(mode, "posted");
                }
                return reply;
            }
            try
            {
                if (handoff != null) delivery.DragCommand((string)command["op"]);
                var result = Post(command, timeout, request);
                if (!Equals(result, true) && Wire.Bool(Wire.Object(result), "point")) delivery.MessagePoint(true);
                return result;
            }
            catch (Exception error)
            {
                // A command can lose ownership after queuing the approach
                // but before any addressed press. Do not count a press here.
                var refused = error as DirectedNotSent;
                if (refused == null || refused.PointPosted != false)
                    delivery.MessagePoint(refused != null && refused.PointPosted == true);
                throw;
            }
        }

        internal void Press(int timeout, Request request)
        {
            try { root.Validate(); receiver.Validate(); }
            catch (Failure failure)
            {
                if (failure is InputTakenOver) throw;
                throw new DirectedNotSent(failure.Code, failure.Message) { PointPosted = false };
            }
            SendEvent(Wire.Obj("op", "press"), timeout, request);
        }
        internal void Up(int timeout, Request request)
        {
            SendEvent(Wire.Obj("op", "up"), timeout, request);
            if (!document && (keyReceipt == null || !keyReceipt.TemporaryPaste)) reserved = false;
        }
        internal void Continue(NativePointerPoint point, bool up, Request request)
        {
            SendEvent(Wire.Obj("op", up ? "up" : "move", "x", point.X, "y", point.Y), up ? 500 : 100, request);
            if (up) Finish();
        }
        internal bool Cancel(Request request)
        {
            if (!reserved) return true;
            try
            {
                var response = Post(Wire.Obj("op", "cancel"), 500, request);
                if (response is bool) return (bool)response;
                var evidence = Wire.Object(response);
                if (delivery != null) delivery.NestedCancellation = Wire.Str(evidence, "nestedCancellation");
                return Wire.Bool(evidence, "confirmed");
            }
            finally { Finish(); }
        }
    }
}
