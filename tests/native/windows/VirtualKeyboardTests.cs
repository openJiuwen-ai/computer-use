// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;

namespace ComputerUse.Windows
{
    internal sealed class VirtualKeyboardTests : INativeKeyboardProvider, INativeWindowKeyboardProvider,
                                                 INativeWindowKeyboardReceiver, INativeVirtualKeyboardProvider,
                                                 INativeWindowActivation, INativeAddressedFocus
    {
        readonly Dictionary<string, object> target = Wire.Obj("session", "s", "instance", "app", "rootWindow", "root",
                                                               "node", null, "surface", "window", "capture", null);
        readonly List<uint> events = new List<uint>();
        readonly Request request;
        readonly NativeExecution execution;
        readonly NativeKeyboard keyboard;
        bool active, fail, stale, mismatch;
        int probes, restores, resolutions;
        Action<uint> afterSend;
        VirtualKeyboardTests(CancellationToken token = default(CancellationToken))
        {
            request = new Request(token, 5000, true);
            keyboard = new NativeKeyboard(this);
            execution = new NativeExecution(null, keyboard);
        }

        static void Check(bool value)
        { if (!value) throw new Exception("Directed keyboard preparation changed its recipient, dispatch or retry scope"); }

        internal static void Run()
        {
            new VirtualKeyboardTests().BackgroundFocus();
            new VirtualKeyboardTests { providerEnabled = false }.BackgroundFocus();
            new VirtualKeyboardTests { providerEnabled = null }.BackgroundFocus();
            new VirtualKeyboardTests { failFocusProbe = true }.BackgroundFocus();
            new VirtualKeyboardTests().AddressedFocus(false);
            new VirtualKeyboardTests().AddressedFocus(true);
            new VirtualKeyboardTests().Exercise(false);
            new VirtualKeyboardTests().Exercise(true);
            new VirtualKeyboardTests { mismatch = true }.Exercise(false);
            new VirtualKeyboardTests().LateDeadline();
            new VirtualKeyboardTests().ColdSelection();
            new VirtualKeyboardTests().OwnerChanged(false);
            new VirtualKeyboardTests().OwnerChanged(true);
            foreach (var cut in new[] { "before", "down", "up", "lost-down", "failed-cleanup" })
                using (var cancel = new CancellationTokenSource())
                    new VirtualKeyboardTests(cancel.Token).InterruptKey(cancel, cut);
            SelectionProgressTests.Run();
        }

        void InterruptKey(CancellationTokenSource cancel, string cut)
        {
            var intent = Wire.Obj("kind", "key", "parameters", Wire.Obj("key", "Tab"));
            var op = new NativeWriteOperation(target, intent, virtualInput: true);
            var pending = Inspect(op).Single();
            Check(Execute(op, pending, true)["errorCode"] == null && !request.Dispatched);
            var key = Inspect(op).Single();
            if (cut == "before") cancel.Cancel();
            afterSend = message => {
                if (message == 256 && cut == "lost-down" || message == 257 && cut == "failed-cleanup")
                    throw new Failure("execution_unknown", "lost acknowledgement");
                if (message == (cut == "up" ? 257u : 256u)) cancel.Cancel();
            };
            var result = Execute(op, key, false);
            bool lost = cut == "lost-down", held = cut == "failed-cleanup";
            Check(Equals(result["errorCode"], lost ? "execution_unknown" : "cancelled") && result["retryReason"] == null);
            if (cut == "before")
            {
                Check(events.Count == 0 && !request.Dispatched && Equals(result["dispatch"], "notDispatched"));
                return;
            }
            var progress = Wire.Object(result["inputProgress"]);
            Check(op.InputTerminated && request.Dispatched && events.SequenceEqual(new uint[] { 256, 257 }));
            Check(Equals(result["dispatch"], lost ? "unknown" : cut == "up" ? "dispatched" : "partial") &&
                  Equals(result["cleanup"], held ? "failed" : "complete") &&
                  Equals(progress["stopReason"], lost ? "transport" : "cancelled") &&
                  Equals(progress["planned"], 2) && Equals(progress["acceptedAtLeast"], lost ? 0 : cut == "up" ? 2 : 1) &&
                  Equals(progress["moreMayHaveRun"], lost) && Wire.Array(progress["held"]).Length == (held ? 1 : 0));
        }

        bool focusOnly, failFocusProbe;
        int focusNotifications;

        public NativeFocusCall ResolveFocus(Dictionary<string, object> t, string[] w, Request r)
        {
            Check(Equals(t["node"], "child") && w.Length == 0);
            return new NativeFocusCall { Mechanism = "WM_SETFOCUS", Send = () => {
                focusNotifications++;
                if (fail) throw new Failure("execution_unknown", "no reply");
            } };
        }

        void AddressedFocus(bool loseReply)
        {
            fail = loseReply;
            target["node"] = "child";
            request.MinimumInput = true;
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "focus", "parameters", Wire.Obj()),
                                             virtualInput: true) { DispatchEvidence = true };
            var offer = Wire.Object(Inspect(op).Single());
            Check(Equals(offer["mechanismFamily"], "localFocus"));
            var result = Execute(op, offer, true);
            Check(focusNotifications == 1 && op.Dispatched && !active && result["retryReason"] == null &&
                Equals(result["dispatch"], loseReply ? "unknown" : "dispatched") &&
                Equals(result["confirmation"], "unavailable"));
        }
        bool? providerEnabled = true;
        int releases;

        void BackgroundFocus()
        {
            focusOnly = true;
            target["node"] = "editor";
            var intent = Wire.Obj("kind", "focus", "parameters", Wire.Obj());
            var op = new NativeWriteOperation(target, intent, virtualInput: true);
            var offer = Wire.Object(Inspect(op).Single());
            Check(Wire.Array(offer["preparationOptions"]).SequenceEqual(new object[] { "background" }));
            Check(!Wire.Array(offer["pending"]).Contains("enabled"));
            var result = Execute(op, offer, true);
            Check(active && releases == 1 && events.Count == 0 && !op.Dispatched &&
                  Equals(result["confirmation"], "confirmed"));
        }

        public bool RequiresActivation { get { return focusOnly; } }
        public void Activate(NativeWindowKey key, Request r, Action<string> entering)
        {
            Check(focusOnly && !active && key == null);
            entering("WM_ACTIVATE");
            entering("LegacyIAccessible.Select");
            active = true;
        }
        public void FinishInput() { releases++; }

        void ColdSelection()
        {
            var intent = Wire.Obj("kind", "key", "parameters", Wire.Obj("key", "ctrl+Home"));
            var op = new NativeWriteOperation(target, intent, virtualInput: true);
            var pending = Inspect(op).Single();
            Check(Equals(Execute(op, pending, true)["dispatch"], "notDispatched"));
            Check(restores == 1 && events.Count == 0);
            var ready = Wire.Object(Inspect(op).Single());
            Check(Equals(ready["mechanismFamily"], "documentCommand"));
            var result = Execute(op, ready, false);
            Check(Equals(result["dispatch"], "dispatched") && events.SequenceEqual(new uint[] { 1 }) &&
                Equals(Wire.Object(result["inputProgress"])["unit"], "command") && restores == 1);
        }

        void OwnerChanged(bool afterPreparation)
        {
            bool current = true;
            var intent = Wire.Obj("kind", "key", "parameters", Wire.Obj("key", "Tab"));
            var op = new NativeWriteOperation(target, intent, virtualInput: true, sameOwner: () => current);
            var step = Inspect(op).Single();
            if (afterPreparation)
            {
                Check(Execute(op, step, true)["errorCode"] == null);
                step = Inspect(op).Single();
            }
            current = false;
            var refused = Execute(op, step, !afterPreparation);
            Check(op.InputTerminated && refused["retryReason"] == null && Equals(refused["dispatch"], "notDispatched")
                  && restores == (afterPreparation ? 1 : 0) && !request.Dispatched && events.Count == 0);
            if (afterPreparation)
                Check(Equals(Wire.Object(refused["inputProgress"])["stopReason"], "userTakeover"));
        }

        void LateDeadline()
        {
            var intent = Wire.Obj("kind", "key", "parameters", Wire.Obj("key", "ctrl+a"));
            var op = new NativeWriteOperation(target, intent, virtualInput: true);
            var unit = Wire.Object(Inspect(op).Single());
            Check(Equals(unit["mechanismFamily"], "documentCommand"));
            var result = Execute(op, unit, false);
            var progress = Wire.Object(result["inputProgress"]);
            Check(Equals(result["dispatch"], "dispatched") && Equals(result["errorCode"], "deadline_exceeded") &&
                  Equals(progress["stopReason"], "deadline") && Equals(progress["acceptedAtLeast"], 1) &&
                  result["retryReason"] == null && op.InputTerminated);
        }

        object[] Inspect(NativeWriteOperation op)
        {
            var facts = Wire.Object(execution.Inspect(op, target, new string[0], request));
            return Wire.Array(facts["primitives"]);
        }

        Dictionary<string, object> Execute(NativeWriteOperation op, object unit, bool prepare, bool foreground = false)
        {
            return Wire.Object(keyboard.Execute(op,
                Wire.Obj("kind", prepare ? "prepare_receiver" : "key_sequence", "target", target,
                         "primitiveId", Wire.Object(unit)["id"], "foreground", foreground), request));
        }

        void Exercise(bool loseReply)
        {
            var intent = Wire.Obj("kind", "key", "parameters", Wire.Obj("key", "Tab"));
            Check(Inspect(new NativeWriteOperation(target, intent)).Length == 0 && probes == 0);
            var op = new NativeWriteOperation(target, intent, virtualInput: true);
            var first = Wire.Object(Inspect(op).Single());
            Check(restores == 0 && events.Count == 0 && !request.Effect && probes == 1);
            Check(Equals(first["mechanismFamily"], "virtualRuntime") && Equals(first["readiness"], "no") &&
                  Wire.Array(first["preparationOptions"]).SequenceEqual(new[] { "background" }));
            Check(Equals(Execute(op, first, true, true)["dispatch"], "notDispatched") && restores == 0);
            Check(Equals(Execute(op, first, false)["dispatch"], "notDispatched") && restores == 0);
            fail = loseReply;
            var setup = Execute(op, first, true);
            Check(restores == 1 && request.Effect && !request.Dispatched && events.Count == 0 &&
                  Equals(setup["dispatch"], "notDispatched") &&
                  Equals(setup["retryReason"], mismatch ? "preparationUnavailable" : null));
            var effect = Wire.Object(Wire.Array(Wire.Object(setup["impact"])["effects"]).Single());
            Check(Equals(effect["state"], fail ? "possible" : "invoked"));
            if (fail || mismatch)
            {
                Check(!op.InputRevoked && Equals(setup["errorCode"], fail ? "execution_unknown" : "input_unavailable"));
                Check(!op.Dispatched);
                return;
            }
            Check(!op.InputTerminated);
            int lookups = resolutions;
            var ready = Wire.Object(Inspect(op).Single());
            Check(Equals(ready["readiness"], "yes") && Equals(ready["mechanismFamily"], "virtualRuntime"));
            Check(resolutions == lookups && restores == 1 && probes == 1);
            Check(Equals(Execute(op, first, true)["errorCode"], "stale_target"));
            var sent = Execute(op, ready, false);
            Check(events.SequenceEqual(new uint[] { 256, 257 }) && Equals(sent["dispatch"], "dispatched"));
            // A ready native provider suppresses the optional probe.
            var ordinary = new NativeWriteOperation(target, intent, virtualInput: true);
            var original = Wire.Object(Inspect(ordinary).Single());
            Check(probes == 1 && !original.ContainsKey("mechanismFamily"));
            stale = true;
            Check(Equals(Execute(ordinary, original, false)["dispatch"], "notDispatched") && events.Count == 2);
        }

        public KeyboardOffer InspectVirtual(Dictionary<string, object> t, string[] w, string kind, string key,
                                            KeyboardSession session, Request r)
        {
            probes++;
            var prepared = session.Prepared;
            if (prepared != null)
            {
                Check(Object.ReferenceEquals(this, prepared) && active && key == "ctrl+Home");
                return new KeyboardOffer { Document = req => () => events.Add(1) };
            }
            if (key == "ctrl+a") return new KeyboardOffer { Document = req => () => { req.Deadline = 0; } };
            return new KeyboardOffer { Restore = (request, trace) => {
                trace.Enter("WM_SETFOCUS");
                restores++;
                if (fail) throw new Failure("execution_unknown", "lost notification reply");
                trace.Acknowledge();
                if (mismatch) throw new Failure("input_unavailable", "different recipient");
                active = true;
                return this;
            } };
        }

        public INativeWindowKeyboardReceiver ResolveKeyboard(Dictionary<string, object> t, string[] w, string kind,
                                                              KeyboardSession session, Request r)
        {
            resolutions++;
            if (!active && !focusOnly) throw new Failure("input_unavailable", "no active local recipient");
            return this;
        }
        public void Validate(Request r) { CheckRecipient(r); }
        public void CheckRecipient(Request r, bool continuingElement = false)
        {
            r.Check();
            if (stale) throw new Failure("input_unavailable", "receiver lost");
        }
        public NativeWindowKey ResolveKey(ushort key, Request r)
        { return new NativeWindowKey { Characters = "", Code = key, Data = 1, Queued = true }; }
        public void Send(uint message, int value, int data, Action validate, Func<int> ready,
                         bool queued, Action entering)
        {
            validate();
            Check(ready() > 0);
            Check(value == 9 && queued);
            entering();
            events.Add(message);
            if (afterSend != null) afterSend(message);
        }
        public NativeKeyboardState Read(Dictionary<string, object> t, string[] w, Request r, bool text = false)
        {
            Check(focusOnly);
            if (failFocusProbe) throw new Failure("observation_incomplete", "unavailable UIA focus information");
            return new NativeKeyboardState { Enabled = providerEnabled, Focusable = true, LocalFocus = active };
        }
        public void RequireFullSelection(Request r) { throw new NotSupportedException(); }
        public void RequireIdle(NativeKeyEvent[] keys, Request r) { throw new NotSupportedException(); }
        public void Focus(NativeKeyboardState state, Request r) { throw new NotSupportedException(); }
    }
}
