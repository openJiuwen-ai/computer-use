// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;

namespace ComputerUse.Windows
{
    internal sealed class WindowPasteTests : INativeWindowKeyboardReceiver, INativeWindowPasteReceiver,
                                             INativeWindowActivation, INativeClipboardProvider, INativeClipboardTransaction, INativeClipboardStandby
    {
        readonly List<string> events = new List<string>();
        string mode;
        bool changed, lateReader;
        public bool Changed { get { return changed; } }

        internal static void Run()
        {
            var publisher = new IntPtr(12);
            if (!ClipboardSnapshotIdentity.Matches(78, 78, publisher, publisher, true) ||
                !ClipboardSnapshotIdentity.Matches(78, 78, publisher, IntPtr.Zero, false) ||
                ClipboardSnapshotIdentity.Matches(78, 78, publisher, IntPtr.Zero, true) ||
                ClipboardSnapshotIdentity.Matches(78, 79, publisher, IntPtr.Zero, false) ||
                ClipboardSnapshotIdentity.Matches(78, 78, publisher, new IntPtr(14), false) ||
                ClipboardSnapshotIdentity.Matches(0, 0, publisher, IntPtr.Zero, false))
                throw new Exception("clipboard recovery lost the publisher or overwrote a subsequent copy");
            var empty = new NativeSelectionInsertSelection { Start = 0, End = 0 };
            var inserted = new NativeSelectionInsertSelection { Start = 2, End = 2 };
            if (!NativePaste.MissingInsertion(empty, 0, empty, 0) ||
                NativePaste.MissingInsertion(empty, 0, inserted, 2) ||
                NativePaste.MissingInsertion(empty, 0, empty, 2) ||
                NativePaste.MissingInsertion(empty, null, empty, 0) ||
                NativePaste.MissingInsertion(empty, 0, empty, null))
                throw new Exception("empty editor acknowledged a non-empty paste without inserting anything");
            var selection = new NativeSelectionInsertSelection { Start = 3, End = 6 };
            var collapsed = new NativeSelectionInsertSelection { Start = 3, End = 3 };
            if (!NativePaste.MissingInsertion(selection, 6, collapsed, 3) ||
                NativePaste.MissingInsertion(selection, 6, collapsed, 4) ||
                NativePaste.MissingInsertion(collapsed, 3, collapsed, 3) ||
                NativePaste.MissingInsertion(selection, null, collapsed, 3))
                throw new Exception("paste lost the selection or rejected a valid insert");
            if (!NativePasteCommand.Matches("&Paste\tCtrl+V") ||
                !NativePasteCommand.Matches("粘贴(&P)\tCtrl-V") ||
                NativePasteCommand.Matches("Paste Special\tCtrl+V") ||
                NativePasteCommand.Matches("Paste\tCtrl+Shift+V") ||
                NativePasteCommand.Matches("Paste") ||
                NativePasteCommand.Matches("Delete\tCtrl+V"))
                throw new Exception("a paste command needs a matching verb and key binding");
            foreach (var mode in new[] { "success", "unconfirmed", "removed", "reader", "occupied", "replaced", "changedAfterReader", "busy", "changed", "loss", "timeout", "cancelled", "cleanup", "empty", "closed", "publish", "startup", "dispose", "menu", "withdrawn" })
                new WindowPasteTests { mode = mode }.Exercise();
            foreach (var scenario in new[] { "paste", "reuse", "unreadable", "noProbe", "redirect", "lost", "interrupted",
                                             "up", "legacy", "readerDenied", "preTimeout", "postTimeout" })
                new WindowPasteTests { mode = scenario }.DocumentPaste();
        }

        void Check(bool ok) { if (!ok) throw new Exception("directed paste progress: " + mode + " " + String.Join(",", events)); }
        bool document;
        public bool EditPaste { get { return !document; } }
        public bool RequiresActivation { get { return document; } }
        public NativeWindowKey PasteKey(Request request)
        {
            return document ? new NativeWindowKey { Code = 'V', Characters = "", Data = 1, Modifiers = 2 } : null;
        }
        public void Activate(NativeWindowKey key, Request request, Action<string> entering)
        {
            Check(key.Modifiers == 2 && key.Code == 'V' && !changed);
            if (mode != "reuse") entering("WM_ACTIVATE");
            events.Add("begin");
            if (mode == "redirect") throw new Failure("input_unavailable", "changed local recipient");
        }
        public void FinishInput() { events.Add("finish"); }

        void DocumentPaste()
        {
            document = true;
            var target = Wire.Obj("node", "edit", "surface", "window", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "paste", "parameters",
                Wire.Obj("text", "one\ntwo")), virtualInput: mode != "legacy");
            var result = Wire.Obj("dispatch", "notDispatched");
            var contract = new NativeInputContract { WindowKeyboard = this, Unit = "clipboard_paste", Text = true };
            try
            {
                NativePaste.SendDirected(this, op, contract, new Request(CancellationToken.None, 2000, true), result, new List<string>());
                bool uncertain = mode == "unreadable" || mode == "noProbe" || mode == "preTimeout" || mode == "postTimeout";
                Check(mode == "paste" || mode == "reuse" || mode == "readerDenied" || uncertain);
                if (uncertain) Check(((string)result["detail"]).Contains("unconfirmed"));
            }
            catch (Failure error)
            {
                Check(mode != "unreadable" && mode != "noProbe" && mode != "preTimeout" &&
                      mode != "postTimeout" && mode != "readerDenied");
                Check(error.Code == (mode == "interrupted" || mode == "up" ? "execution_unknown" : "input_unavailable"));
            }
            if (mode == "legacy") { Check(events.Count == 0 && !op.Dispatched); return; }
            bool sent = mode != "redirect" && mode != "lost";
            Check(events.First() == "begin" && events.Last() == "finish");
            Check(op.Dispatched == sent && events.Count(e => e == "down") == (sent ? 1 : 0));
            Check(events.Count(e => e == "up") == (sent ? 1 : 0));
            Check(!events.Contains("paste") && events.Contains("restore") == (mode != "redirect"));
            if (sent) Check(events.IndexOf("up") < events.IndexOf("restore"));
            if (mode == "paste") Check(events.Contains("observed") && Equals(result["dispatch"], "dispatched"));
            var impact = Wire.Object(result["impact"]);
            if (mode == "reuse")
                Check(!Wire.Array(impact["effects"]).Select(Wire.Object).Any(e => Equals(e["device"], "focus")));
            Check(Equals(impact["clipboardRestoration"], mode == "redirect" ? "notUsed" : mode == "lost" ? "ownershipLost" : "restored"));
        }

