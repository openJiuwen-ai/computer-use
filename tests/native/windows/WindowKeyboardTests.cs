// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;

namespace ComputerUse.Windows
{
    internal sealed class WindowKeyboardTests : INativeWindowKeyboardReceiver, INativeWindowKeyboardProvider,
        INativeWindowShortcut, INativeWindowTextContinuation, INativeWindowActivation, INativeWindowRangeReplacement,
        INativeWindowKeyboardPair, INativeWindowCommands, INativeAddressedKeyboardProvider, INativeWindowPasteReceiver,
        INativeWindowUnicodeText
    {
        readonly List<uint> messages = new List<uint>();
        readonly List<int> values = new List<int>();
        NativeWindowKey reserved;
        public bool WindowOnly { get; private set; }
        public bool EditPaste { get; private set; }
        bool acceptsUnicode, probeUnavailable;
        bool appMessageLoopKey;
        int unicodeQueries;
        public bool AcceptsUnicodeText(Request request)
        {
            unicodeQueries++;
            if (probeUnavailable) throw new InputProbeUnavailable();
            return acceptsUnicode;
        }
        bool missingAccelerator, disappearingAccelerator, missingEditorCommand, failedInvoke;
        public Func<Request, Action> Command(Dictionary<string, object> target, string[] within, string chord, Request request)
        {
            if (failedInvoke)
                return _ => () => { throw new Failure("input_unavailable", "the command may already have run"); };
            if (disappearingAccelerator)
                return _ => { throw new Failure("input_unavailable", "the optional menu closed"); };
            if (missingAccelerator) throw new Failure("input_unavailable", "no accessible accelerator");
            return null;
        }
        public int KeyData(ushort code) { return 1 | 0x31 << 16; }
        bool rejectReservation, takeoverOnReserve, failReturn;
        public void Reserve(NativeWindowKey key, Request r)
        {
            if (rejectReservation)
            {
                changedOwner = takeoverOnReserve;
                throw new Failure("input_unavailable", "reservation failed");
            }
            reserved = key;
        }
        int tabPreparations, focusReturns;
        bool navigationField, synchronousNavigation;
        public Action PrepareTabNavigation(NativeWindowKey key, Request r, KeyboardPreparation trace)
        {
            Check(reserved == null && messages.Count == 0);
            tabPreparations++;
            if (!navigationField) return null;
            trace.Enter("LegacyIAccessible.Select");
            trace.Acknowledge();
            return () => {
                focusReturns++;
                if (rejectReservation) Check(messages.Count == 0);
                else Check(messages.SequenceEqual(new uint[] { 0x100, 0x101 }));
                trace.Enter("LegacyIAccessible.Select", cleanup: true);
                if (failReturn) throw new Failure("execution_unknown", "focus return failed");
                trace.Acknowledge();
            };
        }
        bool rejectQueue;
        int directFallbacks;
        public NativeWindowKey DirectAfterQueueRejection(NativeWindowKey key, Request r)
        {
            Check(key == reserved && key.Queued && key.Code == 13 && messages.Count == 0);
            directFallbacks++;
            return new NativeWindowKey { Code = key.Code, Data = key.Data, Characters = "\r" };
        }
        uint failOn;
        bool available = true;
        bool fullSelection = true, rich, transfer, selectionCommands;
        int[] progress;
        int revokeAfter = -1;
        int handoffDuringChecks = -1;
        bool changedOwner;
        int probeAfter = -1;
        bool silent;
        CancellationTokenSource cancel;
        KeyboardSession session;
        int changeDocumentAfter = -1;
        int switchDuringValidation = -1;
        bool switched;
        bool inspected;
        bool slowFirstUnit;
        internal static void Run()
        {
            var fixedWindow = Wire.Obj("node", null, "surface", "original", "capture", null);
            var onlyAddress = new WindowKeyboardTests { failedInvoke = true, WindowOnly = true };
            var keyOp = new NativeWriteOperation(fixedWindow,
                Wire.Obj("kind", "key", "parameters", Wire.Obj("key", "ctrl+n")),
                intentEvidence: true) { DispatchEvidence = true };
            var minimum = new Request(CancellationToken.None, 1000) { MinimumInput = true };
            var shared = Wire.Obj("node", "field", "surface", "original", "capture", null);
            var sharedOperation = new NativeWriteOperation(shared, keyOp.Intent, intentEvidence: true)
                { DispatchEvidence = true };
            var sharedFacts = Wire.Object(NativeWindowKeyboard.Inspect(new WindowKeyboardTests { MissingEditor = true },
                sharedOperation, shared, new string[0], minimum));
            Check(Equals(sharedFacts["addressIssue"], "sharedReceiver") && !Wire.Array(sharedFacts["primitives"]).Any());
            var lastFacts = Wire.Object(NativeWindowKeyboard.Inspect(onlyAddress, keyOp, fixedWindow,
                                                                     new string[0], minimum));
            var lastContract = keyOp.Contracts.Values.Single();
            Check(lastContract.WindowCommand == null && lastContract.WindowKeyboard == onlyAddress &&
                  Equals(Wire.Object(Wire.Array(lastFacts["primitives"]).Single())["mechanismFamily"], "windowMessages"));
            NativeWindowKeyboard.Execute(keyOp, lastContract, minimum, Wire.Obj(), new List<string>());
            onlyAddress.Expect(0x100, 0x101);
            foreach (bool details in new[] { true, false })
            foreach (bool frame in new[] { true, false })
            foreach (bool edit in new[] { true, false })
            {
                var recipient = new WindowKeyboardTests { WindowOnly = frame, EditPaste = edit };
                var pasteOp = new NativeWriteOperation(fixedWindow,
                    Wire.Obj("kind", "paste", "parameters", Wire.Obj("text", "sample")))
                    { DispatchEvidence = details };
                Check(pasteOp.DirectedInput && !pasteOp.VirtualKeyboard);
                var facts = Wire.Object(NativeWindowKeyboard.Inspect(recipient, pasteOp, fixedWindow,
                    new string[0], new Request(CancellationToken.None, 2000)));
                var methods = Wire.Array(facts["primitives"]).Select(Wire.Object)
                    .Select(candidate => Wire.Str(candidate, "mechanismFamily")).ToArray();
                Check(methods.SequenceEqual(edit ? new[] { "windowMessages", "pasteKey" }
                                                  : new[] { "pasteKey", "windowMessages" }));
            }
            UnboundChords();
            var rejected = new WindowKeyboardTests { rejectQueue = true };
            var retried = rejected.Dispatch("key", "Return", true);
            rejected.Expect(0x100, 0x102, 0x101);
            Check(rejected.directFallbacks == 1 && !rejected.reserved.Queued);
            AssertProgress(retried, "keyEvent", 3, 3, false, null);
            var uncertainQueue = new WindowKeyboardTests { failOn = 0x100 };
            uncertainQueue.Dispatch("key", "Return", true);
            uncertainQueue.Expect(0x100, 0x101);
            Check(uncertainQueue.directFallbacks == 0 && uncertainQueue.reserved.Queued);
            ActivationLifetime();
            RangeReplacement();
            var probe = new WindowKeyboardTests();
            probe.LocalReceiver();
            ReinspectDocument();
            SharedDocument();
            ColdDocument();
            LateHandoff();
            probe.Dispatch("replace", "A\U0001F600");
            probe.Expect(0xb1, 0x102, 0x102, 0x102);
            Check(probe.values.SequenceEqual(new[] { 0, 65, 0xd83d, 0xde00 }));
            NativeText.Validate("甲\r乙\U0001F600");
            probe.Dispatch("insert", "甲\r乙\U0001F600");
            probe.Expect(0x102, 0x102, 0x102, 0x102, 0x102);
            Check(probe.values.SequenceEqual(new[] { 0x7532, 13, 0x4e59, 0xd83d, 0xde00 }));
            var lineProbe = new WindowKeyboardTests { acceptsUnicode = true };
            lineProbe.Dispatch("insert", "sentence");
            Check(lineProbe.unicodeQueries == 0);
            var lines = lineProbe.Dispatch("insert", "A\r中\r\U0001F600");
            lineProbe.Expect(0x102, 0x109, 0x102, 0x109, 0x102, 0x102);
            AssertProgress(lines, "utf16", 6, 6, false, null);
            Check(lineProbe.unicodeQueries == 1 && lineProbe.values.SequenceEqual(new[] { 65, 13, 0x4e2d, 13, 0xd83d, 0xde00 }));
            lineProbe.probeUnavailable = true;
            lineProbe.Dispatch("insert", "\r");
            lineProbe.Expect(0x102);
            Check(lineProbe.unicodeQueries == 2);
            probe.Dispatch("replace", "");
            probe.Expect(0xb1, 0x303);
            probe.fullSelection = false;
            probe.Dispatch("replace", "other");
            probe.Expect(0xb1, 0x100, 0x101, 0x102, 0x102, 0x102, 0x102, 0x102);
            probe.fullSelection = true;
            probe.Dispatch("key", "BackSpace");
            probe.Expect(0x100, 0x102, 0x101);
            probe.Dispatch("key", "ctrl+a");
            probe.Expect(0x102);
            Check(probe.values.Single() == 1);
            probe.Dispatch("key", "ctrl+z");
            probe.Expect(0x102);
            Check(probe.values.Single() == 26);
            probe.rich = true;
            probe.Dispatch("key", "ctrl+z");
            probe.Expect(0x304);
            probe.Dispatch("key", "ctrl+y");
            probe.Expect(0x454);
            probe.rich = false;
            probe.selectionCommands = true;
            // An exact editor can consume character navigation even when
            // it has no active queue. Plain movement must not extend.
            var move = probe.Dispatch("key", "Left");
            AssertProgress(move, "command", 1, 1, false, null);
            probe.Expect(2304);
            probe.Dispatch("key", "Right");
            probe.Expect(2306);
            // Home/End need the same neutral modifiers as Left/Right,
            // without inventing a host-specific scalar edit command.
            foreach (string name in new[] { "Home", "End" })
            {
                var edge = EditorChord.From(NativeKeys.Chord(name));
                Check(edge != null && edge.Plain && ScintillaInput.Resolve(edge, _ => 0u) == null);
            }
            foreach (string name in new[] { "Up", "Down", "Page_Up", "Page_Down" })
            {
                var plain = EditorChord.From(NativeKeys.Chord(name));
                Check(plain != null && plain.Plain && plain.Navigation);
                var extend = EditorChord.From(NativeKeys.Chord("shift+" + name));
                Check(extend != null && extend.Modifiers == 1);
                Check(ScintillaInput.Resolve(extend, _ => 0u) == null);
            }
            Check(EditorChord.From(NativeKeys.Chord("Tab")) == null);
            var directed = probe.Dispatch("key", "shift+Left");
            AssertProgress(directed, "command", 1, 1, false, null);
            probe.Expect(2305);
            probe.Dispatch("key", "ctrl+shift+Home");
            probe.Expect(2317);
            // Stock hosts bind this chord both to word-end and to the
            // following word start. The editor class cannot disambiguate.
            Check(ScintillaInput.Resolve(EditorChord.From(NativeKeys.Chord("shift+ctrl+Right")),
                                         m => m == 2570 ? 1u : 0u) == null);
            probe.Dispatch("key", "ctrl+Right");
            probe.Expect(2310);
            probe.Dispatch("key", "shift+ctrl+Left");
            probe.Expect(2309);
            Check(ScintillaInput.Resolve(EditorChord.From(NativeKeys.Chord("alt+Tab")), _ => 1u) == null);
            Check(ScintillaInput.Resolve(EditorChord.From(NativeKeys.Chord("ctrl+a")), _ => 0u) == null);
            Check(ScintillaInput.Resolve(EditorChord.From(NativeKeys.Chord("ctrl+a")), _ => 2u) == null);
            Check(ScintillaInput.Resolve(EditorChord.From(NativeKeys.Chord("ctrl+z")), m => m == 2570 ? 1u : 0u) == null);
            Check(ScintillaInput.Resolve(EditorChord.From(NativeKeys.Chord("ctrl+alt+Right")), _ => 1u) == null);
            foreach (var action in new[] { "ctrl+a", "ctrl+z", "ctrl+y", "ctrl+v" })
            {
                var doc = EditorChord.From(NativeKeys.Chord(action));
                Check(doc.Modifiers == 2);
            }
            foreach (var text in new[] { "shift+space", "shift+x", "shift+1", "shift+/" })
            {
                var chord = EditorChord.From(NativeKeys.Chord(text));
                Check(chord != null && !chord.Navigation && chord.Modifiers == 1);
                Check(chord.Printable && ScintillaInput.Resolve(chord, _ => 0u) == null);
            }
            Check(NativeKeys.Accelerator("ctrl+n") == "Ctrl+N");
            Check(NativeKeys.Accelerator("shift+ctrl+p") == "Ctrl+Shift+P");
            Check(NativeKeys.Accelerator("ctrl+alt+F1") == "Ctrl+Alt+F1");
            Check(NativeKeys.Accelerator("Left") == null);
            Check(NativeKeys.Accelerator("shift+ctrl+k", realizeMenu: true) == "Ctrl+Shift+K");
            Check(NativeKeys.Accelerator("ctrl+alt+F8", realizeMenu: true) == "Ctrl+Alt+F8");
            foreach (var chord in new[] { "shift+a", "ctrl+Left", "ctrl+Tab", "alt+Tab", "super+s" })
            {
                Check(NativeKeys.Accelerator(chord) != null);
                Check(NativeKeys.Accelerator(chord, realizeMenu: true) == null);
            }
            Check(NativeKeys.Chord("ctrl")[0].Code == 17 && NativeKeys.Chord("F24")[0].Code == 135 &&
                NativeKeys.Chord("Insert")[0].Code == 45);
            var borrowedControl = DesktopKeyBatch.Owned(NativeKeys.Chord("ctrl+shift+n"), code => code == 17);
            Check(borrowedControl.Select(e => (int)e.Code).SequenceEqual(new[] { 16, 78, 78, 16 }));
            Check(borrowedControl.Select(e => e.Up).SequenceEqual(new[] { false, false, true, true }));
            Check(DesktopKeyBatch.Owned(NativeKeys.Chord("ctrl+v"), code => code == 1).Length == 4);
            foreach (int conflict in new[] { 18, 78, 91 })
            {
                bool blocked = false;
                try { DesktopKeyBatch.Owned(NativeKeys.Chord("ctrl+n"), code => code == conflict); }
                catch (Failure e) { blocked = e.Code == "input_unavailable"; }
                Check(blocked);
            }
            var fallback = new DirectedModifiers(QueueModifiers.Control | QueueModifiers.Shift | QueueModifiers.Alt);
            var edges = new List<int>();
            fallback.Press(k => false, k => edges.Add(k));
            try { fallback.Release(k => { edges.Add(-k); if (k == 18) throw new TimeoutException(); }); }
            catch (TimeoutException) { }
            fallback.Release(k => edges.Add(-k));
            Check(edges.SequenceEqual(new[] { 17, 16, 18, -18, -16, -17 }));
            var projected = new DirectedModifiers(QueueModifiers.Control | QueueModifiers.Super);
            edges.Clear();
            projected.Press(k => k == 17, k => edges.Add(k));
            projected.Release(k => edges.Add(-k));
            Check(edges.SequenceEqual(new[] { 91, -91 }));
            // Association can copy generic and left/right modifier bits
            // from the covering thread. Preserve every toggle, CapsLock,
            // the mouse, unrelated keys and the primary key.
            for (int mask = 0; mask <= 15; mask++)
            {
                var table = Enumerable.Repeat((byte)0x81, 256).ToArray();
                Check(QueueModifiers.Project(table, mask));
                Check(!QueueModifiers.Project(table, mask));
                for (int code = 0; code < table.Length; code++)
                {
                    // A chord without a side uses the left key. A receiver
                    // querying both sides must see the same modifier.
                    bool down = code == 16 || code == 160 ? (mask & 1) != 0 :
                                code == 17 || code == 162 ? (mask & 2) != 0 :
                                code == 18 || code == 164 ? (mask & 4) != 0 :
                                code == 91 ? (mask & 8) != 0 :
                                code != 92 && code != 161 && code != 163 && code != 165;
                    Check(table[code] == (down ? 0x81 : 1));
                }
                QueueModifiers.Release(table, mask, key => key == 91 || key == 18);
                Check(table[91] == ((mask & 8) != 0 ? 0x81 : 1) && table[18] == ((mask & 4) != 0 ? 0x81 : 1));
                QueueModifiers.Release(table, mask, null);
                foreach (var code in new[] { 16, 17, 18, 91, 160, 162, 164 }) Check(table[code] == 1);
                Check(table['N'] == 0x81 && table[20] == 0x81);
            }
            // The same editor HWND can switch buffers between inspection and
            // execution or between two characters of the original request.
            probe.changeDocumentAfter = 0;
            probe.Dispatch("key", "shift+Left");
            probe.Expect();
            probe.Dispatch("insert", "UV");
            probe.Expect();
            probe.changeDocumentAfter = 1;
            var switched = probe.Dispatch("insert", "UV");
            probe.Expect(0x102);
            AssertProgress(switched, "utf16", 2, 1, false, "recipientChanged");
            probe.changeDocumentAfter = 2;
            var sameEditor = probe.Dispatch("insert", "UV");
            AssertProgress(sameEditor, "utf16", 2, 2, false, null);
            probe.changeDocumentAfter = -1;
            // The native window and process checks can outlive the document
            // originally bound to the view. Model a switch *inside* Send,
            // before it can commit the first edit or the following unit.
            probe.switchDuringValidation = 0;
            probe.Dispatch("key", "shift+Left");
            if (probe.values.Count != 0) throw new Exception("the command reached the next document");
            probe.switchDuringValidation = 1;
            var late = probe.Dispatch("insert", "UV");
            if (probe.values.Count != 1) throw new Exception("a character crossed the document boundary");
            AssertProgress(late, "utf16", 2, 1, false, "recipientChanged");
            probe.switchDuringValidation = -1;
            probe.selectionCommands = false;
            probe.transfer = true;
            var partial = probe.Dispatch("insert", "#X");
            probe.Expect(0x102);
            Check(probe.values.Single() == '#' && Equals(partial["dispatch"], "partial"));
            AssertProgress(partial, "utf16", 2, 1, false, "recipientChanged");
            // A queued editor can transfer focus while processing the
            // starter of a combining sequence. That transfer still wins.
            probe.available = true;
            var combining = probe.Dispatch("insert", "#\u0301X");
            probe.Expect(0x102);
            AssertProgress(combining, "utf16", 3, 1, false, "recipientChanged");
            probe.available = true;
            probe.transfer = false;
            probe.progress = new int[0];
            var unicode = probe.Dispatch("insert", "\U0001F600Y");
            AssertProgress(unicode, "utf16", 3, 3, false, null);
            probe.Expect(0x102, 0x102, 0x102);
            Check(probe.progress.SequenceEqual(new[] { 2, 3 }));
            Check(TextBoundary.Starts("ascii") == null);
            Check(TextBoundary.Starts("\r\nx").SequenceEqual(new[] { true, false, true }));
            Check(TextBoundary.Starts("\U0001f469\u200d\U0001f4bbZ").SequenceEqual(
                new[] { true, false, false, false, false, true }));
            Check(TextBoundary.Starts("a\u0301b").SequenceEqual(new[] { true, false, true }));
            probe.probeAfter = 2;
            var clustered = probe.Dispatch("insert", "\U0001f468\U0001f3fd\u200d\U0001f4bb");
            AssertProgress(clustered, "utf16", 7, 7, false, null);
            var delayed = probe.Dispatch("insert", "ABZ");
            AssertProgress(delayed, "utf16", 3, 2, false, "transport");
            probe.probeAfter = -1;
            probe.silent = true;
            var unobserved = probe.Dispatch("insert", "XYZ");
            probe.Expect(0x102, 0x102, 0x102);
            AssertProgress(unobserved, "utf16", 3, 3, false, null);
            probe.transfer = true;
            var silentSwitch = probe.Dispatch("insert", "XYZ");
            probe.Expect(0x102);
            AssertProgress(silentSwitch, "utf16", 3, 1, false, "recipientChanged");
            probe.available = true;
            probe.transfer = false;
            probe.silent = false;
            probe.revokeAfter = 1;
            var interrupted = probe.Dispatch("insert", "a\u0301B");
            probe.Expect(0x102, 0x102);
            AssertProgress(interrupted, "utf16", 3, 2, false, "userTakeover");
            // A ZWJ belongs to the preceding text element. It does not
            // make the next ordinary letter part of the same emoji.
            var joined = probe.Dispatch("insert", "a\u200db\u200dc");
            AssertProgress(joined, "utf16", 5, 2, false, "userTakeover");
            Check(probe.values.SequenceEqual(new[] { 97, 0x200d }));
            var flag = probe.Dispatch("insert", "\U0001f1e8\U0001f1f3Z");
            AssertProgress(flag, "utf16", 5, 4, false, "userTakeover");
            var composing = probe.Dispatch("insert", "\u1100\u1161\u11a8Z");
            AssertProgress(composing, "utf16", 4, 3, false, "userTakeover");
            // A single cluster need not have a finite natural yield within
            // the send budget. Let the current scalar finish in that case.
            probe.slowFirstUnit = true;
            var prolonged = probe.Dispatch("insert", "\U0001f600" + new string('\u0301', 500) + "Z");
            AssertProgress(prolonged, "utf16", 503, 2, false, "userTakeover");
            probe.slowFirstUnit = false;
            probe.revokeAfter = 0;
            var prevented = probe.Dispatch("insert", "Q");
            probe.Expect();
            AssertProgress(prevented, "utf16", 1, 0, false, "userTakeover");
            probe.revokeAfter = -1;
            // The first message is already accepted when the host
            // cancels. Finish just its text element, never start the next.
            foreach (var part in new[] { "A", "\r\n", "\U0001f600", "e\u0301", "\U0001f468\U0001f3fd\u200d\U0001f4bb" })
            {
                using (probe.cancel = new CancellationTokenSource())
                {
                    var cut = probe.Dispatch("insert", part + "Z");
                    Check(probe.values.SequenceEqual(part.Select(c => (int)c)));
                    AssertProgress(cut, "utf16", part.Length + 1, part.Length, false, "cancelled");
                }
            }
            probe.cancel = null;
            probe.Dispatch("key", "alt+Tab");
            probe.Expect(0x104, 0x105);
            // Return can commit and detach the local editor before KEYUP.
            // The release still belongs to the same live window, not to
            // its successor or to the post-commit logical focus.
            var commit = probe.Dispatch("key", "Return");
            probe.Expect(0x100, 0x101);
            Check(Equals(commit["dispatch"], "dispatched") && !probe.available);
            probe.available = true;
            probe.failOn = 0x102;
            var error = probe.Dispatch("key", "BackSpace");
            probe.Expect(0x100, 0x102, 0x101);
            Check(Equals(error["dispatch"], "unknown"));
            AssertProgress(error, "keyEvent", 3, 1, true, "transport");
            probe.failOn = 0x101;
            var noRelease = probe.Dispatch("key", "Home");
            AssertProgress(noRelease, "keyEvent", 2, 1, true, "transport");
            Check(Wire.Array(Wire.Object(noRelease["inputProgress"])["held"]).Length == 1);
            probe.Expect(0x100, 0x101);
            probe.available = false;
            probe.Dispatch("insert", "x");
            probe.Expect();
        }

        static void AssertProgress(Dictionary<string, object> result, string unit, int plan, int accepted,
                                   bool pending, string reason)
        {
            var progress = Wire.Object(result["inputProgress"]);
            Check(Equals(progress["unit"], unit) && Equals(progress["planned"], plan) &&
                  Equals(progress["acceptedAtLeast"], accepted) && Equals(progress["confirmedAtLeast"], 0) &&
                  Equals(progress["moreMayHaveRun"], pending) && Equals(progress["stopReason"], reason));
        }

        static void LateHandoff()
        {
            // Recipient checks can precede the HWND lifetime and queue
            // queries. A switch during those queries must stop this unit.
            var probe = new WindowKeyboardTests { handoffDuringChecks = 1 };
            var prefix = probe.Dispatch("insert", "UV");
            if (probe.values.Count != 1)
                throw new Exception("directed text crossed a handoff during window validation");
            AssertProgress(prefix, "utf16", 2, 1, false, "userTakeover");
            probe.handoffDuringChecks = 0;
            var before = probe.Dispatch("replace", "Q");
            probe.Expect();
            AssertProgress(before, "utf16", 1, 0, false, "userTakeover");
            var key = probe.Dispatch("key", "Return");
            probe.Expect();
            AssertProgress(key, "keyEvent", 2, 0, false, "userTakeover");
            // A committed key down still needs its original key up.
            probe.handoffDuringChecks = 1;
            var cut = probe.Dispatch("key", "BackSpace");
            if (probe.messages.Contains(0x102))
                throw new Exception("a character reached the original edit after takeover during key down");
            probe.Expect(0x100, 0x101);
            Check(Equals(cut["dispatch"], "partial"));
            AssertProgress(cut, "keyEvent", 3, 1, false, "userTakeover");
            Check(Wire.Array(Wire.Object(cut["inputProgress"])["held"]).Length == 0);

            // Once the character was delivered, release still completes.
            probe.handoffDuringChecks = 2;
            var completed = probe.Dispatch("key", "BackSpace");
            probe.Expect(0x100, 0x102, 0x101);
            AssertProgress(completed, "keyEvent", 3, 3, false, null);
            probe.handoffDuringChecks = 1;
            var pair = probe.Dispatch("key", "Return");
            probe.Expect(0x100, 0x101);
            AssertProgress(pair, "keyEvent", 2, 2, false, null);
        }

        void LocalReceiver()
        {
            var scope = Wire.Obj("node", "edit", "surface", "window", "capture", null);
            var root = new Dictionary<string, object>(scope);
            root["node"] = null;
            var op = new NativeWriteOperation(root, Wire.Obj("kind", "key", "parameters", Wire.Obj("key", "ctrl+a")));
            var request = new Request(CancellationToken.None, 5000, true);
            var current = new Current();
            var owner = new NativeExecution(null, currentReceiver: current);
            op.DispatchEvidence = true;
            owner.InspectCurrentReceiver(op, scope, request);
            Check(op.CanInspectAddress);
            Check(op.ExactEditor);
            op.Bind(scope, new string[0]);
            owner.InspectCurrentReceiver(op, scope, request);
            var other = new Dictionary<string, object>(scope);
            other["node"] = "other";
            try { owner.InspectCurrentReceiver(op, other, request); Check(false); }
            catch (Failure error) { Check(error.Code == "invalid_request"); }
            current.Source = null;
            try { owner.InspectCurrentReceiver(op, scope, request); Check(false); }
            catch (Failure error) { Check(error.Code == "input_unavailable"); }
            current.Source = "nativeEditor";
            current.Node = "replacement";
            try { owner.InspectCurrentReceiver(op, scope, request); Check(false); }
            catch (Failure error) { Check(error.Code == "input_unavailable"); }
            current.Node = null;
            owner.InspectCurrentReceiver(op, scope, request);
            Check(!op.InputTerminated && !request.Effect);

            // The exact HWND and a current UIA observation can corroborate
            // the same peer. Incidental changes in evidence are not movement.
            var addressed = new NativeWriteOperation(root, op.Intent) { DispatchEvidence = true };
            current.Source = "nativeWindow";
            owner.InspectCurrentReceiver(addressed, scope, request);
            Check(!addressed.ExactEditor);
            addressed.Bind(scope, new string[0]);
            current.Source = null;
            owner.InspectCurrentReceiver(addressed, scope, request);
            current.Node = "sibling";
            try { owner.InspectCurrentReceiver(addressed, scope, request); Check(false); }
            catch (Failure error) { Check(error.Code == "input_unavailable"); }
        }

        sealed class Current : INativeCurrentReceiverProvider
        {
            internal string Source = "nativeEditor", Node;
            internal ulong? Document;
            public NativeCurrentReceiverEvidence Read(Dictionary<string, object> scope, Request request, bool addressed)
            { return new NativeCurrentReceiverEvidence("confirmed", Node ?? (string)scope["node"],
                                                       source: Source, editorDocument: Document); }
        }

        // A fresh offer for the same Element can create a new HWND receiver.
        // It must still address the document established by this operation.
        sealed class FreshEditor : INativeWindowKeyboardProvider
        {
            internal bool Changed;
            public INativeWindowKeyboardReceiver ResolveKeyboard(Dictionary<string, object> t, string[] w, string kind,
                                                                  KeyboardSession session, Request request)
            {
                return new WindowKeyboardTests { session = session, changeDocumentAfter = 0, inspected = Changed };
            }
        }

        static void ReinspectDocument()
        {
            var provider = new FreshEditor();
            var scope = Wire.Obj("node", "edit", "surface", "window", "capture", null);
            var intent = Wire.Obj("kind", "insert", "parameters", Wire.Obj("text", "U"));
            var request = new Request(CancellationToken.None, 5000, true);
            var op = new NativeWriteOperation(scope, intent);
            Action<NativeWriteOperation> inspect = operation => {
                operation.Bind(scope, new string[0]);
                operation.Contracts.Clear();
                NativeWindowKeyboard.Inspect(provider, operation, scope, new string[0], request);
            };
            inspect(op);
            inspect(op);
            Check(op.Contracts.Count == 1);
            provider.Changed = true;
            try { inspect(op); throw new Exception("a renewed offer adopted a different document"); }
            catch (Failure error) { Check(error.Code == "stale_target"); }
            Check(op.Contracts.Count == 0 && !request.Effect);
            var fresh = new NativeWriteOperation(scope, intent);
            inspect(fresh);
            Check(fresh.Contracts.Count == 1);

            var resolved = new NativeWriteOperation(scope, intent);
            var current = new Current { Document = 0x100000011UL };
            var evidence = resolved.Receiver(current, scope, request);
            Check(Wire.Object(evidence.WireValue()).Keys.OrderBy(x => x).SequenceEqual(
                new[] { "ancestors", "node", "source", "state" }));
            // A failed optional probe neither erases the known document nor
            // changes the exact control into an unknown UIA receiver.
            current.Document = null;
            resolved.Receiver(current, scope, request);
            try { inspect(resolved); throw new Exception("the first offer forgot the resolved document"); }
            catch (Failure error) { Check(error.Code == "stale_target"); }
            Check(resolved.Contracts.Count == 0 && !request.Effect);
            current.Document = 0x200000011UL;
            try { resolved.Receiver(current, scope, request); Check(false); }
            catch (Failure error) { Check(error.Code == "stale_target"); }
            var adjacent = new NativeWriteOperation(scope, intent);
            adjacent.Receiver(current, scope, request);
            inspect(adjacent);
            Check(adjacent.Contracts.Count == 1 && !request.Effect);
        }

        static void ColdDocument()
        {
            ulong document = 0x100000011UL, focus = 0, readOnly = 0;
            Func<uint, ulong> query = message => {
                switch (message)
                {
                    case 2570: return 1;
                    case 2423: return 0;
                    case 2140: return readOnly;
                    case 2357: return document;
                    case 2381: return focus;
                    default: throw new Exception("unexpected preparation probe");
                }
            };
            ulong original = ScintillaInput.InactiveDocument(null, query);
            Check(original == document && ScintillaInput.InactiveDocument("shift+Left", query) == document);
            Check(ScintillaInput.InactiveDocument("ctrl+n", query) == document);
            Check(ScintillaInput.InactiveDocument("ctrl+alt+Right", query) == document);
            readOnly = 1;
            Check(ScintillaInput.InactiveDocument(null, query) == 0);
            Check(ScintillaInput.InactiveDocument("shift+Left", query) == document);
            readOnly = 0;
            var session = new KeyboardSession();
            try { ScintillaInput.RequireRestored(original, query, session); Check(false); }
            catch (Failure failure) { Check(failure.Code == "input_unavailable"); }
            focus = 1;
            Check(ScintillaInput.InactiveDocument(null, query) == 0);
            ScintillaInput.RequireRestored(original, query, session);
            document = 0x200000011UL;
            try { ScintillaInput.RequireRestored(original, query, new KeyboardSession()); Check(false); }
            catch (Failure failure) { Check(failure.Code == "stale_target"); }
        }

        static void SharedDocument()
        {
            // A host can add tabs and reuse a single view. Only a real
            // document switch invalidates the original receiver.
            var target = Wire.Obj("node", "edit", "surface", "window", "capture", null);
            var request = new Request(CancellationToken.None, 5000, true);
            foreach (string node in new[] { "edit", null })
            foreach (string kind in new[] { "insert", "key" })
            {
                target["node"] = node;
                var parameters = kind == "insert" ? Wire.Obj("text", "UV") : Wire.Obj("key", "shift+Left");
                var intent = Wire.Obj("kind", kind, "parameters", parameters);
                var probe = new WindowKeyboardTests { selectionCommands = true, changeDocumentAfter = Int32.MaxValue };
                var op = new NativeWriteOperation(target, intent);
                var facts = Wire.Object(NativeWindowKeyboard.Inspect(probe, op, target, new string[0], request));
                Check(Wire.Array(facts["primitives"]).Length == 1 && !request.Effect);
                NativeWindowKeyboard.Execute(op, op.Contracts.Values.Single(), request, Wire.Obj(), new List<string>());
                Check(op.Dispatched && probe.messages.Count == (kind == "insert" ? 2 : 1));
                request = new Request(CancellationToken.None, 5000, true);
            }
        }

        string activation;
        int opened, closed;
        public bool RequiresActivation { get { return activation != null; } }
        public void Activate(NativeWindowKey key, Request request, Action<string> entering)
        {
            Check(inspected && opened == closed && (opened == 0 || !fullSelection));
            opened++;
            if (activation == "reserved") throw new Failure("input_unavailable", "recipient changed before preparation");
            if (activation != "reuse") entering("WM_ACTIVATE");
            if (activation == "order") entering("SetWindowPos");
            if (activation == "prepare") throw new Failure("execution_unknown", "activation interrupted");
            if (activation == "takeover") changedOwner = true;
        }

        public void FinishInput()
        {
            Check(opened == closed + 1);
            closed++;
            if (activation == "cleanup") throw new Failure("execution_unknown", "unconfirmed handoff");
        }

        int selections;
        public bool UsesTextRange { get { return activation == "range"; } }
        public void SelectAll(Request r, Action entering)
        {
            Check(opened == 1 && closed == 0 && messages.Count == 0);
            entering();
            selections++;
        }

        static void RangeReplacement()
        {
            var takenOver = new WindowKeyboardTests { activation = "range", fullSelection = false, revokeAfter = 1 };
            takenOver.Dispatch("replace", "XY");
            takenOver.Expect(0x100, 0x101);
            Check(takenOver.closed == 2);

            foreach (string text in new[] { "", "XY" })
            {
                var editor = new WindowKeyboardTests { activation = "range" };
                var result = editor.Dispatch("replace", text);
                Check(editor.selections == 1 && editor.closed == 1);
                if (text == "")
                {
                    editor.Expect(0x100, 0x101);
                    Check(editor.values.SequenceEqual(new[] { 46, 46 }));
                }
                else editor.Expect(0x102, 0x102);
                AssertProgress(result, text == "" ? "keyEvent" : "utf16", 2, 2, false, null);
                var effects = Wire.Array(Wire.Object(result["impact"])["effects"]).Select(Wire.Object);
                Check(effects.Count(e => Equals(e["mechanism"], "TextRange.Select") &&
                    Equals(e["transport"], "accessibility") && Equals(e["state"], "invoked")) == 1);
                var changed = new WindowKeyboardTests { activation = "range", fullSelection = false };
                changed.Dispatch("replace", text);
                Check(changed.selections == 1 && changed.closed == 3);
                if (text == "") changed.Expect(0x100, 0x101, 0x100, 0x101);
                else changed.Expect(0x100, 0x101, 0x102, 0x102);
                Check(changed.values[0] == 'A' && changed.values[1] == 'A');
                if (text != "") Check(changed.reserved.Modifiers == 2 && changed.reserved.Code == 'A');
            }
        }

        static void ActivationLifetime()
        {
            // An already active document still needs a per-call input owner.
            // Closing that owner must not simulate a focus change.
            foreach (string stage in new[] { "reuse", "reserved", "order", "input", "prepare", "takeover",
                                              "partial", "cleanup", "key", "empty" })
            {
                var local = new WindowKeyboardTests { activation = stage };
                if (stage == "partial") local.revokeAfter = 1;
                var result = local.Dispatch(stage == "key" ? "key" : "insert",
                                            stage == "key" ? "BackSpace" : stage == "empty" ? "" : "AB");
                bool empty = stage == "empty";
                Check(local.opened == (empty ? 0 : 1) && local.opened == local.closed);
                if (empty || stage == "reserved" || stage == "prepare" || stage == "takeover") local.Expect();
                else if (stage == "partial") local.Expect(258);
                else if (stage == "key") local.Expect(256, 258, 257);
                else local.Expect(258, 258);
                var effects = Wire.Array(Wire.Object(result["impact"])["effects"]).Select(Wire.Object).ToArray();
                if (empty || stage == "reserved") { Check(effects.Length == 0); continue; }
                if (stage == "reuse")
                {
                    Check(effects.Length == 1 && Equals(effects[0]["stage"], "input"));
                    continue;
                }
                Check(Equals(effects.First()["stage"], "preparation") &&
                      Equals(effects.First()["state"], stage == "prepare" ? "possible" : "invoked") &&
                      effects.Count(e => Equals(e["device"], "focus")) == 1);
                if (stage == "order")
                    Check(effects.Length == 3 && Equals(effects[1]["mechanism"], "SetWindowPos") &&
                          Equals(effects[1]["stage"], "preparation") && Equals(effects[1]["device"], "application") &&
                          Equals(effects[2]["stage"], "input"));
                if (stage == "cleanup")
                    Check(Equals(effects.Last()["stage"], "cleanup") && Equals(effects.Last()["state"], "possible") &&
                          Equals(result["dispatch"], "dispatched") &&
                          Equals(Wire.Object(result["inputProgress"])["stopReason"], "cleanup"));
            }
        }

        static void UnboundChords()
        {
            var frame = new WindowKeyboardTests { navigationField = true };
            var navigation = frame.Dispatch("key", "ctrl+Tab", true);
            frame.Expect(0x100, 0x101);
            Check(frame.focusReturns == 1);
            var lostUp = new WindowKeyboardTests { navigationField = true, failOn = 0x101 };
            var interrupted = lostUp.Dispatch("key", "ctrl+Tab", true);
            lostUp.Expect(0x100, 0x101);
            var prefix = Wire.Object(interrupted["inputProgress"]);
            Check(lostUp.focusReturns == 1 && Equals(prefix["acceptedAtLeast"], 1) &&
                  Equals(prefix["moreMayHaveRun"], true));
            using (var cancellation = new CancellationTokenSource())
            {
                var cancelled = new WindowKeyboardTests { navigationField = true, cancel = cancellation };
                var result = cancelled.Dispatch("key", "ctrl+Tab", true);
                cancelled.Expect(0x100, 0x101);
                Check(cancelled.focusReturns == 1 && Equals(Wire.Object(result["inputProgress"])["stopReason"], "cancelled"));
            }
            foreach (bool takeover in new[] { false, true })
            foreach (bool fail in new[] { false, true })
            {
                var rejected = new WindowKeyboardTests { navigationField = true, rejectReservation = true,
                    takeoverOnReserve = takeover, failReturn = fail };
                var failed = rejected.Dispatch("key", "ctrl+Tab", true);
                rejected.Expect();
                Check(rejected.tabPreparations == 1 && rejected.focusReturns == (takeover ? 0 : 1));
                var effects = Wire.Array(Wire.Object(failed["impact"])["effects"]).Select(Wire.Object).ToArray();
                Check(effects.Length == (takeover ? 1 : 2) && Equals(effects[0]["stage"], "preparation"));
                if (!takeover) Check(Equals(effects[1]["stage"], "cleanup") &&
                                     Equals(effects[1]["state"], fail ? "possible" : "invoked"));
            }
            var stages = Wire.Array(Wire.Object(navigation["impact"])["effects"]).Select(Wire.Object).ToArray();
            Check(Equals(stages.First()["stage"], "preparation") && Equals(stages.First()["device"], "focus") &&
                  stages.Any(e => Equals(e["stage"], "input")) && Equals(stages.Last()["stage"], "cleanup") &&
                  Equals(stages.Last()["device"], "focus") && Equals(stages.Last()["state"], "invoked"));
            // The optional frame preparation must leave the original chord
            // intact, including on a receiver without a navigation field.
            foreach (string chord in new[] { "ctrl+Tab", "ctrl+shift+Tab", "ctrl+1", "ctrl+9", "ctrl+Page_Up", "ctrl+Page_Down" })
            foreach (bool app in new[] { true, false })
            {
                var keys = new WindowKeyboardTests { synchronousNavigation = true };
                keys.Dispatch("key", chord, app);
                keys.Expect(0x100, 0x101);
                var original = EditorChord.From(NativeKeys.Chord(chord));
                Check(keys.tabPreparations == (app ? 1 : 0) && keys.reserved.Code == original.Code &&
                      keys.reserved.Modifiers == original.Modifiers);
            }
            foreach (string chord in new[] { "Tab", "ctrl+0", "ctrl+shift+1", "ctrl+n", "alt+Tab", "ctrl+shift+Page_Up" })
            {
                var keys = new WindowKeyboardTests();
                keys.Dispatch("key", chord, true);
                Check(keys.tabPreparations == 0);
            }
            // A dead key can leave a spacing accent in the buffer even
            // though no standalone character should be sent.
            var accent = new System.Text.StringBuilder("^");
            Check(NativeWindowKey.Translation(accent, -1) == "");
            Check(NativeWindowKey.Translation(accent, 0) == "");
            Check(NativeWindowKey.Translation(accent, 1) == "^");
            var dead = new WindowKeyboardTests();
            dead.Dispatch("key", "shift+'");
            dead.Expect(0x100, 0x101);
            Check(dead.reserved.Modifiers == 1 && dead.reserved.Code == 0xde);
            // No menu binding and no editor-specific command. The receiver
            // owns the meaning of the chord. Never send a literal N or WM_CHAR.
            foreach (bool app in new[] { true, false })
            {
                var probe = new WindowKeyboardTests();
                var result = probe.Dispatch("key", "ctrl+n", app);
                Check(probe.appMessageLoopKey == app);
                Check(Equals(result["dispatch"], "dispatched"));
                probe.Expect(0x100, 0x101);
                Check(probe.values.SequenceEqual(new[] { 78, 78 }));
                Check(probe.reserved.Code == 'N' && probe.reserved.Modifiers == 2 && !probe.reserved.Queued);
                AssertProgress(result, "keyEvent", 2, 2, false, null);

                // A plain queued command also needs the frame to restore
                // local focus when the receiver is only remembered.
                var queued = new WindowKeyboardTests();
                queued.Dispatch("key", "Return", app);
                Check(queued.appMessageLoopKey == app);
                queued.Expect(0x100, 0x101);
            }
            var boundEdit = new WindowKeyboardTests { rich = true };
            boundEdit.Dispatch("key", "ctrl+z", true);
            Check(!boundEdit.appMessageLoopKey);
            boundEdit.Expect(0x304);
            var noMenu = new WindowKeyboardTests { missingAccelerator = true };
            noMenu.Dispatch("key", "ctrl+n", true);
            noMenu.Expect(0x100, 0x101);
            var closedMenu = new WindowKeyboardTests { disappearingAccelerator = true };
            closedMenu.Dispatch("key", "ctrl+n", true);
            closedMenu.Expect(0x100, 0x101);
            var invoked = new WindowKeyboardTests { failedInvoke = true };
            var uncertain = invoked.Dispatch("key", "ctrl+n", true);
            Check(Equals(uncertain["dispatch"], "unknown") && invoked.messages.Count == 0);
            var noEdit = new WindowKeyboardTests { missingEditorCommand = true };
            noEdit.Dispatch("key", "ctrl+z");
            noEdit.Expect(0x100, 0x101);
            Check(noEdit.reserved.Modifiers == 2 && noEdit.reserved.Code == 'Z');
            var cold = new WindowKeyboardTests { WindowOnly = true };
            cold.Dispatch("key", "ctrl+n", true);
            cold.Expect(0x100, 0x101);
            cold.Dispatch("insert", "abc", true);
            cold.Expect(0x102, 0x102, 0x102);
            cold.Dispatch("key", "F2", true);
            cold.Expect(0x100, 0x101);
            var target = Wire.Obj("node", null, "surface", "window", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "key", "parameters", Wire.Obj("key", "Return")));
            var offer = new KeyboardOffer {
                WindowShortcut = cold,
                Restore = (r, trace) => {
                    trace.Enter("WM_SETFOCUS");
                    trace.Acknowledge();
                    trace.Enter("WM_ACTIVATE");
                    trace.Acknowledge();
                    throw new Failure("input_unavailable", "the focused control has no text pattern");
                }
            };
            var restored = Wire.Obj();
            var reasons = new List<string>();
            offer.Prepare(op, new Request(CancellationToken.None, 5000, true), restored, reasons);
            var notifications = Wire.Array(Wire.Object(restored["impact"])["effects"]).Select(Wire.Object).ToArray();
            Check(reasons.SequenceEqual(new[] { "local keyboard receiver" }) && notifications.Length == 2 &&
                  Equals(notifications[0]["mechanism"], "WM_SETFOCUS") && Equals(notifications[1]["mechanism"], "WM_ACTIVATE") &&
                  notifications.All(n => Equals(n["state"], "invoked")));
            Check(op.Keyboard.Prepared == cold && !op.InputTerminated);
            var singleSuper = new WindowKeyboardTests();
            singleSuper.Dispatch("key", "super");
            singleSuper.Expect(256, 257);
            Check(singleSuper.reserved.Code == 91);
            foreach (var chord in new[] { "ctrl+shift+p", "alt+Left", "super+e", "ctrl+alt+Right", "shift+F2",
                                          "super+alt+ctrl+shift+F12", "ctrl+/", "ctrl+Tab", "shift+alt+F1",
                                          "shift+Insert", "ctrl+F24", "ctrl+Return", "ctrl+shift+=" })
            {
                var key = EditorChord.From(NativeKeys.Chord(chord));
                Check(NativeKeys.IsPrimary(key.Code));
                var receiver = new WindowKeyboardTests();
                receiver.Dispatch("key", chord);
                bool system = chord == "alt+Left" || chord == "shift+alt+F1";
                receiver.Expect(system ? 0x104u : 0x100u, system ? 0x105u : 0x101u);
                Check(receiver.reserved.Modifiers == key.Modifiers && !receiver.reserved.Queued);
                Check(receiver.reserved.Data == (receiver.KeyData(key.Code) | (system ? 1 << 29 : 0)));
            }
            using (var stop = new CancellationTokenSource())
            {
                var cancelled = new WindowKeyboardTests { cancel = stop };
                var partial = cancelled.Dispatch("key", "alt+Left");
                cancelled.Expect(0x104, 0x105);
                AssertProgress(partial, "keyEvent", 2, 1, false, "cancelled");
            }
        }

