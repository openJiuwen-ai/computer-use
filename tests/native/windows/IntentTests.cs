// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;

namespace ComputerUse.Windows
{
    internal static class IntentTests
    {
        static void TargetOrder()
        {
            var target = new IntPtr(1);
            var neighbor = new IntPtr(2);
            var other = new IntPtr(3);
            var inactive = new IntPtr(4);
            var overlay = new IntPtr(5);
            var outside = new IntPtr(6);
            var stack = new Dictionary<IntPtr, IntPtr> {
                { target, neighbor }, { overlay, inactive }, { inactive, neighbor },
                { neighbor, other }, { other, IntPtr.Zero }, { outside, neighbor }
            };
            var secondDisplay = IntPtr.Zero;
            Func<IntPtr?> observe = () => NativeTargetLayer.Above(target, h => stack[h], stack.ContainsKey,
                h => h != inactive, h => h == overlay, (h, flags) => {
                    if (flags != 0) throw new Exception("off-display windows must not use a fallback monitor");
                    return h == outside ? secondDisplay : new IntPtr(8);
                });
            if (observe() != neighbor) throw new Exception("visible layer missing");
            stack[target] = overlay;
            if (observe() != neighbor) throw new Exception("SDK decoration and hidden IME changed the reported target order");
            stack[target] = outside;
            if (observe() != neighbor) throw new Exception("a WS_VISIBLE window outside all displays changed target order");
            secondDisplay = new IntPtr(9);
            if (observe() != outside) throw new Exception("a visible window on a second display was ignored");
            secondDisplay = IntPtr.Zero;
            stack[outside] = overlay;
            if (observe() != neighbor) throw new Exception("off-display and hidden windows hid the real predecessor");
            Func<IntPtr, IntPtr, bool> above = (upper, lower) =>
                NativeTargetLayer.IsAbove(upper, lower, h => stack[h], stack.ContainsKey);
            if (!above(neighbor, target) || !above(other, neighbor) || above(target, neighbor) ||
                above(IntPtr.Zero, target) || above(target, target))
                throw new Exception("popup order must allow interleaved helpers and detect a reversed stack");
            stack[target] = inactive;
            if (observe() != neighbor) throw new Exception("hidden input window obscured the original layer");
            stack[inactive] = other;
            if (observe() != other) throw new Exception("missed a visible crossing behind a hidden input window");
            stack[inactive] = IntPtr.Zero;
            if (observe() != IntPtr.Zero) throw new Exception("an observed top layer is distinct from missing evidence");
            stack[inactive] = target;
            if (observe().HasValue || above(other, target))
                throw new Exception("a cyclic observation reported known order");
            stack[inactive] = new IntPtr(9);
            if (observe().HasValue) throw new Exception("a destroyed neighbor reported known order");

            // A decoration can move below the target between two GW_HWNDPREV
            // reads. Only a fresh walk from the target can tell which visible
            // window is now above it.
            int starts = 0;
            Func<IntPtr?> moving = () => NativeTargetLayer.Above(target, h => {
                if (h == target && ++starts == 1) return overlay;
                return stack[h];
            }, stack.ContainsKey, h => h != inactive, h => h == overlay, (h, flags) => new IntPtr(8));
            stack[inactive] = target;
            stack[target] = other;
            if (moving() != other || starts != 2) throw new Exception("a transient cycle hid a visible crossing");
            starts = 0;
            stack[target] = overlay;
            if (moving().HasValue || starts != 2) throw new Exception("a persistent cycle must remain unknown");
            starts = 0;
            stack[inactive] = new IntPtr(9);
            if (moving().HasValue || starts != 1) throw new Exception("retried a destroyed neighbor");
        }

        static void ReadSubscriptions()
        {
            // Removing a handler can block for seconds when the application's
            // menu creates a new window. Neither registration nor retirement
            // is allowed to consume a tree read's budget.
            var first = new NativeWindowRecord();
            var middle = new NativeWindowRecord();
            var last = new NativeWindowRecord();
            var seen = new List<NativeWindowRecord>();
            var threads = new HashSet<int>();
            using (var removing = new ManualResetEvent(false))
            using (var release = new ManualResetEvent(false))
            {
                bool blocked = false;
                int detached = 0;
                using (var subscription = new NativeReadSubscription<NativeWindowRecord>(
                    (selected, foreground) => {
                        threads.Add(Thread.CurrentThread.ManagedThreadId);
                        seen.Add(selected);
                        Require(foreground == (seen.Count == 3), "incorrect window event profile");
                        return selected;
                    },
                    () => {
                        threads.Add(Thread.CurrentThread.ManagedThreadId);
                        if (++detached == 1)
                        {
                            removing.Set();
                            blocked = !release.WaitOne(3000);
                        }
                    }))
                {
                    subscription.Observe(first);
                    Require(SpinWait.SpinUntil(() => subscription.Current(first) == first, 2000), "listener not ready");
                    int checks = 0;
                    Func<NativeWindowRecord, bool> changed = window => { checks++; return false; };
                    Require(subscription.Current(first, changed) == first && checks == 0,
                            "a background poll requires no foreground desktop sample");
                    Require(subscription.Observe(first) == first, "stable window lost its event token");
                    Require(subscription.Observe(middle) == null && removing.WaitOne(2000), "failed to detach");
                    Require(subscription.Current(first) == null && subscription.Observe(last) == null,
                            "a retired listener became authoritative");
                    release.Set();
                    Require(SpinWait.SpinUntil(() => subscription.Current(last) == last, 2000), "lost the new window");
                    Require(subscription.Observe(last, true) == null, "retained a narrower background subscription");
                    Require(SpinWait.SpinUntil(() => subscription.Current(last) == last, 2000), "lost foreground listener");
                    Require(subscription.Current(first, changed) == null && checks == 0,
                            "a stale poll borrowed the current window's desktop sample");
                    Require(subscription.Current(last, changed) == null && checks == 1,
                            "a foreground poll accepted changed or unavailable desktop evidence");
                    Require(subscription.Current(last, window => window == last) == last,
                            "a matching desktop sample lost the foreground listener");
                    Require(subscription.Observe(last, true) == last, "dropped a stable foreground listener");
                }
                Require(!blocked && seen.SequenceEqual(new[] { first, last, last }) && detached == 3,
                        "event maintenance blocked the caller or subscribed an obsolete window");
                Require(threads.Count == 1 && !threads.Contains(Thread.CurrentThread.ManagedThreadId),
                        "UIA subscription lifecycle escaped its single worker");
            }
            int attempts = 0;
            using (var retry = new NativeReadSubscription<NativeWindowRecord>(
                (window, foreground) => ++attempts == 1 ? null : window, () => {}))
            {
                retry.Observe(first, true);
                Require(SpinWait.SpinUntil(() => retry.Observe(first, true) == first, 1000),
                        "a cold registration failure disabled all following foreground checks");
                Require(attempts == 2, "a healthy listener should remain attached");
            }
        }

        static void Require(bool condition, string message)
        {
            if (!condition)
                throw new Exception(message);
        }

        sealed class Scroll : INativeScrollProvider
        {
            internal int Calls;
            internal int ReparentAfter = -1;
            internal string WithdrawalCode = "input_unavailable";
            internal bool Scrollable = true, LosePatternBeforeSend, MissingViewportIdentity;
            internal readonly int FailOn;
            internal string Role = "ControlType.Pane";
            internal Scroll(int failOn) { FailOn = failOn; }

            public NativeScrollState Read(Dictionary<string, object> target, string[] within, string direction,
                                          bool needsPosition, Request request)
            {
                if (MissingViewportIdentity) throw new Failure(WithdrawalCode, "containing viewport has no identity");
                var state = new NativeScrollState { Role = this.Role, Enabled = true, Scrollable = Scrollable };
                if (ReparentAfter >= 0)
                    state.ContainingViewport = Calls >= ReparentAfter ? "outer" : "inner";
                return state;
            }
            public Action Prepare(NativeScrollState state, string direction, double pages, Request request)
            {
                if (LosePatternBeforeSend)
                    throw new Failure(WithdrawalCode, "the selected pattern disappeared before dispatch");
                return () => { if (++Calls == FailOn) throw new Exception("provider stopped responding"); };
            }
        }

        static void CheckScroll(int failOn, string dispatch, string progress)
        {
            var target = Wire.Obj("node", "scroll", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "scroll", "parameters",
                                                               Wire.Obj("pages", 3, "direction", "down")));
            var request = new Request(CancellationToken.None, 5000);
            var provider = new Scroll(failOn);
            var scroll = new NativeScroll(provider);
            var facts = Wire.Object(scroll.Inspect(op, target, new string[0], request));
            var declared = Wire.Object(Wire.Array(facts["primitives"])[0]);
            provider.Role = "ControlType.Custom"; // The same object still exposes the same scroll axis.
            var result = Wire.Object(scroll.Execute(op, Wire.Obj("target", target, "kind", "native_scroll",
                "foreground", false, "primitiveId", declared["id"]), request));
            Require((string)result["dispatch"] == dispatch && ((string)result["detail"]).Contains(progress)
                    && result["retryReason"] == null && provider.Calls == failOn,
                    "A failed scroll must retain the completed prefix and the uncertain call: " + result["detail"]);
        }