        void Exercise()
        {
            var target = Wire.Obj("node", "edit", "surface", "window", "capture", null);
            var op = new NativeWriteOperation(target, Wire.Obj("kind", "paste", "parameters",
                Wire.Obj("text", mode == "empty" ? "" : "one\ntwo")), intentEvidence: true)
                { DispatchEvidence = mode == "occupied" || mode == "changedAfterReader" };
            var request = new Request(CancellationToken.None, 2000, true);
            var contract = new NativeInputContract { WindowKeyboard = this, Unit = "clipboard_paste" };
            if (mode == "menu" || mode == "withdrawn")
                contract.PasteCommand = new NativePasteCommand(513, () => changed && mode == "menu");
            var result = Wire.Obj("dispatch", "notDispatched");
            try
            {
                NativePaste.SendDirected(this, op, contract, request, result, new List<string>());
                Check(mode == "success" || mode == "unconfirmed" || mode == "reader" || mode == "occupied" ||
                    mode == "loss" || mode == "cleanup" || mode == "empty" || mode == "dispose" ||
                    mode == "menu" || mode == "withdrawn");
            }
            catch (Failure error)
            {
                Check((mode == "busy" || mode == "replaced") && error.Code == "input_unavailable" ||
                      (mode == "changed" || mode == "changedAfterReader") && error.Code == "input_unavailable" ||
                      mode == "cancelled" && error.Code == "cancelled" ||
                      (mode == "timeout" || mode == "removed") && error.Code == "execution_unknown" ||
                      mode == "closed" && error.Code == "stale_target" ||
                      mode == "publish" && error.Code == "input_unavailable" ||
                      mode == "startup" && error.Code == "execution_unknown");
            }
            bool sent = mode == "unconfirmed" || mode == "removed" || mode == "success" || mode == "reader" ||
                mode == "occupied" || mode == "loss" || mode == "timeout" || mode == "cleanup" || mode == "dispose" ||
                mode == "menu" || mode == "withdrawn";
            Check(events.Count(s => s == "paste") == (sent ? 1 : 0) && op.Dispatched == sent);
            Check(Equals(result["dispatch"], !sent ? "notDispatched" : mode == "timeout" ? "unknown" : "dispatched"));
            if (mode == "empty") { Check(events.Count == 0); return; }
            if (mode == "startup")
            {
                Check(events.Count == 0 && op.Cleanup == "failed" && op.WorkerRetirementReason != null);
                return;
            }
            Check(events.Last() == "dispose" && events.Contains("restore") == changed);
            Check(events.Contains("observed") == (sent && mode != "timeout"));
            bool pending = mode == "timeout" || mode == "removed" || mode == "unconfirmed";
            Check(events.Contains("wait") == pending);
            if (pending) Check(events.IndexOf("paste") < events.IndexOf("wait") && events.IndexOf("wait") < events.IndexOf("restore"));
            Check(events[0] == "protect");
            var impact = Wire.Object(result["impact"]);
            if (mode == "menu" || mode == "withdrawn")
            {
                string name = mode == "menu" ? "WM_SYSCOMMAND(Paste)" : "WM_PASTE";
                var effect = Wire.Array(impact["effects"]).Select(Wire.Object).Single(e => Equals(e["stage"], "input"));
                Check(Equals(effect["mechanism"], name) && ((string)result["detail"]).Contains(name));
            }
            if (op.DispatchEvidence)
            {
                var samples = Wire.Array(impact["clipboardProgress"]).Select(Wire.Object).ToArray();
                Check(Equals(samples.First()["phase"], "publish") && Equals(samples.Last()["phase"], "restore") &&
                    samples.All(s => !s.ContainsKey("text")) &&
                    Equals(samples.Last()["status"], mode == "occupied" ? "restored" : "ownershipLost"));
            }
            else Check(!impact.ContainsKey("clipboardProgress"));
            Check(Equals(impact["clipboardRestoration"], !changed ? "notUsed" : mode == "cleanup" ? "failed" :
                         mode == "loss" || mode == "changed" || mode == "changedAfterReader" ? "ownershipLost" : "restored"));
            Check((op.Cleanup == "failed") == (mode == "cleanup" || mode == "dispose"));
        }