        static void Check(bool ok)
        { if (!ok) throw new Exception("Window-directed keyboard contract or message sequence changed"); }
        internal void Expect(params uint[] expected) { Check(messages.SequenceEqual(expected)); }
        Dictionary<string, object> Dispatch(string kind, string value, bool app = false)
        {
            messages.Clear();
            values.Clear();
            inspected = false;
            switched = changedOwner = false;
            reserved = null;
            var target = Wire.Obj("node", app ? null : "edit", "surface", "window", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", kind, "parameters",
                Wire.Obj(kind == "key" ? "key" : "text", value)), intentEvidence: true,
                sameOwner: () => !changedOwner && (revokeAfter < 0 || messages.Count < revokeAfter))
                { DispatchEvidence = true };
            var request = new Request(cancel == null ? CancellationToken.None : cancel.Token, 5000, true);
            var facts = Wire.Object(NativeWindowKeyboard.Inspect(this, op, target, new string[0], request));
            inspected = true;
            var units = Wire.Array(facts["primitives"]);
            if (!available)
            {
                Check(units.Length == 0 && !request.Effect);
                return null;
            }
            var unit = Wire.Object(units.Single());
            Check(Equals(unit["globalInput"], "no") && Wire.Array(unit["preparationOptions"]).Length == 0);
            if (selectionCommands && kind == "key")
                Check(Equals(unit["mechanismFamily"], "documentCommand"));
            var result = Wire.Obj();
            var contract = op.Contracts[(string)unit["id"]];
            appMessageLoopKey = contract.AppMessageLoopKey;
            try { NativeWindowKeyboard.Execute(op, contract, request, result, new List<string>()); }
            catch (Failure error)
            {
                Check(rejectReservation && error.Code == "input_unavailable" && error.Message == "reservation failed" ||
                      cancel != null && error.Code == "cancelled" ||
                      (changeDocumentAfter >= 0 || switched) && error.Code == "stale_target" ||
                      probeAfter >= 0 && error is InputProbeUnavailable ||
                      failedInvoke && op.Dispatched && error.Code == "input_unavailable" ||
                      (revokeAfter >= 0 || changedOwner) && error is InputTakenOver ||
                      transfer && op.Dispatched && !available && error.Code == "input_unavailable" ||
                      activation == "reserved" && !op.Dispatched && !request.Effect && error.Code == "input_unavailable" ||
                      (activation == "prepare" || activation == "cleanup" || failOn != 0) && error.Code == "execution_unknown" ||
                      !fullSelection && op.SelectionPreparationStarted && !op.Dispatched && error.Code == "input_unavailable");
            }
            if (activation == "cleanup") Check(op.Cleanup == "failed" && op.WorkerRetirementReason != null);
            if (revokeAfter >= 0) Check(op.InputTerminated);
            if (failOn != 0) Check(op.Dispatched && request.Effect);
            if (failOn == 0x101) Check(op.Cleanup == "unknown");
            return result;
        }

        public INativeWindowKeyboardReceiver ResolveKeyboard(Dictionary<string, object> t, string[] w, string k, KeyboardSession active, Request r)
        { session = active; return this; }
        bool MissingEditor;
        public INativeWindowKeyboardReceiver Address(Dictionary<string, object> t, string[] w, string k, bool chord, Request r)
        {
            if (MissingEditor) throw new InputAddressUnavailable("sharedReceiver", "cannot bind the shared editor");
            if (k == "paste" && chord) return new WindowKeyboardTests { pasteKey = true, WindowOnly = WindowOnly };
            Check(r.MinimumInput);
            return this;
        }
        bool pasteKey;
        public NativeWindowKey PasteKey(Request r)
        { return pasteKey ? new NativeWindowKey { Code = 'V', Data = 1, Modifiers = 2, Characters = "" } : null; }
        public string PastePayload(string text, Request r) { return text; }
        public Func<bool> ObservePaste(Request request) { return null; }
        public void Validate(Request r) { CheckRecipient(r); }
        public void CheckRecipient(Request r, bool continuingElement = false)
        {
            r.Check();
            if (!available) throw new Failure("input_unavailable", "the original edit was lost");
            if (switchDuringValidation >= 0)
                session.Document.Observe(switched ? 0x200000011UL : 0x100000011UL);
            if (changeDocumentAfter >= 0)
                // Equal low 32 bits must not make two references equal.
                session.Document.Observe(inspected && values.Count >= changeDocumentAfter ? 0x200000011UL : 0x100000011UL);
            if (!continuingElement && values.Count == probeAfter) throw new InputProbeUnavailable();
        }
        public Action ObserveEdit(Request r, bool final)
        {
            return () => {
                r.Check();
                if (transfer) available = false;
                if (silent) throw new InputObservationUnavailable("test: no fresh edit evidence");
                if (progress != null) progress = progress.Concat(new[] { values.Count }).ToArray();
            };
        }
        public void RequireFullSelection(Request r)
        { if (!fullSelection) throw new Failure("input_unavailable", "the range was not selected"); }
        public NativeWindowKey Shortcut(EditorChord key, Request r)
        {
            if (missingEditorCommand) throw new InputProbeUnavailable();
            if (synchronousNavigation && key.Navigation)
                return new NativeWindowKey { Code = key.Code, Modifiers = key.Modifiers, Characters = "" };
            if (selectionCommands)
                return ScintillaInput.Resolve(key, m => m == 2570 ? 1u : 0u);
            if (!key.Control || key.Shift) return null;
            const ushort modifier = 17;
            ushort code = key.Code;
            if (rich && (code == 'Y' || code == 'Z'))
                return new NativeWindowKey { EditCommand = code == 'Y' ? 0x454u : 0x304u };
            return NativeWindowKey.EditShortcut(modifier, code, 1);
        }
        public NativeWindowKey ResolveKey(ushort key, Request r)
        { return new NativeWindowKey { Code = key, Data = 1, Queued = key == 13, Characters = key == 8 ? "\b" : "" }; }
        public void Send(uint message, int value, int data, Action validate, Func<int> ready,
                         bool queued, Action entering)
        {
            if (values.Count == switchDuringValidation) switched = true;
            validate();
            if (values.Count == handoffDuringChecks) changedOwner = true;
            Check(ready() > 0);
            if (rejectQueue && queued) throw new DirectedNotSent("input_unavailable", "queue rejected DOWN");
            entering();
            messages.Add(message);
            values.Add(value);
            if (slowFirstUnit && values.Count == 1) Thread.Sleep(270);
            if (cancel != null && values.Count == 1) cancel.Cancel();
            if (message == 0x100 && queued && value == 13) available = false;
            if (message == failOn) throw new Failure("execution_unknown", "timed out after entering the window procedure");
        }
    }
}