        static void CheckElementWheel(bool authorized, bool remainsReachable,
                                      bool missingViewportIdentity = false, int failMessage = 0)
        {
            var target = Wire.Obj("node", "row", "surface", "list", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "scroll", "parameters",
                        Wire.Obj("pages", 2.25, "direction", "down")));
            var r = new Request(CancellationToken.None, 5000, authorized);
            var pointer = new PointerProbe { Reachable = true, FailMessage = failMessage };
            var driver = new NativeExecution(null, pointer: new NativePointer(pointer),
                scroll: new NativeScroll(new Scroll(0) { Scrollable = false, MissingViewportIdentity = missingViewportIdentity }));
            var facts = Wire.Object(driver.Inspect(op, target, new string[0], r));
            var wheel = Wire.Array(facts["primitives"]).Select(Wire.Object)
                .Single(p => (string)p["unit"] == "pointer_sequence");
            Require(Equals(wheel["globalInput"], "no"), "object wheel must be addressed regardless of global permission");
            pointer.LoseReceiver = !remainsReachable;
            var result = Wire.Object(driver.Execute(op, Wire.Obj("target", target, "kind", "pointer_sequence",
                "foreground", false, "primitiveId", wheel["id"]), r));
            Require(pointer.Sends.Count == 0, "addressed wheel moved the real mouse");
            if (!remainsReachable)
                Require(Equals(result["dispatch"], "notDispatched") && pointer.Messages.Count == 0,
                        "do not wheel when original receiver changed");
            else if (failMessage > 0)
                Require(Equals(result["dispatch"], failMessage == 1 ? "unknown" : "partial") &&
                        pointer.Messages.Count == failMessage && result["retryReason"] == null &&
                        ((string)result["detail"]).Contains("unconfirmed"), "wheel must preserve uncertain page and never replay");
            else
                Require(Equals(result["dispatch"], "dispatched") &&
                        pointer.Messages.SequenceEqual(new uint[] { 0x20a, 0x20a, 0x20a }) &&
                        pointer.WheelDeltas.SequenceEqual(new[] { -360, -360, -90 }),
                        "wheel pages must preserve direction and fractional remainder");
        }

        static void CheckWheelAfterPatternWithdrawal(bool missing = false, string code = "input_unavailable")
        {
            var target = Wire.Obj("node", "row", "surface", "list", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "scroll", "parameters",
                        Wire.Obj("pages", 1, "direction", "down")));
            var r = new Request(CancellationToken.None, 5000, true);
            var pointer = new PointerProbe { Reachable = true, InitiallyAtTarget = true };
            var provider = new Scroll(0) { LosePatternBeforeSend = true, ReparentAfter = 1, WithdrawalCode = code };
            op.DispatchEvidence = true;
            var driver = new NativeExecution(null, pointer: new NativePointer(pointer), scroll: new NativeScroll(provider));
            var initial = Wire.Array(Wire.Object(driver.Inspect(op, target, new string[0], r))["primitives"]);
            var first = initial.Select(Wire.Object).Single(p => (string)p["unit"] == "native_scroll");
            Require(initial.Select(Wire.Object).Any(p => (string)p["unit"] == "pointer_sequence"),
                    "A ready ScrollPattern must not erase the independent addressed wheel");
            var result = Wire.Object(driver.Execute(op, Wire.Obj("target", target, "kind", first["unit"],
                "foreground", false, "primitiveId", first["id"]), r));
            Require((string)result["retryReason"] == "routeUnavailable" && provider.Calls == 0 &&
                    Equals(result["errorCode"], code), "unsent provider failure suppressed wheel: " + code);
            var refreshed = Wire.Array(Wire.Object(driver.Inspect(op, target, new string[0], r))["primitives"]);
            var wheel = refreshed.Select(Wire.Object).Single(p => (string)p["unit"] == "pointer_sequence");
            provider.MissingViewportIdentity = missing;
            var sent = Wire.Object(driver.Execute(op, Wire.Obj("target", target, "kind", wheel["unit"],
                "foreground", false, "primitiveId", wheel["id"]), r));
            Require((string)sent["dispatch"] == "dispatched" && provider.Calls == 0 &&
                    pointer.Sends.Count == 0 && pointer.Messages.SequenceEqual(new uint[] { 0x20a }),
                    "use the retained item and its original viewport for one wheel after an unsent UIA page");
        }

        static void CheckScrollChangedViewport()
        {
            var target = Wire.Obj("node", "row", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "scroll", "parameters",
                        Wire.Obj("pages", 2, "direction", "down")));
            var r = new Request(CancellationToken.None, 5000);
            var provider = new Scroll(0) { ReparentAfter = 1 };
            var scroll = new NativeScroll(provider);
            var facts = Wire.Object(scroll.Inspect(op, target, new string[0], r));
            var declared = Wire.Object(Wire.Array(facts["primitives"])[0]);
            var result = Wire.Object(scroll.Execute(op, Wire.Obj("target", target, "kind", "native_scroll",
                "foreground", false, "primitiveId", declared["id"]), r));
            Require((string)result["dispatch"] == "partial" && result["retryReason"] == null && provider.Calls == 1,
                    "page two must not scroll a different viewport or repeat page one");
        }

        sealed class ValueControl : INativeObjectProvider, INativeValueReplacementObjectProvider,
            INativeSelectionInsertProvider, INativeSelectionInsertSequence
        {
            internal string Value = "original";
            internal int Setters;
            internal bool Ignore;
            internal bool Inherited;
            public NativeSelectionInsertOffer OfferSelectionInsert(Dictionary<string, object> t, string[] within,
                                                                  Request r, out bool inheritedWindow)
            {
                inheritedWindow = Inherited;
                if (Inherited) return null;
                return new NativeSelectionInsertOffer(this, Read(r));
            }
            public NativeSelectionInsertState Read(Request r)
            {
                return new NativeSelectionInsertState { Role = "ControlType.Edit", Enabled = true, Writable = true,
                    Eligible = true, Ready = true, Selection = new NativeSelectionInsertSelection() };
            }
            public void ValidateFinal(NativeSelectionInsertState state, Request r) { r.Check(); }
            public IDisposable CreateBuffer(string text) { return new System.IO.StringReader(text); }
            public NativeSelectionInsertSendResult Send(IDisposable buffer, int timeout)
            {
                Setters++;
                Value = ((System.IO.StringReader)buffer).ReadToEnd() + Value;
                return new NativeSelectionInsertSendResult(true);
            }
            public IDisposable Acquire(Request r) { throw new NotSupportedException(); }
            public NativeObjectState Read(Dictionary<string, object> target, string[] within, Request r)
            {
                return ReadValueReplacement(target, within, r);
            }
            public NativeObjectState ReadValueReplacement(Dictionary<string, object> target, string[] within, Request r)
            {
                return new NativeObjectState { Role = "ControlType.Edit", Enabled = true, Replaceable = true,
                    TextValueKnown = true, TextValue = Value };
            }
            public Action Prepare(NativeObjectState state, string unit, string action, string text, Request r)
            {
                return () => { Setters++; if (!Ignore) Value = text; };
            }
        }

        static void CheckReplace(string text, bool ignore, int setters, string dispatch, string confirmation)
        {
            var field = new ValueControl { Ignore = ignore };
            var target = Wire.Obj("node", "edit", "surface", "window", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "replace", "parameters", Wire.Obj("text", text)));
            var request = new Request(CancellationToken.None, 5000);
            var execution = new NativeExecution(field);
            var facts = Wire.Object(execution.Inspect(op, target, new string[0], request));
            var value = Wire.Object(Wire.Array(facts["primitives"]).Single());
            Require(Equals(value["unit"], "native_value_replace"), "ValuePattern must declare a whole-value setter");
            var receipt = Wire.Object(execution.Execute(op,
                Wire.Obj("target", target, "kind", value["unit"], "primitiveId", value["id"], "foreground", false), request));
            Require(field.Setters == setters && (string)receipt["dispatch"] == dispatch &&
                    (string)receipt["confirmation"] == confirmation && receipt["errorCode"] == null,
                    "Unexpected replacement progress: " + receipt["detail"]);
        }

        sealed class Popup : INativeObjectProvider, INativeExpansionObjectProvider, INativeClickObjectProvider, INativeMenuOwner
        {
            internal bool Complete = true;
            internal bool Collapsed = true;
            internal bool Expanded;
            internal string Role = "ControlType.ComboBox";
            internal string[] Actions = { "ExpandCollapse.Expand", "Invoke.Invoke" };
            internal int Inputs, Probes, Returns;
            internal bool ReplaceOnReturn;
            public void ReturnMenu(Request request)
            {
                Returns++;
                if (ReplaceOnReturn) Actions = new string[0];
            }
            internal bool RequireClickRead, ThrowAfterAction, NativeMenu, NoMenuSurface;
            internal bool? Enabled = true;
            internal Exception ClickUnavailable;
            internal string Fault;
            public IDisposable Acquire(Request r) { throw new NotSupportedException(); }
            public NativeObjectState Read(Dictionary<string, object> target, string[] within, Request r)
            {
                if (RequireClickRead) throw new Failure("input_unavailable", "an unrelated value getter is unavailable");
                return ReadClick(target, within, r);
            }
            public NativeObjectState ReadClick(Dictionary<string, object> target, string[] within, Request r)
            {
                if (ClickUnavailable != null) throw ClickUnavailable;
                var state = new NativeObjectState { Role = Role, Enabled = Enabled, ActionsComplete = Complete, Actions = Actions };
                state.NoMenuSurface = NoMenuSurface;
                if (NativeMenu) state.DispatchMenu = (op, request, result) => Inputs++;
                return state;
            }
            public NativeObjectState ReadExpansion(Dictionary<string, object> target, string[] within, Request r)
            {
                Probes++;
                if (Fault != null) throw new Failure(Fault, "pattern cannot supply expansion evidence");
                var state = Read(target, within, r);
                state.CollapsedExpansion = Collapsed;
                state.Expanded = Expanded;
                return state;
            }
            public Action Prepare(NativeObjectState state, string unit, string action, string text, Request r)
            {
                return () => {
                    Inputs++; Collapsed = false;
                    if (ThrowAfterAction) throw new COMException("The action ran before the provider failed.");
                };
            }
        }

        static void CheckPopup(string button, string fault, bool changed, string role = "ControlType.ComboBox")
        {
            var popup = new Popup { Fault = fault, Role = role };
            var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "click", "parameters", Wire.Obj("button", button)),
                                              true, true, actionIntentOffers: role == "ControlType.Button");
            var request = new Request(CancellationToken.None, 5000);
            var execution = new NativeExecution(popup);
            var facts = Wire.Object(execution.Inspect(op, target, new string[0], request));
            var offers = Wire.Array(facts["primitives"]).Select(Wire.Object).ToArray();
            if (role == "ControlType.Button" && fault != null)
            {
                Require(offers.Length == 0 && popup.Probes == 1,
                        "An ambiguous button cannot prefer Expand without a live collapsed state");
                return;
            }
            if (button != "left")
            {
                Require(offers.Length == 0 && popup.Probes == 0, "An explicit right click cannot use Expand");
                return;
            }
            var expand = offers.Single(p => (string)Wire.Object(p["action"])["name"] == "ExpandCollapse.Expand");
            var offer = Wire.Object(expand["click"]);
            Require((string)offer["equivalence"] == (fault == null ? "elementClick" : "fallbackOnly"),
                    "An independent action needs a live collapsed expansion proof");
            if (fault != null) return;
            popup.Collapsed = !changed;
            var result = Wire.Object(new NativeObjectPipeline(popup).Execute(op, Wire.Obj("target", target,
                "kind", "native_action", "primitiveId", expand["id"], "foreground", false), request));
            Require(popup.Inputs == (changed ? 0 : 1) &&
                    (string)result["dispatch"] == (changed ? "notDispatched" : "dispatched"),
                    "The original control must still be collapsed immediately before Expand: " + result["detail"]);
        }

        sealed class Keyboard : INativeKeyboardProvider, INativeKeyboardTextProvider, INativeClipboardProvider,
                                INativeWindowKeyboardProvider, INativeMenuAccelerator
        {
            internal NativeKeyboardState State;
            internal Exception Unreadable;
            internal Func<KeyboardPreparation, Action> Flyout;
            public Action PrepareAccelerator(NativeInputContract contract, string chord, Request r, KeyboardPreparation trace)
            {
                return Flyout == null ? null : Flyout(trace);
            }
            public INativeWindowKeyboardReceiver ResolveKeyboard(Dictionary<string, object> t, string[] within,
                string kind, KeyboardSession session, Request r)
            {
                throw Unreadable ?? new Failure("input_unavailable", "no keyboard address");
            }
            public INativeClipboardPublication Create() { throw new NotSupportedException(); }
            public NativeKeyboardState Read(Dictionary<string, object> target, string[] within, Request r, bool text = false)
            { return State; }
            public void RequireIdle(NativeKeyEvent[] events, Request r) { throw new NotSupportedException(); }
            public void Focus(NativeKeyboardState s, Request r) { throw new NotSupportedException(); }
            public INativeKeyboardSequence BeginSequence(NativeKeyboardState s, Request r) { throw new NotSupportedException(); }
            public NativeTextSelection Selection(NativeKeyboardState s, Request r) { throw new NotSupportedException(); }
            public void SelectAll(NativeKeyboardState s, Request r) { throw new NotSupportedException(); }
        }

        static Dictionary<string, object> RunLazyAccelerator(Keyboard keyboard, Request request, WindowKeyboardTests receiver)
        {
            var target = Wire.Obj("node", null, "surface", "window", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "key", "parameters", Wire.Obj("key", "ctrl+s")),
                                              intentEvidence: true) { DispatchEvidence = true };
            var facts = Wire.Object(NativeWindowKeyboard.Inspect(receiver, op, target, new string[0], request));
            var unit = Wire.Object(Wire.Array(facts["primitives"]).Single());
            return Wire.Object(new NativeKeyboard(keyboard).Execute(op, Wire.Obj("target", target, "kind",
                unit["unit"], "primitiveId", unit["id"], "foreground", false), request));
        }

        static void CheckLazyAccelerator(bool missing)
        {
            int closes = 0, invokes = 0;
            var keyboard = new Keyboard { Flyout = trace => {
                trace.Menu(true);
                trace.Acknowledge();
                trace.CloseFlyout = () => { trace.Menu(false); closes++; trace.Acknowledge(); };
                if (missing) return null;
                return () => { invokes++; throw new Failure("input_unavailable", "lost Invoke reply"); };
            } };
            var receiver = new WindowKeyboardTests();
            var receipt = RunLazyAccelerator(keyboard, new Request(CancellationToken.None, 5000), receiver);
            receiver.Expect(missing ? new uint[] { 0x100, 0x101 } : new uint[0]);
            var stages = Wire.Array(Wire.Object(receipt["impact"])["effects"]).Select(e => (string)Wire.Object(e)["stage"]);
            Require(closes == 1 && invokes == (missing ? 0 : 1) &&
                    Equals(receipt["dispatch"], missing ? "dispatched" : "unknown") &&
                    stages.SequenceEqual(missing ? new[] { "preparation", "cleanup", "input" }
                                                 : new[] { "preparation", "input", "cleanup" }),
                    "Close only our flyout before falling back, never replay a possibly invoked command");
        }

        static void CheckMenuProbeFailure(Exception failure, bool expanded)
        {
            var receiver = new WindowKeyboardTests();
            int closes = 0;
            var keyboard = new Keyboard { Flyout = trace => {
                trace.Menu(true);
                trace.CloseFlyout = () => {
                    receiver.Expect();
                    trace.Menu(false);
                    closes++;
                    trace.Acknowledge();
                };
                if (expanded) trace.Acknowledge();
                throw failure; // Expand lost its reply, or reading the expanded state failed.
            } };
            var receipt = RunLazyAccelerator(keyboard, new Request(CancellationToken.None, 5000), receiver);
            Require(Equals(receipt["dispatch"], "dispatched") && receipt["errorCode"] == null && closes == 1,
                    "Optional menu preparation blocked the original shortcut: " + receipt["detail"]);
            receiver.Expect(0x100, 0x101);
            var effects = Wire.Array(Wire.Object(receipt["impact"])["effects"]).Select(Wire.Object).ToArray();
            Require(effects.Select(e => e["stage"]).SequenceEqual(new[] { "preparation", "cleanup", "input" }) &&
                    Equals(effects[0]["state"], expanded ? "invoked" : "possible"),
                    "Menu recovery must preserve the original expansion evidence");
        }

        static void CheckMenuRecoveryStops()
        {
            var receiver = new WindowKeyboardTests();
            var request = new Request(CancellationToken.None, 5000);
            var keyboard = new Keyboard { Flyout = trace => {
                request.Deadline = Wire.Now;
                throw new TimeoutException();
            } };
            var receipt = RunLazyAccelerator(keyboard, request, receiver);
            Require(Equals(receipt["errorCode"], "deadline_exceeded"), "The request deadline beats a menu timeout");
            using (var cancel = new CancellationTokenSource())
            {
                keyboard.Flyout = trace => { cancel.Cancel(); throw new COMException("provider timed out"); };
                receipt = RunLazyAccelerator(keyboard, new Request(cancel.Token, 5000), receiver);
                Require(Equals(receipt["errorCode"], "cancelled"), "Menu recovery must honor cancellation");
            }
            foreach (var stop in new Failure[] { new InputTakenOver(), new NativeWindowEnded("frame replaced") })
            {
                keyboard.Flyout = trace => { throw stop; };
                receipt = RunLazyAccelerator(keyboard, new Request(CancellationToken.None, 5000), receiver);
                Require(Equals(receipt["errorCode"], stop.Code), "Menu recovery lost the original stop reason");
            }
            int closes = 0;
            keyboard.Flyout = trace => {
                trace.Menu(true);
                trace.Acknowledge();
                trace.CloseFlyout = () => { closes++; throw new COMException("collapse failed"); };
                trace.ReleaseFlyout();
                return null;
            };
            receipt = RunLazyAccelerator(keyboard, new Request(CancellationToken.None, 5000), receiver);
            Require(Equals(receipt["cleanup"], "unknown") && closes == 1,
                    "Never retry a failed collapse or send a key into an uncertain menu");
            receiver.Expect();
        }

        static void CheckIndependentEdit(string kind, Exception failedLookup, bool minimum = false)
        {
            var field = new ValueControl();
            var keyboard = new Keyboard { Unreadable = failedLookup };
            var target = Wire.Obj("node", "edit", "surface", "window", "capture", null);
            var operation = new NativeWriteOperation(target, Wire.Obj("kind", kind, "parameters", Wire.Obj("text", "edit")));
            var request = new Request(CancellationToken.None, 5000) { MinimumInput = minimum };
            var execution = new NativeExecution(field, new NativeKeyboard(keyboard, keyboard));
            var facts = Wire.Object(execution.Inspect(operation, target, new string[0], request));
            var edit = Wire.Object(Wire.Array(facts["primitives"]).Single());
            var receipt = Wire.Object(execution.Execute(operation,
                Wire.Obj("target", target, "kind", edit["unit"], "primitiveId", edit["id"], "foreground", false), request));
            Require(field.Setters == 1 && (string)receipt["dispatch"] == "dispatched" &&
                    field.Value == (kind == "insert" ? "editoriginal" : "edit"),
                    "Keyboard probe lost the independent " + kind + " or changed its semantics: " + receipt["detail"]);
        }

        static void CheckInheritedEditor(bool evidence)
        {
            var field = new ValueControl { Inherited = true };
            var target = Wire.Obj("node", "child", "surface", "window", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "insert", "parameters", Wire.Obj("text", "x"))) { DispatchEvidence = evidence };
            var keyboard = new Keyboard();
            var execution = new NativeExecution(field, new NativeKeyboard(keyboard, keyboard));
            var facts = Wire.Object(execution.Inspect(op, target, new string[0], new Request(CancellationToken.None, 5000)));
            object issue;
            Require((facts.TryGetValue("selectionIssue", out issue) && Equals(issue, "ancestorWindow"))
                    && !Wire.Array(facts["primitives"]).Any() && field.Setters == 0,
                    "An inherited HWND must explain only the standalone Edit protocol regardless of receipt detail");
        }

        static void CheckPasteEvidence()
        {
            var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "paste", "parameters", Wire.Obj("text", "payload")),
                                              intentEvidence: true);
            var fake = new Keyboard { State = new NativeKeyboardState { Enabled = true, Focusable = true,
                TextWritable = true, TextSelection = true, WritableTextRange = true, Role = "ControlType.Text",
                Foreground = true, WindowRoute = true, Focused = true, FocusedNode = "original" } };
            var facts = Wire.Object(new NativeKeyboard(fake, fake).Inspect(op, target, new string[0],
                new Request(CancellationToken.None, 5000, true)));
            Require(Wire.Array(facts["primitives"]).Length == 0,
                    "a focused writable range alone must not offer an implicit global paste");
        }

        static void CheckPrimaryClick(string role, string[] actions, string expected, string equivalence,
                                      bool obstructed = false, string alternate = null)
        {
            var control = new Popup { Role = role, Actions = actions };
            var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "click", "parameters", Wire.Obj()), true, true, actionIntentOffers: true);
            var pointer = obstructed ? new NativePointer(new PointerProbe { Obstructed = true }) : null;
            var facts = Wire.Object(new NativeExecution(control, pointer: pointer).Inspect(op, target, new string[0],
                                    new Request(CancellationToken.None, 5000)));
            var primitives = Wire.Array(facts["primitives"]).Select(Wire.Object).ToArray();
            if (obstructed)
                Require(primitives.Any(p => (string)Wire.Object(p["click"])["delivery"] == "surface_pointer"),
                        "Covering the root must leave its independently addressable client available");
            var offers = primitives.Where(p => (string)p["unit"] == "native_action").ToArray();
            Require(offers.Length == (expected == null ? 0 : alternate == null ? 1 : 2),
                    "Only equivalent actions for this click may be offered");
            if (alternate != null)
                Require(Wire.Str(Wire.Object(offers[1]["action"]), "name") == alternate,
                        "The independent pattern should not require detailed dispatch evidence");
            if (expected != null)
                Require(!offers[0].ContainsKey("preparationOptions") &&
                        (string)Wire.Object(offers[0]["action"])["name"] == expected &&
                        (string)Wire.Object(offers[0]["click"])["equivalence"] == equivalence,
                        "Incorrect ordinary click semantics for " + role);
        }

        static void IndependentClickActions(string role, string alternate, bool? enabled)
        {
            var control = new Popup { Role = role, Enabled = enabled,
                Actions = new[] { NativeClickAction.LegacyDefault, alternate } };
            var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
            var execution = new NativeExecution(control);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "click", "parameters", Wire.Obj()),
                true, true, actionIntentOffers: true) { DispatchEvidence = true };
            var request = new Request(CancellationToken.None, 5000);
            var facts = Wire.Object(execution.Inspect(op, target, new string[0], request));
            var offers = Wire.Array(facts["primitives"]).Select(Wire.Object).ToArray();
            Require(offers.Select(p => (string)Wire.Object(p["action"])["name"]).SequenceEqual(control.Actions),
                    "A button's legacy action hid the same button's " + alternate);
            var receipt = Wire.Object(execution.Execute(op, Wire.Obj("target", target, "kind", "native_action",
                "primitiveId", offers[1]["id"], "foreground", false), request));
            Require((string)receipt["dispatch"] == "dispatched" && control.Inputs == 1,
                    "Preference is not an execution precondition for " + alternate);
        }

        static void PartialActionEvidence()
        {
            var partial = new NativeObjectState();
            var budget = new Request(CancellationToken.None, 5000);
            var probes = new List<int>();
            foreach (Exception failure in new Exception[] {
                new TimeoutException("provider query only"), new UnauthorizedAccessException("no optional metadata"),
                new Failure("observation_unavailable", "property provider is unavailable")
            })
            {
                var field = new NativeObjectState();
                NativeObjectValueObservation.Read(field, () => { throw failure; }, () => { throw failure; },
                    () => { throw new Exception("password status is unknown"); }, budget);
                Require(field.Replaceable == true && !field.TextValueKnown,
                        "a provider probe failure hid a live ValuePattern or read an unknown private value");
                var actions = NativeClickObjectObservation.Patterns(partial, () => { throw failure; },
                    new[] { 2, 5 }, id => { if (id == 2) throw failure; return true; }, budget);
                Require(actions.SetEquals(new[] { 5 }), "an optional pattern probe hid an independent method");
            }
            foreach (bool failed in new[] { false, true })
            {
                probes.Clear();
                var found = NativeClickObjectObservation.Patterns(partial, () => {
                    if (failed) throw new COMException("optional field missing");
                    return new HashSet<int>();
                }, new[] { 2, 5, 9 }, id => {
                    probes.Add(id);
                    if (id == 5) throw new COMException("unrelated method missing");
                    return id == 9;
                }, budget);
                Require(found.SetEquals(new[] { 9 }) && !partial.ActionsComplete && probes.SequenceEqual(new[] { 2, 5, 9 }),
                        "a missing pattern listing or provider erased a separately callable pattern");
            }
            var ready = NativeClickObjectObservation.Patterns(partial, () => new HashSet<int> { 2 },
                new[] { 2, 5 }, id => { throw new Exception("unnecessary probe"); }, budget);
            Require(ready.Contains(2) && partial.ActionsComplete, "a complete listing must keep its fast path");
            probes.Clear();
            var legacyOnly = NativeClickObjectObservation.Patterns(partial, () => new HashSet<int> { 9 },
                new[] { 2, 5, 9 }, id => { probes.Add(id); return id == 2; }, budget, auxiliary: 9);
            Require(legacyOnly.SetEquals(new[] { 2, 9 }) && probes.SequenceEqual(new[] { 2, 5 }),
                    "a legacy accessibility object without a click method hid an independently callable Invoke");
            try
            {
                NativeClickObjectObservation.Patterns(partial, () => { throw new COMException("gone", unchecked((int)0x80040201)); },
                    new[] { 2 }, id => { throw new Exception("expired target probed"); }, budget);
                throw new Exception("an expired object was treated as a catalogue error");
            }
            catch (COMException error) { if ((uint)error.HResult != 0x80040201) throw; }
            foreach (var pair in new[] {
                new[] { "ControlType.Button", "Invoke.Invoke" },
                new[] { "ControlType.ListItem", "SelectionItem.Select" },
                new[] { "ControlType.CheckBox", "Toggle.Toggle" },
                new[] { "ControlType.TreeItem", "SelectionItem.Select", "ExpandCollapse.Expand", "Invoke.Invoke" },
                new[] { "ControlType.TabItem", "SelectionItem.Select", "ExpandCollapse.Expand" },
                new[] { "ControlType.SplitButton", "Invoke.Invoke", "ExpandCollapse.Expand" },
                new[] { "ControlType.CheckBox", "Toggle.Toggle", "Invoke.Invoke" },
                new[] { "ControlType.Custom", "Invoke.Invoke" },
                new[] { null, "Invoke.Invoke" },
                new[] { "ControlType.ComboBox", "ExpandCollapse.Expand" }
            })
            {
                var control = new Popup { Role = pair[0], Actions = pair.Skip(1).Concat(new[] { pair[1] }).ToArray(), Complete = false };
                var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
                var execution = new NativeExecution(control);
                var op = new NativeWriteOperation(target, Wire.Obj("kind", "click", "parameters", Wire.Obj()),
                    true, true, actionIntentOffers: true) { DispatchEvidence = true };
                var request = new Request(CancellationToken.None, 5000);
                var facts = Wire.Object(execution.Inspect(op, target, new string[0], request));
                var offers = Wire.Array(facts["primitives"]).Select(Wire.Object).ToArray();
                Require(offers.Length == 1 && (string)Wire.Object(offers[0]["action"])["name"] == pair[1],
                        "an incomplete action catalogue hid a callable " + pair[0] + " " + pair[1]);
                if (pair[0] == null || pair[0] == "ControlType.Custom")
                    Require((string)Wire.Object(offers[0]["click"])["equivalence"] == "fallbackOnly",
                            "unknown controls should retain pointer preference");
                if (pair[0] == "ControlType.TreeItem")
                    control.Role = null; // the original pattern is still present on the same retained node
                var receipt = Wire.Object(execution.Execute(op, Wire.Obj("target", target, "kind", "native_action",
                    "primitiveId", offers[0]["id"], "foreground", false), request));
                Require((string)receipt["dispatch"] == "dispatched" && control.Inputs == 1,
                        "the final check rejected the retained " + pair[1]);
            }
        }

        static void PartialExpansion(string change)
        {
            var control = new Popup { Fault = "input_unavailable" };
            var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
            var execution = new NativeExecution(control);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "click", "parameters", Wire.Obj()),
                true, true, actionIntentOffers: true) { DispatchEvidence = true };
            var request = new Request(CancellationToken.None, 5000);
            var facts = Wire.Object(execution.Inspect(op, target, new string[0], request));
            var offer = Wire.Object(Wire.Array(facts["primitives"]).Single());
            Require((string)Wire.Object(offer["action"])["name"] == "ExpandCollapse.Expand" &&
                    (string)Wire.Object(offer["click"])["equivalence"] == "fallbackOnly",
                    "keep a retained expansion fallback without guessing its current state");
            if (change == "expanded") { control.Fault = null; control.Collapsed = false; }
            if (change == "lost") control.Actions = new string[0];
            var receipt = Wire.Object(execution.Execute(op, Wire.Obj("target", target, "kind", "native_action",
                "primitiveId", offer["id"], "foreground", false), request));
            Require((string)receipt["dispatch"] == (change == null ? "dispatched" : "notDispatched") &&
                    control.Inputs == (change == null ? 1 : 0), "unknown expansion and positive conflict were conflated");
        }

        static void ExpandedComboClick()
        {
            var control = new Popup { Collapsed = false, Expanded = true,
                Actions = new[] { "ExpandCollapse.Expand", "ExpandCollapse.Collapse" } };
            var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
            var execution = new NativeExecution(control);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "click", "parameters", Wire.Obj()),
                true, true, actionIntentOffers: true) { DispatchEvidence = true };
            var request = new Request(CancellationToken.None, 5000);
            var facts = Wire.Object(execution.Inspect(op, target, new string[0], request));
            var offer = Wire.Object(Wire.Array(facts["primitives"]).Single());
            Require((string)Wire.Object(offer["action"])["name"] == "ExpandCollapse.Collapse",
                    "an expanded dropdown should retain its actual opposite action");
            var receipt = Wire.Object(execution.Execute(op, Wire.Obj("target", target, "kind", "native_action",
                "primitiveId", offer["id"], "foreground", false), request));
            Require((string)receipt["dispatch"] == "dispatched" && control.Inputs == 1, "collapse was lost");
        }

        static void CheckClickAfterMenu(bool item, bool replace)
        {
            var button = new Popup { NativeMenu = item, Role = item ? "ControlType.MenuItem" : "ControlType.Button",
                Actions = new[] { item ? NativeClickAction.SelectMenu : "Invoke.Invoke" }, ReplaceOnReturn = replace };
            var execution = new NativeExecution(button);
            var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "click", "parameters", Wire.Obj()),
                                              true, true, actionIntentOffers: true);
            var request = new Request(CancellationToken.None, 5000);
            var facts = Wire.Object(execution.Inspect(op, target, new string[0], request));
            Require(button.Returns == 0, "menu was closed during inspection");
            var offer = Wire.Object(Wire.Array(facts["primitives"]).Single());
            execution.Execute(op, Wire.Obj("target", target, "kind", "native_action",
                                "primitiveId", offer["id"], "foreground", false), request);
            Require(button.Returns == (item ? 0 : 1) && button.Inputs == (replace ? 0 : 1),
                    "an unrelated click must release the menu before its final action check");
        }

        static void CheckDirectedMenu(string kind, string action, bool negotiated)
        {
            var popup = new Popup { Role = "ControlType.MenuItem", Actions = new[] { action }, NativeMenu = true };
            var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", kind, "parameters", Wire.Obj()),
                                              kind == "click", kind == "click", actionIntentOffers: negotiated);
            Require(op.Keyboard == null, "Menu negotiation must not start a virtual text or keyboard session");
            var facts = Wire.Object(new NativeExecution(popup).Inspect(op, target, new string[0],
                                    new Request(CancellationToken.None, 5000)));
            var offers = Wire.Array(facts["primitives"]).Select(Wire.Object)
                             .Where(p => (string)p["unit"] == "native_action").ToArray();
            bool offered = negotiated && (kind == "click" || action == NativeClickAction.ShowMenu);
            Require(offers.Length == (offered ? 1 : 0) &&
                    (!offered || Wire.Str(Wire.Object(offers[0]["action"]), "name") == action),
                    "A directed menu offer requires a negotiated session and a matching action for " + kind);
        }

        static void CheckAddressedObject(bool? enabled)
        {
            var r = new Request(CancellationToken.None, 5000);
            bool checkedScope = false;
            var exact = NativeExactActionObservation.Read(null, "Invoke.Invoke", () => true,
                () => checkedScope = true, r);
            exact.Enabled = enabled;
            NativeObjectChecks.CheckState(exact,
                new NativeInputContract { Unit = "native_action", Action = "Invoke.Invoke", ExplicitAction = true },
                NativeObjectEvidenceRequirement.ExactAction);
            Require(checkedScope, "enabled metadata must not replace the final object check");
            var value = new NativeObjectState();
            NativeObjectValueObservation.Read(value, () => null, () => null,
                () => { throw new Exception("unknown privacy cannot authorize value observation"); }, r);
            Require(value.Replaceable == true && !value.TextValueKnown, "optional metadata blocked a retained ValuePattern");
            NativeObjectValueObservation.Read(value, () => true, () => true, () => null, r);
            Require(value.Replaceable == false, "a positive read-only report must remain local to ValuePattern");
            NativeObjectChecks.CheckState(new NativeObjectState { Enabled = enabled, Replaceable = true },
                new NativeInputContract { Unit = "native_value_replace" }, NativeObjectEvidenceRequirement.ValueReplacement);
            var popup = new Popup { Enabled = enabled, Role = "ControlType.MenuItem",
                                     Actions = new[] { "ExpandCollapse.Expand" } };
            var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "openMenu", "parameters", Wire.Obj()),
                                              actionIntentOffers: true);
            var facts = Wire.Object(new NativeExecution(popup).Inspect(op, target, new string[0], r));
            var unit = Wire.Object(Wire.Array(facts["primitives"]).Single());
            Require(Equals(unit["readiness"], "yes") && Equals(unit["satisfiesIntent"], "openMenu") &&
                Wire.Array(unit["pending"]).Length == 0, "live menu action disappeared behind enabled metadata");
        }

        static void CheckVisibleSubmenu(bool visibleAtInspection, bool openAtExecution)
        {
            var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "openMenu", "parameters", Wire.Obj()),
                                              actionIntentOffers: true) { DispatchEvidence = true };
            var popup = new Popup { Role = "ControlType.MenuItem", Actions = new[] { NativeClickAction.OpenSubmenu },
                                    Collapsed = !visibleAtInspection, Expanded = visibleAtInspection };
            var request = new Request(CancellationToken.None, 5000);
            var engine = new NativeExecution(popup);
            var facts = Wire.Object(engine.Inspect(op, target, new string[0], request));
            var offer = Wire.Object(Wire.Array(facts["primitives"]).Single());
            popup.Expanded = openAtExecution;
            popup.Collapsed = !openAtExecution;
            var result = Wire.Object(engine.Execute(op, Wire.Obj("target", target, "kind", "native_action",
                "primitiveId", offer["id"], "foreground", false), request));
            if (openAtExecution)
                Require(Equals(result["dispatch"], "notDispatched") && Equals(result["confirmation"], "confirmed") &&
                        Equals(result["satisfiedIntent"], "openMenu") && popup.Inputs == 0 && !op.Dispatched,
                        "Reopening a visible submenu would close it.");
            else
                Require(Equals(result["dispatch"], "dispatched") && popup.Inputs == 1,
                        "The previous open state hid a collapsed submenu.");
        }

        static void CheckIndependentSubmenuActions(string role)
        {
            var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "openMenu", "parameters", Wire.Obj()),
                                              actionIntentOffers: true);
            var popup = new Popup { Role = role, Actions = new[] {
                "ExpandCollapse.Expand", NativeClickAction.OpenSubmenu, "Invoke.Invoke"
            }};
            var request = new Request(CancellationToken.None, 5000);
            var engine = new NativeExecution(popup);
            var facts = Wire.Object(engine.Inspect(op, target, new string[0], request));
            var offers = Wire.Array(facts["primitives"]).Select(Wire.Object).ToArray();
            Require(offers.Select(unit => Wire.Str(Wire.Object(unit["action"]), "name"))
                        .SequenceEqual(new[] { "ExpandCollapse.Expand", NativeClickAction.OpenSubmenu }),
                    "A missing role or a preferred method hid a separately addressable submenu action.");
            var result = Wire.Object(engine.Execute(op, Wire.Obj("target", target, "kind", "native_action",
                "primitiveId", offers[1]["id"], "foreground", false), request));
            Require(Equals(result["dispatch"], "dispatched") && popup.Inputs == 1,
                    "The native final check enforced the preference as a requirement.");
        }

        static void CheckMenuNegotiation(bool negotiated)
        {
            var popup = new Popup();
            var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "openMenu", "parameters", Wire.Obj()),
                                              actionIntentOffers: negotiated);
            var facts = Wire.Object(new NativeExecution(popup).Inspect(op, target, new string[0],
                                    new Request(CancellationToken.None, 5000)));
            var offers = Wire.Array(facts["primitives"]).Select(Wire.Object).ToArray();
            Require(negotiated
                        ? offers.Length == 1 && (string)offers[0]["satisfiesIntent"] == "openMenu"
                        : offers.Length == 2 && !offers.Any(offer => offer.ContainsKey("satisfiesIntent")),
                    "Explicit menu offers belong only to the negotiated client");
        }

        static void CheckKeyPreparation(bool foreground, bool focused, bool enabled, string expected)
        {
            var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "focus", "parameters", Wire.Obj()));
            var provider = new Keyboard { State = new NativeKeyboardState {
                Enabled = enabled, Focusable = true, Foreground = foreground, Focused = focused,
                WindowRoute = foreground, TextWritable = true, Role = "ControlType.Edit" } };
            var facts = Wire.Object(new NativeKeyboard(provider).Inspect(op, target, new string[0],
                                    new Request(CancellationToken.None, 5000)));
            var options = Wire.Array(Wire.Object(Wire.Array(facts["primitives"])[0])["preparationOptions"]);
            Require(options.SequenceEqual(expected == null ? new string[0] : new[] { expected }),
                    "The keyboard must offer only the preparation possible in the observed state");
        }

        class PointerProbe : INativePointerProvider, INativeElementPointerProvider, INativeGlobalPointer, INativeWindowPointProvider, INativeWindowPoint
        {
            internal int GeometryError = unchecked((int)0x80004005);
            internal bool LayoutUnavailable, LoseReceiver;
            internal Exception LayoutFailure;
            internal bool OtherControl;
            internal string UnreachableCode = "input_unavailable";
            internal int FailMessage;
            internal readonly List<int> WheelDeltas = new List<int>();
            internal readonly List<uint> Messages = new List<uint>();
            public bool DoubleClicks { get { return true; } }
            public INativeWindowPoint ResolvePoint(Dictionary<string, object> t, string[] w, Dictionary<string, object> p, Request r)
            {
                if (OtherControl) throw new InputAddressUnavailable("otherControl", "another element owns this point");
                Element(t, w, r);
                return this;
            }
            public void Refresh(Request r, bool resolveChild)
            {
                r.Check();
                if (LoseReceiver) throw new Failure(UnreachableCode, "original client point is no longer eligible");
            }
            public void Send(uint message, int buttons, int timeout, Action entering)
            {
                entering();
                Messages.Add(message);
                if (message == 0x020a || message == 0x020e) WheelDeltas.Add(buttons >> 16);
                if (Messages.Count == FailMessage) throw new Failure("execution_unknown", "message acknowledgement lost");
            }
            internal bool Obstructed;
            internal bool Reachable, ExactHitRequested;
            internal bool InitiallyAtTarget, ObstructAfterMove, RejectWheel;
            internal int PollsBeforeArrival;
            internal bool CursorArrived, WheelBeforeArrival, WheelPaced;
            internal uint? WheelRouting = 2;
            internal Action<Request> DuringWheelPacing;
            internal NativePointerCapture Image;
            public bool CursorAt(NativePointerPoint point)
            {
                CursorArrived = InitiallyAtTarget || Sends.Count != 0 && Accepted != 0 && PollsBeforeArrival-- <= 0;
                return CursorArrived;
            }
            public Action<Request> WheelMovePacing(NativePointerPoint point)
            {
                if (!NativePointer.PaceWheelAcrossWindows(WheelRouting, new IntPtr(11), new IntPtr(22))) return null;
                return _ =>
                {
                    Require(CursorArrived && Sends.Count == 1, "wheel pacing only follows the actual move");
                    WheelPaced = true;
                    if (DuringWheelPacing != null) DuringWheelPacing(_);
                };
            }
            internal int Accepted = Int32.MaxValue;
            internal int ThrowOn;
            internal readonly List<NativePointerEvent[]> Sends = new List<NativePointerEvent[]>();
            internal NativePointerPoint First, Last;
            public NativePointerCapture Capture(Dictionary<string, object> target, Request r)
            {
                if (Image == null) throw new NotSupportedException("no captured target");
                return Image;
            }
            public NativePointerState Read(Dictionary<string, object> t, NativePointerPoint p,
                                            NativePointerGestureIntent g, bool d, Request r)
            {
                if (Image == null) throw new NotSupportedException("no window target");
                return new NativePointerState { Ready = !Obstructed, Foreground = true, ForegroundReady = true };
            }
            public void Activate(NativePointerState s, Request r) { throw new NotSupportedException(); }
            public void RequireIdle(Request r) { r.Check(); }
            public int Send(NativePointerEvent[] events)
            {
                Sends.Add(events);
                bool wheel = events.Any(e => (e.Flags & 0x1800) != 0);
                if (wheel && !CursorArrived) WheelBeforeArrival = true;
                if (ObstructAfterMove && events.Length == 1 && events[0].Flags == 0xc001) Obstructed = true;
                if (Sends.Count == ThrowOn) throw new InvalidOperationException("dispatch interrupted");
                if (wheel && RejectWheel) return 0;
                return Math.Min(events.Length, Accepted);
            }
            public NativePointerPoint Locate(Dictionary<string, object> t, object p, Request r) { throw new NotSupportedException(); }
            public NativeElementPointerTarget Element(Dictionary<string, object> t, string[] w, Request r, bool exactHit = false)
            {
                ExactHitRequested = exactHit;
                if (LayoutFailure != null) throw LayoutFailure;
                if (LayoutUnavailable) throw new Failure("observation_unavailable", "display layout is unavailable");
                if (Obstructed || Reachable) return new NativeElementPointerTarget {
                    Point = new NativePointerPoint(100, 100), Canvas = new NativeCaptureGeometry(0, 0, 200, 200, 1),
                    Hit = new NativeElementHit(NativeElementHitKind.Target)
                };
                NativePointerProperty.Read(() => { throw new COMException("visual query failed", GeometryError); }, r);
                throw new Failure("input_unavailable", "no visible bounds or clickable point");
            }
            public NativePointerState ReadElement(Dictionary<string, object> t, string[] w, NativeElementPointerTarget p,
                                                  NativePointerGestureIntent g, Request r)
            {
                if (Obstructed)
                    return new NativePointerState();
                if (Reachable)
                    return new NativePointerState { Ready = true, Foreground = true, ForegroundReady = true,
                                                    PhysicalReady = true, Recipient = (IntPtr)1 };
                throw new NotSupportedException();
            }
            public NativeCaptureGeometry ScreenFor(NativePointerPoint[] points, Request r)
            {
                First = points.First(); Last = points.Last();
                return new NativeCaptureGeometry(-1280, 0, 2560, 800, 1);
            }
        }

        static void CheckIndependentClick(bool layoutUnavailable, Exception failure = null)
        {
            var probe = new PointerProbe { LayoutUnavailable = layoutUnavailable, LayoutFailure = failure };
            var button = new Popup { Role = "ControlType.Button", Actions = new[] { "Invoke.Invoke" }, RequireClickRead = true };
            var execution = new NativeExecution(button, pointer: new NativePointer(probe));
            var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "click", "parameters", Wire.Obj()), true, true, actionIntentOffers: true);
            var request = new Request(CancellationToken.None, 5000);
            var facts = Wire.Object(execution.Inspect(op, target, new string[0], request));
            var invoke = Wire.Object(Wire.Array(facts["primitives"]).Single());
            var receipt = Wire.Object(execution.Execute(op, Wire.Obj("target", target, "kind", "native_action",
                "primitiveId", invoke["id"], "foreground", false), request));
            Require((string)receipt["dispatch"] == "dispatched" && button.Inputs == 1 && probe.Sends.Count == 0,
                    "An unavailable pointer observation must preserve the independent button click");
            probe.LayoutUnavailable = false;
            probe.LayoutFailure = null;
            probe.GeometryError = unchecked((int)0x80040201);
            var next = new NativeWriteOperation(target, op.Intent, true, true, actionIntentOffers: true);
            try { execution.Inspect(next, target, new string[0], request); }
            catch (COMException e) { Require(e.HResult == probe.GeometryError, "Wrong lifetime error"); return; }
            throw new Exception("An unavailable original element must not lend its action");
        }

        static void CheckLastObjectRoute(string kind, bool conflict)
        {
            var pointer = new PointerProbe { OtherControl = conflict };
            var button = new Popup { Role = "ControlType.Button", Actions = new[] { "Invoke.Invoke" } };
            var viewport = new Scroll(0);
            var execution = new NativeExecution(button, pointer: new NativePointer(pointer), scroll: new NativeScroll(viewport));
            var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
            var parameters = kind == "scroll" ? Wire.Obj("direction", "down", "pages", 1) : Wire.Obj();
            var operation = new NativeWriteOperation(target, Wire.Obj("kind", kind, "parameters", parameters),
                kind == "click", kind == "click", actionIntentOffers: true) { DispatchEvidence = true };
            var request = new Request(CancellationToken.None, 5000) { MinimumInput = true };
            var facts = Wire.Object(execution.Inspect(operation, target, new string[0], request));
            var offers = Wire.Array(facts["primitives"]);
            Require(offers.Length == 1, "direct address failure lost the last object route for " + kind);
            var offer = Wire.Object(offers.Single());
            var receipt = Wire.Object(execution.Execute(operation, Wire.Obj("target", target, "kind", offer["unit"],
                "primitiveId", offer["id"], "foreground", false), request));
            Require(Equals(receipt["dispatch"], "dispatched") && !pointer.Messages.Any() &&
                    (kind == "scroll" ? viewport.Calls == 1 && button.Inputs == 0 : button.Inputs == 1 && viewport.Calls == 0),
                    "only the surviving addressed object can receive a minimum " + kind + ": " + receipt["detail"]);
        }

        static void CheckDismissedSubmenu(bool callable)
        {
            var menu = new Popup { Role = "ControlType.MenuItem", NoMenuSurface = true,
                                   Actions = callable ? new[] { "Invoke.Invoke" } : new string[0] };
            var execution = new NativeExecution(menu, pointer: new NativePointer(new PointerProbe()));
            var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
            var operation = new NativeWriteOperation(target, Wire.Obj("kind", "click", "parameters", Wire.Obj()),
                true, true, actionIntentOffers: true) { DispatchEvidence = true };
            var request = new Request(CancellationToken.None, 5000) { MinimumInput = true };
            var facts = Wire.Object(execution.Inspect(operation, target, new string[0], request));
            var offers = Wire.Array(facts["primitives"]);
            if (!callable)
            {
                Require(offers.Length == 0 && Equals(facts["addressIssue"], "noMenuSurface") &&
                        Equals(facts["actionsComplete"], true),
                        "the closed submenu has neither an address nor a command");
                return;
            }
            Require(!facts.ContainsKey("addressIssue"), "missing menu geometry cannot revoke a command");
            var offer = Wire.Object(offers.Single());
            var receipt = Wire.Object(execution.Execute(operation, Wire.Obj("target", target, "kind", offer["unit"],
                "primitiveId", offer["id"], "foreground", false), request));
            Require(Equals(receipt["dispatch"], "dispatched") && menu.Inputs == 1, "use the only callable command once");
        }

        static void CheckedAddress()
        {
            var pointer = new PointerProbe { OtherControl = true };
            var execution = new NativeExecution(new Popup(), pointer: new NativePointer(pointer));
            var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
            var operation = new NativeWriteOperation(target, Wire.Obj("kind", "click", "parameters", Wire.Obj("button", "right")),
                true, true, actionIntentOffers: true) { DispatchEvidence = true };
            var request = new Request(CancellationToken.None, 5000) { MinimumInput = true };
            var facts = Wire.Object(execution.Inspect(operation, target, new string[0], request));
            Require(Equals(facts["addressIssue"], "otherControl") && !Wire.Array(facts["primitives"]).Any()
                    && !pointer.Messages.Any(), "a proven conflicting hit must identify that address and send nothing");
        }

        static void CheckDirectedIndependentClick(bool minimum, Exception failure = null)
        {
            var pointer = new PointerProbe { Reachable = true };
            var button = new Popup { ClickUnavailable = failure ??
                new Failure("observation_unavailable", "optional UIA pattern absent") };
            var execution = new NativeExecution(button, pointer: new NativePointer(pointer));
            var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
            var operation = new NativeWriteOperation(target, Wire.Obj("kind", "click", "parameters", Wire.Obj()),
                true, true, actionIntentOffers: true);
            var request = new Request(CancellationToken.None, 5000) { MinimumInput = minimum };
            var facts = Wire.Object(execution.Inspect(operation, target, new string[0], request));
            var point = Wire.Object(Wire.Array(facts["primitives"]).Single());
            var receipt = Wire.Object(execution.Execute(operation, Wire.Obj("target", target, "kind", "pointer_sequence",
                "primitiveId", point["id"], "foreground", false), request));
            Require((string)receipt["dispatch"] == "dispatched" && button.Inputs == 0 && pointer.Sends.Count == 0 &&
                    pointer.Messages.SequenceEqual(new uint[] { 0x201, 0x202 }),
                    "An optional object query must not erase a directed pair on the original element");
        }

        static void CheckClickContinuation(bool chooseAction, int inserted, bool throwAfterAction = false,
                                           string code = "input_unavailable")
        {
            var pointer = new PointerProbe { Reachable = true, Accepted = inserted };
            var button = chooseAction
                ? new Popup { Role = "ControlType.Button", Actions = new[] { "Invoke.Invoke" } }
                : new Popup { Role = "ControlType.ListItem", Actions = new[] { "SelectionItem.Select" } };
            var execution = new NativeExecution(button, pointer: new NativePointer(pointer));
            var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
            var operation = new NativeWriteOperation(target, Wire.Obj("kind", "click", "parameters", Wire.Obj()),
                                                     true, true, actionIntentOffers: true);
            var request = new Request(CancellationToken.None, 5000);
            var offers = Wire.Array(Wire.Object(execution.Inspect(operation, target, new string[0], request))["primitives"])
                             .Select(Wire.Object).ToArray();
            Func<string, Dictionary<string, object>> send = unit => {
                var offer = offers.Single(p => (string)p["unit"] == unit);
                return Wire.Object(execution.Execute(operation, Wire.Obj("target", target, "kind", unit,
                    "primitiveId", offer["id"], "foreground", false), request));
            };
            if (throwAfterAction)
            {
                button.ThrowAfterAction = true;
                var uncertain = send("native_action");
                Require((string)uncertain["dispatch"] == "unknown" && uncertain["retryReason"] == null &&
                        (string)Wire.Object(Wire.Object(uncertain["click"])["continuation"])["kind"] == "stop" &&
                        button.Inputs == 1 && pointer.Sends.Count == 0,
                        "An exception after entering the semantic action must stop the operation");
                return;
            }
            if (chooseAction)
                button.Actions = new string[0]; // Final read of the same button loses only its pattern.
            pointer.LoseReceiver = !chooseAction && inserted == 0;
            operation.DispatchEvidence = true;
            pointer.UnreachableCode = code;
            pointer.FailMessage = chooseAction ? 0 : inserted;
            var receipt = send(chooseAction ? "native_action" : "pointer_sequence");
            var click = Wire.Object(receipt["click"]);
            var transport = Wire.Object(click["transportEvidence"]);
            if (!chooseAction && inserted != 0)
            {
                Require((string)receipt["dispatch"] == (inserted == 1 ? "unknown" : "partial") &&
                        receipt["retryReason"] == null && (string)Wire.Object(click["continuation"])["kind"] == "stop" &&
                        pointer.Messages.SequenceEqual(new uint[] { 0x201, 0x202 }) && button.Inputs == 0,
                        "An unacknowledged message must never replay; release only its original button");
                return;
            }
            Require((string)receipt["dispatch"] == "notDispatched" && (string)receipt["retryReason"] == "routeUnavailable" &&
                    (string)Wire.Object(click["continuation"])["kind"] == "reselectWithinScope" && !((bool)transport["callEntered"]),
                    "Failure before either transport entered must permit another original-target route: " + code);
            var final = send(chooseAction ? "pointer_sequence" : "native_action");
            Require((string)final["dispatch"] == "dispatched" && pointer.Sends.Count == 0 &&
                    pointer.Messages.Count == (chooseAction ? 2 : 0) && button.Inputs == (chooseAction ? 0 : 1),
                    "Complete on the remaining addressed route without system input");
        }

        sealed class CapturedCheckBoxProbe : INativeCapturedClick
        {
            internal int Inspections;
            internal bool Editor, Prepared, Button;
            internal readonly List<bool> Refreshes = new List<bool>();
            internal int Invocations;
            public NativeCapturedAction DefaultClick(Request r)
            {
                Inspections++;
                if (Button) return new NativeCapturedAction("Invoke.Invoke", () => Invocations++);
                if (Editor)
                    return new NativeCapturedAction(NativeCapturedAction.EmptyEditor, () => {
                        Require(Prepared, "A cold editor's default action needs local focus preparation");
                        Invocations++;
                    }, begin => { begin("WM_ACTIVATE"); begin("LegacyIAccessible.Select"); Prepared = true; });
                return new NativeCapturedAction(NativeClickAction.LegacyDefault, () => {});
            }
            public bool DoubleClicks { get { return true; } }
            public void Refresh(Request r, bool resolveChild)
            {
                r.Check();
                Refreshes.Add(resolveChild);
            }
            public void Send(uint message, int buttons, int timeout, Action entering) { throw new NotSupportedException(); }
        }
        static void CheckCapturedClickOptions()
        {
            var receiver = new CapturedCheckBoxProbe();
            var capture = Wire.Obj("node", null, "surface", "window", "capture", "image");
            var mouse = new NativeInputContract { Target = capture, Within = new string[0], WindowPoint = receiver };
            var request = new Request(CancellationToken.None, 5000);
            foreach (var options in new[] { Wire.Obj("count", 2), Wire.Obj("button", "right"),
                                            Wire.Obj("pointerOnly", true), Wire.Obj() })
            {
                var op = new NativeWriteOperation(capture, Wire.Obj("kind", "click", "parameters", options), true, true);
                var candidate = NativeCapturedPointClick.Offer(op, mouse, request);
                Require(options.Count == 0 ? candidate != null && (string)Wire.Object(candidate["click"])["equivalence"] == "capturedPointClick"
                                           : candidate == null && receiver.Inspections == 0,
                        "Only a plain captured left click can consult the checkbox default action");
                if (candidate == null) continue;
                var receipt = Wire.Obj();
                NativeCapturedPointClick.Execute(op, op.Contracts[(string)candidate["id"]], request, receipt);
                Require(receipt.ContainsKey("impact") && Wire.Array(Wire.Object(receipt["impact"])["effects"])
                    .Select(Wire.Object).Any(e => Equals(e["stage"], "input") && Equals(e["transport"], "accessibility") &&
                        Equals(e["mechanism"], NativeClickAction.LegacyDefault) && Equals(e["state"], "invoked")),
                    "A captured control activation must record its actual input mechanism");
            }
            var button = new CapturedCheckBoxProbe { Button = true };
            mouse.WindowPoint = button;
            var current = new NativeWriteOperation(capture, Wire.Obj("kind", "click", "parameters", Wire.Obj()), true, true);
            var buttonOffer = NativeCapturedPointClick.Offer(current, mouse, request);
            NativeCapturedPointClick.Execute(current, current.Contracts[(string)buttonOffer["id"]], request, Wire.Obj());
            Require(button.Invocations == 1 && button.Refreshes.SequenceEqual(new[] { true, false }),
                    "Resolve the image point before qualifying its current button and retain that button through Invoke");
            mouse.WindowPoint = receiver;
            receiver.Editor = true;
            var cold = new NativeWriteOperation(capture, Wire.Obj("kind", "click", "parameters", Wire.Obj()), true, true);
            var offer = NativeCapturedPointClick.Offer(cold, mouse, request);
            Require(!receiver.Prepared, "Read-only inspection must leave the document inactive");
            var result = Wire.Obj();
            NativeCapturedPointClick.Execute(cold, cold.Contracts[(string)offer["id"]], request, result);
            Require(receiver.Invocations == 1 && Wire.Array(Wire.Object(result["impact"])["effects"]).Length == 3,
                    "Local activation, editor focus and one editor click must have distinct receipts");
            foreach (var kind in new[] { "localDocumentFocus", "localMenuFocus", "localMouseEntry", "returnMenu" })
            {
                var pending = new NativeClickProgress();
                var context = pending.Preparing(kind);
                context.Dispatch = "dispatched";
                context.Observation = "confirmed";
                var evidence = pending.Evidence(capture, "windows.windowMessage", "routeUnavailable");
                var preparation = Wire.Object(Wire.Array(evidence["preparationEvidence"]).Single());
                Require(Equals(preparation["effect"], "contextOnly") && Equals(preparation["continuation"], "withinScope") &&
                        Equals(Wire.Object(evidence["continuation"])["kind"], "reselectWithinScope") &&
                        !pending.HasRequestedInput, "Confirmed " + kind + " must keep the other click routes");
                context.Observation = "unknown";
                context.Dispatch = "unknown";
                pending.CheckPreparation();
                var lostContext = pending.Evidence(capture, "windows.windowMessage", "routeUnavailable");
                var lost = Wire.Object(Wire.Array(lostContext["preparationEvidence"]).Single());
                Require(Equals(lost["dispatch"], "unknown") && Equals(lost["effect"], "contextOnly") &&
                        Equals(lost["continuation"], "withinScope") && !pending.HasRequestedInput,
                        "Unknown local readiness must not turn a missing click into possible business input");
                context.Cleanup = "unknown";
                pending.CheckPreparation();
                var uncertain = pending.Evidence(capture, "windows.windowMessage", null);
                Require(Equals(Wire.Object(uncertain["continuation"])["kind"], "observe") &&
                        Equals(Wire.Object(Wire.Array(uncertain["preparationEvidence"]).Single())["effect"], "unknown"),
                        "Unconfirmed preparation must keep its uncertainty");
            }
        }

        sealed class ForegroundProbe : PointerProbe, INativeForegroundWindow
        {
            internal bool Prepared, Lost;
            internal bool AlreadyActive;
            public void Show(Dictionary<string, object> target, Request r)
            {
                Require(Equals(target["surface"], "selected") && !Prepared, "Wrong or repeated window activation");
                Prepared = true;
                if (!AlreadyActive) r.Effect = true;
            }
            public void Prepare(Dictionary<string, object> target, bool focus, bool text, Request r, List<string> effects)
            {
                Prepared = true;
                effects.Add("activate window");
            }
            public void Check(Dictionary<string, object> target, bool focus, bool text, bool pointer, Request r)
            {
                if (!Prepared || Lost) throw new Failure("input_unavailable", "lost foreground");
            }
            public NativePointerPoint Point(Dictionary<string, object> target, object pixel, Request r)
            {
                Require(Prepared, "Resolve points after activation");
                return new NativePointerPoint(Equals(target["node"], "source") ? 50 : 150, 200);
            }
        }

        sealed class DesktopKeys : INativeKeyboardProvider, INativeKeyboardTextProvider,
                                   INativeGlobalKeyboardAuthority, INativeKeyboardSequence
        {
            internal List<NativeKeyEvent[]> Sent = new List<NativeKeyEvent[]>();
            internal Action AfterSend;
            public void RequireGlobalInput() { }
            public bool Held(int code) { return false; }
            public int Send(NativeKeyEvent[] events)
            {
                Sent.Add(events);
                if (AfterSend != null) AfterSend();
                return events.Length;
            }
            public NativeKeyboardState Read(Dictionary<string, object> target, string[] within, Request r, bool text = false)
            { return new NativeKeyboardState { Enabled = true, LocalFocus = true }; }
            public void RequireIdle(NativeKeyEvent[] events, Request r) { }
            public void Focus(NativeKeyboardState s, Request r) { throw new NotSupportedException(); }
            public INativeKeyboardSequence BeginSequence(NativeKeyboardState s, Request r) { return this; }
            public void Validate(Request r) { }
            public NativeTextSelection Selection(NativeKeyboardState s, Request r) { throw new NotSupportedException(); }
            public void SelectAll(NativeKeyboardState s, Request r) { throw new NotSupportedException(); }
        }

        static void CheckForeground(string kind, bool loseFocus = false)
        {
            var probe = new ForegroundProbe { Accepted = 64 };
            var keys = new DesktopKeys();
            if (loseFocus) keys.AfterSend = () => probe.Lost = true;
            var execution = new NativeExecution(null, pointer: new NativePointer(probe),
                                                desktopKeyboard: new NativeKeyboard(keys));
            var desktop = Wire.Obj("session", "session", "global", true);
            Func<string, object> point = node => Wire.Obj("point", null, "target", Wire.Obj(
                "session", "session", "instance", "app", "rootWindow", "root", "surface", "window",
                "capture", null, "node", node));
            var args = Wire.Obj("windowPoint", point("source"));
            if (kind == "drag") args["windowEnd"] = point("end");
            if (kind == "replace") args["text"] = "";
            if (kind == "insert") args["text"] = "x";
            if (kind == "key")
            {
                args["key"] = "Left";
                var locator = Wire.Object(args["windowPoint"]);
                var image = Wire.Object(locator["target"]);
                image["node"] = null;
                image["capture"] = "image";
                locator["point"] = Wire.Obj("x", 5, "y", 20);
            }
            if (kind == "scroll") { args["direction"] = "down"; args["pages"] = 1; }
            var intent = Wire.Obj("kind", kind, "parameters", args);
            execution.Validate(intent, desktop);
            Require(!probe.Prepared, "validation must not activate a window");
            var op = new NativeWriteOperation(desktop, intent) { DispatchEvidence = true };
            var receipt = Wire.Object(execution.Execute(op, Wire.Obj("target", desktop, "kind", "global_input",
                "primitiveId", "global", "foreground", false), new Request(CancellationToken.None, 5000, true)));
            Require(probe.Prepared && Wire.Array(receipt["preparation"]).Length > 0, "Missing activation evidence");
            if (loseFocus)
                Require(keys.Sent.Count == 1 && Equals(receipt["dispatch"], "partial") && receipt["errorCode"] != null,
                        "Stopped after select-all when receiver changed");
            else if (kind == "focus") Require(Equals(receipt["confirmation"], "confirmed"), "Focus was not verified");
            else
            {
                Require(Equals(receipt["dispatch"], "dispatched"), "Missing foreground input for " + kind + ": " + receipt["detail"]);
                if (kind == "key") Require(probe.Sends.Count == 1 && keys.Sent.Count == 1,
                                           "Point key moves the user pointer and sends one key, without a click");
                if (kind == "drag") Require(probe.First.X == 50 && probe.Last.X == 150, "Wrong physical drag endpoints");
                if (kind == "replace") Require(keys.Sent.Count == 2 && keys.Sent[1][0].Code == 8, "Expected select-all and Backspace");
            }
        }

        static void CheckShowWindow(bool active, bool lost)
        {
            var input = new ForegroundProbe { AlreadyActive = active, Lost = lost };
            var execution = new NativeExecution(null, pointer: new NativePointer(input));
            var desktop = Wire.Obj("session", "session", "global", true);
            var window = Wire.Obj("session", "session", "instance", "app", "rootWindow", "root",
                                  "surface", "selected", "capture", null, "node", null);
            var intent = Wire.Obj("kind", "showWindow", "parameters", Wire.Obj("window", window));
            Require(execution.Capabilities.Contains("nativeGlobalInput:showWindow"), "No foreground window intent");
            execution.Validate(intent, desktop);
            Require(!input.Prepared, "Validation cannot activate the selected window");
            var command = Wire.Obj("target", desktop, "kind", "global_input", "primitiveId", "global", "foreground", false);
            if (active)
            {
                window["session"] = "other";
                try { execution.Validate(intent, desktop); throw new Exception("Accepted another session's window"); }
                catch (Failure error) { Require(error.Code == "stale_target", "Wrong stale window failure"); }
                window["session"] = "session";
                try
                {
                    execution.Execute(new NativeWriteOperation(desktop, intent), command,
                                      new Request(CancellationToken.None, 5000, false));
                    throw new Exception("Window activation requires global input permission");
                }
                catch (Failure error) { Require(error.Code == "permission_required", "Wrong permission failure"); }
                var cancelled = Wire.Object(execution.Execute(new NativeWriteOperation(desktop, intent), command,
                    new Request(new CancellationToken(true), 5000, true)));
                Require(!input.Prepared && Equals(cancelled["errorCode"], "cancelled") &&
                        Equals(cancelled["dispatch"], "notDispatched"), "Cancellation must not activate a window");
            }
            var op = new NativeWriteOperation(desktop, intent);
            var result = Wire.Object(execution.Execute(op, command, new Request(CancellationToken.None, 5000, true)));
            Require(input.Prepared && input.Sends.Count == 0 && input.Messages.Count == 0,
                    "Window activation must leave pointer and controls alone");
            Require(Equals(result["confirmation"], lost ? "unavailable" : "confirmed") &&
                    Equals(result["dispatch"], active ? "notDispatched" : lost ? "unknown" : "dispatched") &&
                    Equals(result["errorCode"], lost ? "input_unavailable" : null),
                    "Window activation must distinguish an existing foreground, a confirmed switch and a lost target");
            var effect = Wire.Object(Wire.Array(Wire.Object(result["impact"])["effects"]).Single());
            Require(Equals(effect["transport"], "activation") &&
                    Equals(effect["state"], active ? "notInvoked" : lost ? "possible" : "invoked"),
                    "The foreground result must retain activation evidence");
        }

        static void CheckGlobalWindowClick(int accepted, string expected)
        {
            var input = new PointerProbe { Reachable = true, Accepted = accepted };
            var desktop = Wire.Obj("session", "session", "global", true);
            var element = Wire.Obj("session", "session", "instance", "app", "rootWindow", "root",
                                   "surface", "window", "capture", null, "node", "original");
            var intent = Wire.Obj("kind", "click", "parameters", Wire.Obj("windowPoint", Wire.Obj("target", element, "point", null)));
            var op = new NativeWriteOperation(desktop, intent);
            var execution = new NativeExecution(new Popup(), pointer: new NativePointer(input));
            execution.Validate(intent, desktop);
            var receipt = Wire.Object(execution.Execute(op, Wire.Obj("target", desktop, "kind", "global_input",
                "primitiveId", "global", "foreground", false), new Request(CancellationToken.None, 5000, true)));
            Require((string)receipt["dispatch"] == expected && !receipt.ContainsKey("click") &&
                    NativeWriteOperation.Same(Wire.Object(receipt["target"]), desktop) && input.Messages.Count == 0,
                    "A global window click must retain its original binding through physical dispatch and report its progress");
            if (accepted == 2)
                Require(input.Sends.Count == 2 && input.Sends.Last().Single().Flags == 4,
                        "A partially inserted window click releases only its paired button");
        }

        static void CheckRawPointer(string kind, int accepted, string dispatch, bool authorize = true, int throwOn = 0)
        {
            var probe = new PointerProbe { Accepted = accepted, ThrowOn = throwOn };
            var execution = new NativeExecution(null, pointer: new NativePointer(probe));
            var target = Wire.Obj("session", "test", "global", true);
            var parameters = kind == "drag" ? Wire.Obj("fromX", -10, "fromY", 20, "toX", 70, "toY", 60)
                            : kind == "scroll" ? Wire.Obj("x", -10, "y", 20, "direction", "down", "pages", 1)
                            : Wire.Obj("x", -9.125, "y", 20.75, "button", "right");
            var intent = Wire.Obj("kind", kind, "parameters", parameters);
            execution.Validate(intent, target);
            var receipt = Wire.Object(execution.Execute(new NativeWriteOperation(target, intent) { DispatchEvidence = true },
                Wire.Obj("kind", "global_input", "target", target, "foreground", false, "primitiveId", "global"),
                new Request(CancellationToken.None, 5000, authorize)));
            Require(execution.Capabilities.Contains("nativeGlobalInput:" + kind) &&
                    !execution.Capabilities.Contains("nativeGlobalInput:key") && (string)receipt["dispatch"] == dispatch,
                    "Raw input must report the actual gesture support and accepted prefix");
            var effects = Wire.Array(Wire.Object(receipt["impact"])["effects"]);
            Require((effects.Length > 0) == authorize, "An actual global input call must be distinguishable from pre-dispatch refusal");
            var impact = Wire.Object(receipt["impact"]);
            Require(impact.ContainsKey("systemInput") == authorize, "Missing SendInput progress or invented event");
            if (authorize)
            {
                var batches = Wire.Array(impact["systemInput"]).Select(Wire.Object).ToArray();
                var input = batches.Single(item => Equals(item["stage"], "input"));
                Require(batches.Sum(item => (int)item["entered"]) == probe.Sends.Count &&
                        batches.Sum(item => (int)item["offered"]) == probe.Sends.Sum(batch => batch.Length),
                        "Not all input batches including cleanup were accounted for");
                Require((int)input["returned"] == (int)input["entered"] - (throwOn != 0 ? 1 : 0) &&
                        (bool)input["uncertain"] == (throwOn != 0),
                        "Entered but unanswered input must not appear as a successful return");
                if (kind == "click")
                    Require((int)input["accepted"] == accepted &&
                            batches.Count(item => Equals(item["stage"], "cleanup")) == (accepted == 2 ? 1 : 0),
                            "Cleanup must not inflate the accepted prefix");
            }
            if (!authorize)
                Require(probe.Sends.Count == 0, "An unauthorized raw gesture must send nothing");
            else
            {
                Require(probe.First.X == -10 && probe.First.Y == 20, "Raw points must keep native screen coordinates");
                if (kind == "drag")
                    Require(probe.Last.X == 70 && probe.Last.Y == 60 && probe.Sends.Last().Last().Flags == 4,
                            "The full drag must end with its own button release");
                if (kind == "click" && accepted == 2)
                    Require(probe.Sends.Count == 2 && probe.Sends[1].Single().Flags == 16,
                            "A partial right click sends only its paired release");
            }
        }

        static void CheckWheelRequest(double pages, string direction, int[] expected)
        {
            var probe = new PointerProbe { InitiallyAtTarget = true };
            var intent = Wire.Obj("kind", "scroll", "parameters", Wire.Obj("x", 30, "y", 40, "pages", pages, "direction", direction));
            var original = Wire.Obj("session", "test", "global", true);
            var receipt = Wire.Object(new NativePointer(probe).ExecuteGlobal(
                new NativeWriteOperation(original, intent), new Request(CancellationToken.None, 5000, true)));
            Require(Equals(receipt["dispatch"], "dispatched") &&
                    probe.Sends.SelectMany(events => events).Select(e => e.Data).SequenceEqual(expected),
                    "Global wheel lost a fractional remainder or rejected a positive page count: " + pages);
            NativeScroll.Validate(Wire.Obj("kind", "scroll", "parameters", Wire.Obj("pages", pages, "direction", direction)));
        }

        static Dictionary<string, object> CoordinateWheel(bool global, PointerProbe probe, out NativeWriteOperation op,
                                                          Request request = null)
        {
            var target = global ? Wire.Obj("session", "test", "global", true)
                                : Wire.Obj("surface", "original", "node", null, "capture", "image");
            var intent = Wire.Obj("kind", "scroll", "parameters", Wire.Obj("x", 30, "y", 40, "pages", 1, "direction", "right"));
            op = new NativeWriteOperation(target, intent);
            var pointer = new NativePointer(probe);
            var r = request ?? new Request(CancellationToken.None, 5000, true);
            if (global) return Wire.Object(pointer.ExecuteGlobal(op, r));
            var box = new NativeCaptureGeometry(0, 0, 200, 200, 200);
            probe.Image = new NativePointerCapture(target, box, box, "one display", new[] { box });
            var facts = Wire.Object(pointer.Inspect(op, target, new string[0], r));
            var contract = Wire.Object(Wire.Array(facts["primitives"]).Single());
            return Wire.Object(pointer.Execute(op, Wire.Obj("target", target, "kind", "pointer_sequence",
                "foreground", false, "primitiveId", contract["id"]), r));
        }

        sealed class ViewportProbe : PointerProbe, INativeWindowViewport
        {
            internal readonly Scroll Pattern = new Scroll(0);
            internal string Mode;
            public NativeScrollState ReadViewport(string direction, bool position, Request r)
            {
                r.Check();
                if (Mode == "optional") throw new COMException("no optional UIA provider", unchecked((int)0x80004001));
                int previous = Pattern.Calls + Messages.Count;
                return new NativeScrollState {
                    Enabled = true, LocatorEnabled = true, Scrollable = true, Role = "ControlType.Pane",
                    ContainingViewport = previous > 0 && Mode.StartsWith("changed") ? "outer" : "inner",
                    Percent = 25, ViewSize = Mode == "changed-wheel" ? (double?)null : 15
                };
            }
        }

        static void CheckRecreatedPeer()
        {
            var request = new Request(CancellationToken.None, 5000, true);
            bool compared = false;
            var dead = NativeObservationIdentity.Verify("reused",
                () => { throw new System.Windows.Automation.ElementNotAvailableException(); },
                () => { compared = true; return true; }, request);
            Require(dead == NativeObservationIdentityState.Changed && !compared,
                    "a destroyed UIA peer must not restrict a newly observed subtree that reused its RuntimeId");
            var missing = NativeObservationIdentity.Verify("x", () => { throw new COMException(); }, () => true, request);
            var conflict = NativeObservationIdentity.Verify("x", () => "x", () => false, request);
            var comparison = NativeObservationIdentity.Verify("x", () => "x",
                () => { throw new System.Windows.Automation.ElementNotAvailableException(); }, request);
            Require(missing == NativeObservationIdentityState.Ambiguous &&
                    conflict == NativeObservationIdentityState.Ambiguous &&
                    comparison == NativeObservationIdentityState.Ambiguous,
                    "incomplete comparisons cannot prove which of the two peers expired");
        }

        static void CheckImageViewport(string mode)
        {
            var target = Wire.Obj("surface", "original", "node", null, "capture", "image");
            var intent = Wire.Obj("kind", "scroll", "parameters", Wire.Obj("x", 30, "y", 40, "pages", 2.5, "direction", "down"));
            var op = new NativeWriteOperation(target, intent);
            var probe = new ViewportProbe { Reachable = true, Mode = mode };
            var driver = new NativeExecution(null, pointer: new NativePointer(probe), scroll: new NativeScroll(probe.Pattern));
            var request = new Request(CancellationToken.None, 5000, true);
            var context = Wire.Object(driver.Inspect(op, target, new string[0], request));
            bool wheel = mode == "changed-wheel" || mode == "optional";
            var offers = Wire.Array(context["primitives"]).Select(Wire.Object);
            Require(offers.Any(p => (string)p["unit"] == "pointer_sequence"), "The exact image wheel must remain available");
            var chosen = offers.Single(p => (string)p["unit"] == (wheel ? "pointer_sequence" : "native_scroll"));
            Require(Equals(chosen["globalInput"], "no") && Equals(chosen["unit"], wheel ? "pointer_sequence" : "native_scroll"),
                    "the selected image scroll mechanism must preserve the original surface");
            var result = Wire.Object(driver.Execute(op, Wire.Obj("target", target, "kind", chosen["unit"],
                "foreground", false, "primitiveId", chosen["id"]), request));
            bool changed = mode.StartsWith("changed");
            int expected = changed ? 1 : 3;
            Require(probe.Sends.Count == 0 && probe.Messages.Count == (wheel ? expected : 0) &&
                    probe.Pattern.Calls == (wheel ? 0 : expected) && Equals(result["dispatch"], changed ? "partial" : "dispatched") &&
                    result["retryReason"] == null, "image scroll must retain the original viewport through page two: " + mode);
        }

        static void CheckCoordinateWheel()
        {
            var early = new List<string>();
            NativeWriteOperation op;
            foreach (bool global in new[] { false, true })
            {
                var probe = new PointerProbe { PollsBeforeArrival = 2, Reachable = true };
                var receipt = CoordinateWheel(global, probe, out op);
                if (!global)
                {
                    Require(probe.Sends.Count == 0 && probe.Messages.SequenceEqual(new uint[] { 0x020e }) && probe.WheelDeltas.Single() == 360,
                            "an App wheel must reach the original HWND without moving the cursor");
                    continue;
                }
                if (probe.WheelBeforeArrival) early.Add(global ? "Computer" : "App image");
                Require((string)receipt["dispatch"] == "dispatched", "coordinate wheel should complete once");
                Require(probe.WheelPaced, "a changed coordinate must allow its movement to be processed before the wheel");
                if (!probe.WheelBeforeArrival)
                    Require(Wire.Array(receipt["preparation"]).SequenceEqual(new[] { "pointerPosition" }) &&
                            probe.Sends.Count == 2 && probe.Sends[0].Single().Flags == 0xc001 &&
                            probe.Sends[1].Single().Flags == 0x1000 && probe.Sends[1][0].Data == 360,
                            "a single positioned horizontal wheel must carry the requested direction and amount");
            }
            Require(early.Count == 0, "wheel sent before cursor arrival on: " + String.Join(", ", early));
            foreach (uint? routing in new uint?[] { 0, 1, null })
            {
                var unrelated = new PointerProbe { WheelRouting = routing,
                    DuringWheelPacing = _ => { throw new Exception("unrelated pointer window is busy"); } };
                var routed = CoordinateWheel(true, unrelated, out op);
                Require((string)routed["dispatch"] == "dispatched" && !unrelated.WheelPaced && unrelated.Sends.Count == 2,
                        "global wheel follows system routing without waiting on an unrelated HWND");
            }
            Require(!NativePointer.PaceWheelAcrossWindows(2, new IntPtr(11), new IntPtr(11)) &&
                    !NativePointer.PaceWheelAcrossWindows(2, IntPtr.Zero, new IntPtr(11)) &&
                    !NativePointer.PaceWheelAcrossWindows(2, new IntPtr(11), IntPtr.Zero),
                    "same or unknown windows need no cross-window input pacing");
            foreach (bool cancel in new[] { false, true })
            {
                using (var cancellation = new CancellationTokenSource())
                {
                    var interrupted = new PointerProbe { DuringWheelPacing = r =>
                    {
                        if (cancel) cancellation.Cancel(); else r.Deadline = Wire.Now;
                        r.Check();
                    }};
                    var request = new Request(cancellation.Token, 5000, true);
                    var stopped = CoordinateWheel(true, interrupted, out op, request);
                    var effect = Wire.Object(Wire.Array(Wire.Object(stopped["impact"])["effects"]).Single());
                    Require((string)stopped["errorCode"] == (cancel ? "cancelled" : "deadline_exceeded") &&
                            (string)stopped["dispatch"] == "notDispatched" && !op.Dispatched &&
                            interrupted.Sends.Count == 1 && (string)effect["stage"] == "preparation" &&
                            (string)effect["state"] == "invoked", "interrupted pacing only moves the physical pointer");
                }
            }
            {
                bool global = true;
                var onPoint = new PointerProbe { InitiallyAtTarget = true };
                var receipt = CoordinateWheel(global, onPoint, out op);
                Require(!onPoint.WheelPaced && onPoint.Sends.Count == 1 && onPoint.Sends[0].Single().Flags == 0x1000 &&
                        Wire.Array(receipt["preparation"]).Length == 0 &&
                        (string)receipt["dispatch"] == "dispatched", "a stationary pointer only needs the wheel");
                var stalled = new PointerProbe { PollsBeforeArrival = Int32.MaxValue };
                receipt = CoordinateWheel(global, stalled, out op);
                Require(!op.Dispatched && (string)receipt["dispatch"] == "notDispatched" &&
                        stalled.Sends.Count == 1 && stalled.Sends[0].Single().Flags == 0xc001,
                        "when the cursor cannot reach the requested point, do not wheel at its old location");
                var failure = new PointerProbe { ThrowOn = 1 };
                receipt = CoordinateWheel(global, failure, out op);
                Require(!op.Dispatched && (string)receipt["dispatch"] == "notDispatched" &&
                        failure.Sends.Count == 1 && failure.Sends[0].Single().Flags == 0xc001,
                        "an interrupted position change cannot be reported as an attempted wheel");
                if (global)
                {
                    var movement = Wire.Object(Wire.Array(Wire.Object(receipt["impact"])["effects"]).Single());
                    Require((string)movement["stage"] == "preparation" && (string)movement["state"] == "possible",
                            "the interrupted move is the only possible global side effect");
                }
                var rejected = new PointerProbe { RejectWheel = true };
                receipt = CoordinateWheel(global, rejected, out op);
                Require(!op.Dispatched && (string)receipt["dispatch"] == "notDispatched" && rejected.Sends.Count == 2,
                        "when SendInput accepts zero wheel events, the move is the only effect");
                if (global)
                {
                    var effects = Wire.Array(Wire.Object(receipt["impact"])["effects"]).Select(Wire.Object).ToArray();
                    Require(effects.Length == 2 && (string)effects[0]["stage"] == "preparation" &&
                            (string)effects[0]["state"] == "invoked" && (string)effects[1]["stage"] == "input" &&
                            (string)effects[1]["state"] == "notInvoked",
                            "global receipts distinguish accepted cursor movement from a rejected wheel");
                }
                var uncertain = new PointerProbe { ThrowOn = 2 };
                receipt = CoordinateWheel(global, uncertain, out op);
                Require(op.InputTerminated && (string)receipt["dispatch"] == "unknown" && receipt["retryReason"] == null &&
                        uncertain.Sends.Count == 2 && uncertain.Sends.Last().Single().Flags == 0x1000,
                        "an uncertain wheel stops this operation and is never repeated");
            }
            var obstruction = new PointerProbe { Reachable = true, Obstructed = true };
            var covered = CoordinateWheel(false, obstruction, out op);
            Require(Equals(covered["dispatch"], "dispatched") && obstruction.Sends.Count == 0 && op.Dispatched,
                    "desktop occlusion must not make a captured point ineligible for addressed input");
        }

        static void CheckEditProtocolIdentity()
        {
            const string spoof = "WindowsForms10.EDIT.app.0.abc_r6_ad1";
            var standard = new NativeCharacterClassEvidence { NativeClass = "Edit", RealClass = "Edit", Unicode = true };
            var host = new NativeCharacterClassEvidence { NativeClass = "Host", RealClass = "Host" };
            var editor = new NativeCharacterClassEvidence { NativeClass = "Scintilla", RealClass = "Scintilla" };
            Require(standard.PreferPasteMessage(false) && !standard.PreferPasteMessage(true) &&
                    !host.PreferPasteMessage(false) && editor.PreferPasteMessage(false) &&
                    !editor.PreferPasteMessage(true),
                    "A dedicated document editor supports WM_PASTE independently of its host's shortcut handling");
            Require(NativeCharacterClasses.Resolve(standard).Family != null &&
                    NativeSelectionInsertMechanism.Resolve(standard, 0, false) != null,
                    "A standard Edit may use its native protocol independent of the UIA provider and display label");
            standard.NativeClass = standard.RealClass = spoof;
            Require(NativeCharacterClasses.Resolve(standard).Family == null &&
                    NativeSelectionInsertMechanism.Resolve(standard, 4, true) == null,
                    "A generated class spelling alone cannot grant the Edit message contract");
            standard.NativeClass = standard.RealClass = "ArbitraryWidget";
            standard.StandardClassIndex = 65536 + 4;
            Require(NativeCharacterClasses.Resolve(standard).Family != null &&
                    NativeSelectionInsertMechanism.Resolve(standard, 4, true) != null &&
                    NativeSelectionInsertMechanism.Resolve(standard, 4 | 0x800, true) == null &&
                    NativeSelectionInsertMechanism.Resolve(standard, 0, false) == null,
                    "A declared Edit supports character delivery and writable multiline selection; wrapped single-line handlers remain in control");
            var writable = new NativeCharacterEvidence { Runtime = "original", HwndRuntime = "original",
                RawWindow = (IntPtr)10, NativeFocus = (IntPtr)10, SameElement = true, Leaf = true, Standalone = true,
                Unicode = true, KnownEditFamily = true, Focused = true, Enabled = true, Writable = true };
            Require(NativeCharacterEligibility.Eligible(writable),
                    "A proven focused native Edit keeps its character route when the UIA role is renamed");
            writable.HwndRuntime = "neighbor";
            Require(!NativeCharacterEligibility.Eligible(writable), "A semantic label cannot waive exact HWND/UIA identity");
            standard.StandardClassIndex = 65536 + 30;
            Require(standard.RichEdit20 && !standard.Edit, "RichEdit and ordinary Edit have different message protocols");
            standard.NativeClass = standard.RealClass = "WindowsForms10.RichEdit20W.lookalike";
            standard.StandardClassIndex = 0;
            Require(!standard.RichEdit20, "A class prefix cannot authorize rich-editor-specific messages");
            standard.RealClass = "RichEditD2DPT";
            Require(standard.RichEdit20 && !standard.Edit, "the DirectWrite plain text RichEdit exposes the rich edit protocol");
            standard.RealClass = "RichEditD2DPT.custom";
            Require(!standard.RichEdit20, "do not infer a native rich editor from a partial class name");
        }

        static void CheckSegmentedRangeContract()
        {
            var state = new NativeKeyboardState { Role = "ControlType.Spinner", TextSelection = true };
            var document = new UiaTextRange { Text = "12:34", End = 5, ReadOnly = (left, right) => false };
            var owner = new NativeUiaKeyboard { Pattern = new UiaTextPattern { DocumentRange = document } };
            var request = new Request(CancellationToken.None, 5000);
            Require(owner.Replacement(state, "other", request) == null && owner.Replacement(state, "23:45", request) == null,
                    "A calendar-shaped value in an ordinary editable spinner is no basis for section edits or rejection");
            document.ReadOnly = (left, right) => left == 2 && right == 3;
            state.Role = "ControlType.Custom";
            var segmented = owner.Replacement(state, "23:45", request);
            Require(segmented != null && segmented.Count == 2 && segmented.Segment(1, request).Text == "45",
                    "Independently writable numeric fields separated by a read-only range permit section edits");
            string prefix = "1:" + new string('2', 125);
            document.Text = prefix + "\r\nTAIL";
            document.End = document.Text.Length;
            document.ReadOnly = (left, right) => left == 1 && right == 2;
            Require(owner.Replacement(state, prefix, request) == null,
                    "A bounded sample ending in CRLF cannot hide an unobserved suffix or confirm replacement");
            document.Text = "12:34\r\n";
            document.End = document.Text.Length;
            document.ReadOnly = (left, right) => left == 2 && right == 3;
            Require(owner.Replacement(state, "12:34", request) == null,
                    "Unproven document terminators are still part of the displayed value");
            document.Text = "12:34";
            document.End = document.Text.Length;
            document.ReadOnly = (left, right) => null;
            Require(owner.Replacement(state, "23:45", request) == null, "Unknown range attributes keep ordinary editing available");
        }

        static void Main()
        {
            try { RunTests(); }
            catch (Exception error)
            {
                Console.Error.WriteLine(error.Message);
                Console.Error.WriteLine(error.StackTrace);
                Environment.ExitCode = 1;
            }
        }

        static void CheckInputReserve()
        {
            var root = Wire.Obj("node", null, "surface", "live", "capture", null);
            var write = new NativeWriteOperation(root, Wire.Obj("kind", "key", "parameters", Wire.Obj("key", "F1"))) { DispatchEvidence = true };
            var query = new NativeQueryRequest("op", root, Wire.Obj("kind", "inputContext", "within", new string[0]));
            var request = new Request(CancellationToken.None, 3000);
            var hard = request.Deadline;
            bool stoppedProbe = false;
            try
            {
                CollectInputContextPass.Run(query, request, write, (op, t, within, r) => {
                    Require(r.Deadline < hard, "Optional keyboard evidence must leave time for the direct pair");
                    r.Deadline = Wire.Now - 1;
                    r.Check();
                    return null;
                });
            }
            catch (Failure error) { stoppedProbe = error.Code == "observation_incomplete"; }
            Require(stoppedProbe && !request.Effect && request.Deadline == hard,
                    "A local probe expiry must preserve the operation, deadline and original address");
            query.Query["minimum"] = true;
            var sent = CollectInputContextPass.Run(query, request, write,
                (op, t, within, r) => r.Deadline == hard && r.MinimumInput && t == root);
            Require(Equals(sent, true), "Address inspection consumes the remaining budget on the same operation");
            query.Query.Remove("minimum");
            var shortRequest = new Request(CancellationToken.None, 350);
            var next = new NativeWriteOperation(root, write.Intent) { DispatchEvidence = true };
            var until = shortRequest.Deadline;
            var first = CollectInputContextPass.Run(query, shortRequest, next, (op, t, within, r) => {
                op.Bind(t, within);
                return r.MinimumInput;
            });
            query.Query["minimum"] = true;
            var reused = CollectInputContextPass.Run(query, shortRequest, next,
                (op, t, within, r) => { throw new Exception("The implicit address inspection was repeated"); });
            Require(ReferenceEquals(reused, first), "A narrow query must reuse the immediately preceding address result");
            query.Query.Remove("minimum");
            var fallback = CollectInputContextPass.Run(query, shortRequest, next,
                (op, t, within, r) => !r.MinimumInput && r.Deadline == until);
            Require(Equals(first, true) && Equals(fallback, true),
                    "A short budget must not force every subsequent inspection back to an exhausted address");
            query.Query["minimum"] = true;
            var explicitQuery = CollectInputContextPass.Run(query, shortRequest, next,
                (op, t, within, r) => r.MinimumInput && r.Deadline == until);
            Require(Equals(explicitQuery, true), "An explicit independent inspection retains the original deadline");
        }

        static void RunTests()
        {
            CheckInputReserve();
            var unknown = NativeObservationScope.Unknown("UIA parent unavailable at observation");
            var known = new NativeObservationScope(NativeOwnershipState.Confirmed, "live handle");
            var unrelated = new NativeObservationScope(NativeOwnershipState.Outside, "other window");
            int lookups = 0;
            Func<NativeObservationScope> controlView = () => { lookups++; return known; };
            Require(known.ConfirmsOwner(controlView) && !unrelated.ConfirmsOwner(controlView) && lookups == 0,
                    "Conclusive raw ownership must not be replaced by a filtered ancestor");
            Require(unknown.ConfirmsOwner(controlView) && lookups == 1 &&
                    !unknown.ConfirmsOwner(() => unrelated) && !unknown.ConfirmsOwner(() => unknown),
                    "A missing raw parent should use a live alternate path on this same peer and window");
            Require(!new NativeObservationScope(NativeOwnershipState.Unknown, "restricted", true)
                        .ConfirmsOwner(controlView) && lookups == 1,
                    "Observation-only restrictions cannot be removed by a filtered view");
            Require(!new NativeObservationAuthority(unknown, "original", false).ObservationOnly &&
                    !new NativeObservationAuthority(known, null, false).ObservationOnly,
                    "The original retained object can supply live evidence when observation was incomplete");
            Require(new NativeObservationAuthority(unrelated, "other", false).ObservationOnly &&
                    new NativeObservationAuthority(unknown, null, true).ObservationOnly,
                    "A positive original ownership conflict must not be repaired by rebinding");
            var live = new Request(CancellationToken.None, 500);
            NativeObservationIdentity.RequireOriginal("original", () => null, live);
            NativeObservationIdentity.RequireOriginal("original", () => { throw new InvalidOperationException(); }, live);
            bool conflict = false;
            try { NativeObservationIdentity.RequireOriginal("original", () => "sibling", live); }
            catch (Failure error) { conflict = error.Code == "stale_target"; }
            Require(conflict, "A changed live RuntimeId cannot borrow a new address");
            TargetOrder();
            ObservationRefreshTests.Run();
            ObservationFrameTests.Run();
            HeldDragTests.Run();
            AppHeldDragTests.Run();
            GeometryRecoveryTests.Run();
            WindowLifetimeTests.Run();
            PreviewHandoff.Check(false);
            PreviewHandoff.Check(true);
            PreviewHandoff.Check(false, false);
            CheckEditProtocolIdentity();
            CheckSegmentedRangeContract();
            Require(!NativeCompositeEditorLayout.CanTraverse(false, false, true, false) &&
                    !NativeCompositeEditorLayout.CanTraverse(true, true, false, true),
                    "An independently focusable unknown wrapper or an action owner cannot lend its child editor to an outer composite");
            Require(NativeCompositeEditorLayout.CanTraverse(false, false, false, false) &&
                    NativeCompositeEditorLayout.CanTraverse(true, true, false, false),
                    "An explicit non-control wrapper or passive layout can expose the original editor");
            var req = new Request(CancellationToken.None, 5000);
            var ancestors = new Queue<NativeCharacterAncestor>(new[] {
                new NativeCharacterAncestor { Identity = "action owner", Within = true },
                new NativeCharacterAncestor { Identity = "window", Within = true, Root = true }
            });
            Require(!NativeCharacterAncestry.Clear(() => ancestors.Dequeue(), req),
                    "A native Edit under an independent action owner is not a standalone character-message target");
            NativeKeyboardStateChecks.Validate(new NativeInputContract {
                Role = "ControlType.Edit", Text = true, Target = Wire.Obj("node", "original")
            }, new NativeKeyboardState { Role = "ControlType.Custom", Enabled = true, TextWritable = true });
            var shell = (IntPtr)10;
            var popup = (IntPtr)20;
            Require(NativeStartMenu.OwnsNewPopup(shell, popup, shell, popup, true),
                    "A newly visible launcher still needs the shell's own active popup");
            Require(!NativeStartMenu.OwnsNewPopup(shell, popup, (IntPtr)30, popup, true) &&
                    !NativeStartMenu.OwnsNewPopup(shell, popup, shell, (IntPtr)30, true) &&
                    !NativeStartMenu.OwnsNewPopup(shell, popup, shell, popup, null),
                    "Another foreground or unknown launcher state cannot receive Escape");
            CheckPasteEvidence();
            WindowKeyboardTests.Run();
            DirectedInputTests.Run();
            VirtualKeyboardTests.Run();
            WindowPasteTests.Run();
            ReadSubscriptions();
            CheckPrimaryClick("ControlType.Button", new[] { "Invoke.Invoke" }, "Invoke.Invoke", "elementClick");
            PartialActionEvidence();
            PartialExpansion(null);
            PartialExpansion("expanded");
            PartialExpansion("lost");
            ExpandedComboClick();
            IndependentClickActions("ControlType.Button", "Invoke.Invoke", true);
            IndependentClickActions("ControlType.CheckBox", "Toggle.Toggle", null);
            IndependentClickActions("ControlType.Button", "Invoke.Invoke", false);
            CheckPrimaryClick("ControlType.ListItem", new[] { "Invoke.Invoke" }, null, null);
            CheckPrimaryClick("ControlType.Button", new[] { "Invoke.Invoke", "Toggle.Toggle" }, null, null);
            CheckPrimaryClick("ControlType.Button", new[] { "Invoke.Invoke", "Toggle.Toggle" }, null, null, true);
            CheckPrimaryClick("ControlType.Button", new[] { "Invoke.Invoke" }, "Invoke.Invoke", "elementClick", true);
            CheckIndependentClick(false);
            CheckIndependentClick(true);
            CheckDirectedIndependentClick(false);
            CheckDirectedIndependentClick(true);
            CheckDismissedSubmenu(false);
            CheckDismissedSubmenu(true);
            CheckedAddress();
            CheckInheritedEditor(true);
            CheckInheritedEditor(false);
            foreach (bool otherControl in new[] { true, false })
            {
                CheckLastObjectRoute("click", otherControl);
                CheckLastObjectRoute("scroll", otherControl);
            }
            foreach (var edit in new[] { "insert", "replace" })
                CheckIndependentEdit(edit, new Failure("observation_unavailable", "direct keyboard not available"), true);
            foreach (var fault in new Exception[] {
                new Failure("unsupported_operation", "optional method missing"),
                new Failure("permission_required", "one provider denied access"),
                new Failure("blocked_by_modal", "one route reports a modal owner"),
                new COMException("property denied", unchecked((int)0x80070005)),
                new COMException("no clickable point", unchecked((int)0x80040202)),
                new COMException("provider timeout", unchecked((int)0x80131505)),
                new COMException("provider busy", unchecked((int)0x8001010a)),
                new TimeoutException("provider query timed out within the caller's remaining budget")
            })
            {
                CheckIndependentClick(false, fault);
                CheckDirectedIndependentClick(false, fault);
                CheckIndependentEdit("replace", fault);
                CheckIndependentEdit("insert", fault);
            }
            CheckPrimaryClick("ControlType.CheckBox", new[] { "Toggle.Toggle" }, "Toggle.Toggle", "elementClick", true);
            CheckClickContinuation(true, 3);
            CheckClickContinuation(true, 3, throwAfterAction: true);
            CheckClickContinuation(false, 0);
            CheckClickContinuation(false, 1);
            CheckClickContinuation(false, 2);
            foreach (var code in new[] { "observation_incomplete", "observation_unavailable",
                                         "unsupported_operation", "permission_required", "blocked_by_modal",
                                         "execution_failed", "execution_unknown" })
            {
                CheckClickContinuation(false, 0, code: code);
                CheckWheelAfterPatternWithdrawal(code: code);
            }
            CheckCapturedClickOptions();
            foreach (string kind in new[] { "scroll", "drag", "focus", "replace", "insert", "key" }) CheckForeground(kind);
            CheckForeground("replace", true);
            CheckShowWindow(true, false);
            CheckShowWindow(false, false);
            CheckShowWindow(false, true);
            CheckGlobalWindowClick(3, "dispatched");
            CheckGlobalWindowClick(2, "partial");
            CheckPrimaryClick("ControlType.CheckBox", new[] { "Toggle.Toggle", "Invoke.Invoke", NativeClickAction.LegacyDefault },
                              NativeClickAction.LegacyDefault, "elementClick", true, "Toggle.Toggle");
            CheckPrimaryClick("ControlType.Button", new[] { "Invoke.Invoke", NativeClickAction.LegacyDefault },
                              NativeClickAction.LegacyDefault, "elementClick", true, "Invoke.Invoke");
            CheckPrimaryClick("ControlType.Button", new[] { "Invoke.Invoke", "Toggle.Toggle", NativeClickAction.LegacyDefault },
                              null, null, true);
            CheckPrimaryClick("ControlType.MenuItem", new[] { "LegacyIAccessible.OpenSubmenu" },
                              "LegacyIAccessible.OpenSubmenu", "elementClick", true);
            CheckPrimaryClick("ControlType.MenuItem", new[] { "LegacyIAccessible.DoDefaultAction" },
                              "LegacyIAccessible.DoDefaultAction", "elementClick", true);
            foreach (var candidate in new[] { "LegacyIAccessible.OpenSubmenu", "LegacyIAccessible.DoDefaultAction", "Invoke.Invoke" })
            {
                var target = Wire.Obj("node", "original", "surface", "window", "capture", null);
                var op = new NativeWriteOperation(target, Wire.Obj("kind", "openMenu", "parameters", Wire.Obj()),
                                                  actionIntentOffers: true);
                var provider = new Popup { Role = "ControlType.MenuItem", Actions = new[] { candidate } };
                var facts = Wire.Object(new NativeExecution(provider).Inspect(op, target, new string[0],
                                        new Request(CancellationToken.None, 5000)));
                var items = Wire.Array(facts["primitives"]).Select(Wire.Object).ToArray();
                Require(candidate.EndsWith(".OpenSubmenu")
                            ? items.Length == 1 && (string)items[0]["satisfiesIntent"] == "openMenu"
                            : items.Length == 0, "Opening a submenu must never invoke a leaf command");
            }
            Require(typeof(INativeKeyboardProvider).GetMethod("Send") == null &&
                    typeof(INativeGlobalKeyboardAuthority).GetMethod("Send") != null,
                    "Only the explicit desktop keyboard owns the SendInput port");
            foreach (string kind in new[] { "openMenu", "click" })
                foreach (string action in new[] { NativeClickAction.ShowMenu, NativeClickAction.SelectMenu })
                    foreach (bool negotiated in new[] { true, false }) CheckDirectedMenu(kind, action, negotiated);
            CheckClickAfterMenu(false, false);
            CheckClickAfterMenu(false, true);
            CheckClickAfterMenu(true, false);
            CheckMenuNegotiation(true);
            CheckIndependentSubmenuActions(null);
            CheckIndependentSubmenuActions("ControlType.MenuItem");
            CheckVisibleSubmenu(true, true);
            CheckVisibleSubmenu(false, true);
            CheckVisibleSubmenu(true, false);
            CheckMenuNegotiation(false);
            CheckKeyPreparation(false, false, true, null);
            CheckKeyPreparation(true, false, true, "background");
            CheckKeyPreparation(true, true, true, "background");
            CheckKeyPreparation(false, false, false, null);
            CheckRawPointer("click", 3, "dispatched");
            CheckRawPointer("click", 2, "partial");
            CheckRawPointer("click", 0, "notDispatched");
            CheckRawPointer("click", 3, "notDispatched", false);
            CheckRawPointer("scroll", 2, "dispatched");
            CheckWheelRequest(.125, "right", new[] { 45 });
            CheckWheelRequest(.000001, "left", new[] { -1 });
            CheckWheelRequest(101.25, "down", Enumerable.Repeat(-360, 101).Concat(new[] { -90 }).ToArray());
            CheckCoordinateWheel();
            CheckAddressedObject(null);
            CheckAddressedObject(false);
            CheckRecreatedPeer();
            CheckImageViewport("pattern");
            CheckImageViewport("optional");
            CheckImageViewport("changed-pattern");
            CheckImageViewport("changed-wheel");
            CheckRawPointer("drag", 3, "dispatched");
            CheckRawPointer("drag", 3, "partial", throwOn: 2);
            CheckPrimaryClick("ControlType.ListItem", new[] { "Invoke.Invoke" }, null, null);
            CheckPrimaryClick("ControlType.ListItem", new[] { "Invoke.Invoke", "SelectionItem.Select" },
                              "SelectionItem.Select", "elementClick");
            CheckPopup("left", null, false);
            CheckPopup("left", null, true);
            CheckPopup("left", "input_unavailable", false);
            CheckPopup("left", "observation_incomplete", false);
            CheckPopup("left", "permission_required", false);
            CheckPopup("right", null, false);
            CheckPopup("left", null, false, "ControlType.Button");
            CheckPopup("left", null, true, "ControlType.Button");
            CheckPopup("left", "observation_incomplete", false, "ControlType.Button");
            CheckPopup("right", null, false, "ControlType.Button");
            CheckLazyAccelerator(true);
            CheckLazyAccelerator(false);
            CheckMenuProbeFailure(new COMException("provider timed out", unchecked((int)0x80131505)), false);
            CheckMenuProbeFailure(new System.Windows.Automation.ElementNotAvailableException(), true);
            CheckMenuProbeFailure(new COMException("gone", unchecked((int)0x80040201)), true);
            CheckMenuProbeFailure(new TimeoutException(), false);
            CheckMenuProbeFailure(new Failure("observation_unavailable", "menu query failed"), true);
            CheckMenuRecoveryStops();
            CheckElementWheel(true, true);
            CheckElementWheel(true, false);
            CheckElementWheel(true, true, failMessage: 1);
            CheckElementWheel(true, true, missingViewportIdentity: true);
            CheckElementWheel(true, true, failMessage: 2);
            CheckElementWheel(false, true);
            CheckWheelAfterPatternWithdrawal();
            CheckWheelAfterPatternWithdrawal(missing: true);
            CheckWheelAfterPatternWithdrawal(missing: true, code: "permission_required");
            CheckScrollChangedViewport();
            CheckScroll(2, "partial", "1 page");
            CheckScroll(1, "unknown", "unconfirmed");
            NativeObjectChecks.CheckState(new NativeObjectState {
                Role = "ControlType.Custom", Enabled = true, ActionsComplete = true, Actions = new[] { "Invoke.Invoke" }
            }, new NativeInputContract { Role = "ControlType.Button", Unit = "native_action", Action = "Invoke.Invoke" });
            CheckReplace("original", false, 0, "notDispatched", "confirmed");
            CheckReplace("new", false, 1, "dispatched", "confirmed");
            CheckReplace("new", true, 1, "dispatched", "unavailable");
            foreach (var edit in new[] { "insert", "replace" })
            {
                CheckIndependentEdit(edit, new Failure("observation_unavailable", "keyboard queue unreadable"));
                CheckIndependentEdit(edit, new Failure("unsupported_operation", "keyboard provider lacks a method"));
                CheckIndependentEdit(edit, new System.Runtime.InteropServices.COMException("probe", unchecked((int)0x80004005)));
            }
            var foreground = new NativePointerState { PhysicalReady = true, ForegroundReady = true };
            foreach (bool hasAction in new[] { true, false })
            {
                var sibling = NativeElementHit.Observe("original", "original", () => "overlay", value => value,
                    value => value == "window" ? null : "window", value => true,
                    value => NativeElementHit.IndependentControl("ControlType.Custom", () => hasAction), () => {});
                Require(NativePointerClickAdmission.ElementReady(foreground, sibling) == !hasAction,
                        "An actionable custom sibling cannot lend its hit to the original; a passive branch remains inconclusive");
            }
            Require(!NativePointerClickAdmission.ElementReady(foreground, new NativeElementHit(NativeElementHitKind.OtherControl)),
                    "A foreground HWND shared by two controls cannot resolve a conflicting hit");
            Require(NativePointerClickAdmission.ElementReady(foreground, new NativeElementHit(NativeElementHitKind.Target)),
                    "The selected control remains clickable");
            var popupHit = new NativeElementHit(NativeElementHitKind.OtherControl) { DistinctTargetWindow = (IntPtr)7 };
            foreground.Recipient = (IntPtr)7;
            Require(NativePointerClickAdmission.ElementReady(foreground, popupHit),
                    "The physically addressed popup has its own distinct HWND");
            foreground.Recipient = (IntPtr)8;
            Require(!NativePointerClickAdmission.ElementReady(foreground, popupHit),
                    "Capture moved to another recipient");
            var coarse = new NativeElementHit(NativeElementHitKind.Ancestor);
            Require(!NativePointerClickAdmission.ElementReady(foreground, coarse,
                        NativePointerClickAdmission.RequiresVisibleHit(null)) &&
                    NativePointerClickAdmission.ElementReady(foreground, new NativeElementHit(NativeElementHitKind.Target),
                        NativePointerClickAdmission.RequiresVisibleHit(null)),
                    "Unknown visibility needs a confirmed live element hit before physical input");
            Require(NativePointerClickAdmission.ElementReady(foreground, coarse),
                    "An ordinary provider may identify only an ancestor");
            var original = new NativePointerPoint(10, 10);
            var alternative = new NativePointerPoint(14, 10);
            var choice = NativeElementHit.SelectPoint(original, new[] { alternative }, point =>
                new NativeElementHit(point.X == 14 ? NativeElementHitKind.Descendant : NativeElementHitKind.OtherControl),
                () => true);
            Require(choice.Point.X == 14 && choice.RequiresConfirmed &&
                    !NativePointerClickAdmission.ElementReady(foreground, coarse, choice.RequiresConfirmed),
                    "An exposed part must continue to hit the original after preparation");
            Func<NativePointerPoint, NativeElementHit> labelAtCenter = point =>
                new NativeElementHit(point.X == original.X ? NativeElementHitKind.Descendant : NativeElementHitKind.Target);
            var clickPoint = NativeElementHit.SelectPoint(original, new[] { alternative }, labelAtCenter, () => true);
            var wheelPoint = NativeElementHit.SelectPoint(original, new[] { alternative }, labelAtCenter,
                                                         () => true, exactTarget: true);
            Require(clickPoint.Point.X == original.X && wheelPoint.Point.X == alternative.X &&
                    wheelPoint.Hit.Kind == NativeElementHitKind.Target,
                    "A passive label at the center qualifies for click; wheel must find an exact point on its owner");
            var onlyChildren = NativeElementHit.SelectPoint(original, new[] { alternative },
                point => new NativeElementHit(NativeElementHitKind.Descendant), () => true, exactTarget: true);
            Require(onlyChildren.RequiresConfirmed && onlyChildren.Hit.Kind != NativeElementHitKind.Target,
                    "No exact wheel hit may be inferred from the geometry of another child");
            var provided = new NativePointerPoint(2, 2);
            var areas = new[] { new NativeCaptureGeometry(0, 0, 100, 100, 1), new NativeCaptureGeometry(100, 0, 100, 100, 1) };
            var twoDisplays = NativeElementHit.SelectPoint(provided, NativeElementHit.Alternatives(provided, areas),
                point => new NativeElementHit(point.X >= 100 ? NativeElementHitKind.Target : NativeElementHitKind.OtherControl),
                () => true);
            Require(twoDisplays.Hit.Confirmed && twoDisplays.Point.X >= 100,
                    "A covered first display must not consume the entire point budget before testing the other visible part");
            var unresolved = NativeElementHit.SelectPoint(original, new NativePointerPoint[0],
                point => new NativeElementHit(NativeElementHitKind.OtherControl), () => true);
            Require(unresolved.RequiresConfirmed &&
                    !NativePointerClickAdmission.ElementReady(foreground, coarse, unresolved.RequiresConfirmed),
                    "An inconclusive reread cannot erase an observed conflicting receiver");
            foreground.ForegroundReady = false;
            foreground.NaturalActivation = true;
            Require(NativePointerClickAdmission.ElementReady(foreground, choice.Hit) &&
                    !NativePointerClickAdmission.ElementReady(foreground, coarse),
                    "An inactive window can receive the scoped click only at a confirmed target");
        }
    }
}