        public INativeClipboardPublication Create()
        {
            if (mode == "startup") throw new NativeClipboardCleanupFailure("owner could not stop");
            return this;
        }
        public void Protect(INativeWindowPasteReceiver receiver, Request request)
        {
            Check(receiver == this);
            events.Add("protect");
        }
        public void AwaitConsumer() { events.Add("wait"); }
        public void Publish(string text, Request request) { throw new Exception("object paste published permanent text"); }
        public void PublishTemporary(string text, Request request)
        {
            Check(text == "one\ntwo");
            if (mode == "busy") throw new Failure("input_unavailable", "busy");
            changed = true;
            events.Add("publish");
            if (mode == "publish") throw new Failure("input_unavailable", "publisher failed after clearing");
            if (mode == "cancelled") throw new Failure("cancelled", "cancelled after publish");
        }
        public bool ReaderAvailable(Request request)
        {
            request.Check();
            if (mode == "readerDenied") throw new Failure("permission_required", "reader metadata unavailable");
            Check(changed && !events.Contains("paste"));
            if (mode == "occupied" && lateReader) return false;
            if ((mode == "reader" || mode == "occupied" || mode == "replaced") &&
                !lateReader && events.Last() == "rechecked")
            {
                events.Add("late-reader");
                lateReader = true;
                return false;
            }
            events.Add("available");
            return true;
        }
        public string Restore()
        {
            events.Add("restore");
            return mode == "cleanup" ? "failed" : mode == "lost" || mode == "loss" || mode == "changed" || mode == "changedAfterReader" ? "ownershipLost" : "restored";
        }
        public void Dispose()
        {
            events.Add("dispose");
            if (mode == "dispose") throw new NativeClipboardCleanupFailure("owner cleanup failed");
        }
        void INativeClipboardPublication.Validate(Request r)
        {
            if (mode == "changed" || (mode == "changedAfterReader" || mode == "lost") && events.Contains("available"))
                throw new Failure("input_unavailable", "user copied");
        }
        public string PastePayload(string text, Request request) { return text; }
        public Func<bool> ObservePaste(Request r)
        {
            Check(changed && !events.Contains("paste"));
            if (mode == "noProbe") throw new Failure("input_unavailable", "no pre-paste observation");
            if (mode == "preTimeout") throw new TimeoutException("observation only");
            return () => {
                Check(events.Last() == (document ? "up" : "paste") && !events.Contains("restore"));
                events.Add("observed");
                if (mode == "unreadable") throw new Failure("input_unavailable", "no editor rectangle");
                if (mode == "postTimeout") throw new TimeoutException("observation after dispatch");
                if (mode == "removed") throw new Failure("execution_unknown", "paste only removed the selection");
                return mode != "unconfirmed";
            };
        }
        public void Validate(Request r)
        {
            r.Check();
            if (mode == "closed" && changed) throw new Failure("stale_target", "editor closed after publication");
        }
        public void CheckRecipient(Request r, bool continuingElement = false)
        {
            r.Check();
            if (events.Contains("available")) events.Add("rechecked");
            if (mode == "replaced" && lateReader) throw new Failure("input_unavailable", "editor replaced");
        }
        public void RequireFullSelection(Request r) { throw new NotSupportedException(); }
        public NativeWindowKey ResolveKey(ushort key, Request r) { throw new NotSupportedException(); }
        public void Send(uint message, int value, int data, Action validate, Func<int> ready,
                         bool queued, Action entering)
        {
            validate();
            Check(ready() > 0);
            if (document)
            {
                Check(changed && !queued && value == 'V' && (message == 0x100 || message == 0x101));
                entering();
                events.Add(message == 0x100 ? "down" : "up");
                if (message == 0x100 && mode == "interrupted" || message == 0x101 && mode == "up")
                    throw new Failure("execution_unknown", "early exit");
                return;
            }
            Check(!queued && changed && data == 0);
            Check(mode == "menu" ? message == 0x112 && value == 513 : message == 0x302 && value == 0);
            if (mode == "reader")
                Check(lateReader && events.Count(e => e == "rechecked") == 2 && events.Last() == "available");
            entering();
            events.Add("paste");
            if (mode == "timeout") throw new Failure("execution_unknown", "unconfirmed paste");
        }
    }
}
