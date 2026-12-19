// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Text;

namespace ComputerUse.Windows
{
    // A selected paste unit never becomes typing, global input or a second paste attempt.
    internal static class NativePaste
    {
        // WM_PASTE can acknowledge without reading the clipboard. Only a
        // proven empty edit or a pure selection deletion is evidence here.
        // An unchanged length in a nonempty edit can be a valid replacement.
        internal static bool MissingInsertion(NativeSelectionInsertSelection before, int? length,
                                              NativeSelectionInsertSelection after, int? current)
        {
            if (!length.HasValue || !current.HasValue || length.Value < before.End ||
                after.Start != before.Start || after.End != after.Start) return false;
            int selected = before.End - before.Start;
            return (selected > 0 || length.Value == 0) && current.Value == length.Value - selected;
        }

        internal static void Validate(string text)
        {
            if (Encoding.UTF8.GetByteCount(text) > 1024 * 1024 || text.IndexOf('\0') >= 0)
                throw new Failure("invalid_request", "paste requires at most 1 MiB of text without NUL");
            for (int n = 0; n < text.Length; n++)
            {
                if (Char.IsHighSurrogate(text[n]))
                {
                    if (++n >= text.Length || !Char.IsLowSurrogate(text[n]))
                        throw new Failure("invalid_request", "text contains an unpaired surrogate");
                }
                else if (Char.IsLowSurrogate(text[n]))
                    throw new Failure("invalid_request", "text contains an unpaired surrogate");
            }
        }

        static INativeClipboardPublication Create(INativeClipboardProvider clipboard, NativeWriteOperation operation)
        {
            try { return clipboard.Create(); }
            catch (NativeClipboardCleanupFailure error)
            {
                operation.RetireWorker(error.Message);
                throw new Failure("execution_unknown", error.Message);
            }
        }

        static void PrepareReader(INativeClipboardTransaction publication, INativeWindowKeyboardReceiver receiver, Request r)
        {
            // Publication wakes other readers. Check across a short interval
            // and again after the recipient queries, which can run callbacks.
            // Only preparation can repeat. Paste is issued at most once.
            double until = Math.Min(r.Deadline, Wire.Now + 150);
            bool previous = false;
            while (true)
            {
                bool available = publication.ReaderAvailable(r);
                if (available && previous)
                {
                    receiver.CheckRecipient(r);
                    if (publication.ReaderAvailable(r)) return;
                    available = false;
                }
                previous = available;
                if (Wire.Now + 5 >= until)
                    throw new Failure("input_unavailable", "the published clipboard is still busy; no paste sent");
                r.Wait(5);
            }
        }

        internal static void SendDirected(INativeClipboardProvider clipboard, NativeWriteOperation operation,
                                          NativeInputContract contract, Request r, Dictionary<string, object> result,
                                          List<string> preparation)
        {
            var receiver = contract.WindowKeyboard;
            receiver.Validate(r);
            string text = Text(operation);
            if (text.Length == 0)
            {
                result["confirmation"] = "confirmed";
                result["detail"] = "Empty paste required no input or clipboard publication.";
                return;
            }
            var editor = receiver as INativeWindowPasteReceiver;
            if (editor == null)
                throw new Failure("input_unavailable", "this receiver has no addressed paste operation");
            var transfer = new Directed(clipboard, operation, receiver, editor, text, r);
            if (transfer.Key != null)
            {
                var activation = receiver as INativeWindowActivation;
                if (!operation.DirectedInput || activation == null || !activation.RequiresActivation)
                    throw new Failure("input_unavailable", "the document paste needs a directed input owner");
                NativeWindowKeyboard.Execute(operation, contract, r, result, preparation, transfer);
                return;
            }
            bool pending = false;
            try
            {
                transfer.Publish();
                receiver.Send(0x0302, 0, 0, transfer.Prepare,
                              () => (int)Math.Max(1, Math.Min(500, r.Deadline - Wire.Now)), false, () => {
                    transfer.Check();
                    operation.CheckOwnership();
                    r.Sending();
                    operation.Dispatched = pending = true;
                    result["dispatch"] = "unknown";
                });
                pending = false;
                result["dispatch"] = "dispatched";
                result["detail"] = transfer.Observe();
                r.Check();
            }
            finally
            {
                transfer.Close(preparation);
                var effects = new List<object>();
                transfer.RecordPublication(effects);
                if (operation.Dispatched)
                    effects.Add(Effect("input", "keyboard", "process", "WM_PASTE", pending ? "possible" : "invoked"));
                transfer.RecordRestoration(effects);
                result["impact"] = Wire.Obj("coverage", "complete", "effects", effects,
                                            "foregroundChanged", "unknown", "clipboardRestoration", transfer.Restoration);
            }
        }

        // A native Edit and an embedded document use different transports.
        // Both must keep the very same publication, from the last receiver
        // check through one attempt and its bounded consumption observation.
        internal sealed class Directed
        {
            readonly INativeClipboardProvider clipboard;
            readonly NativeWriteOperation operation;
            readonly INativeWindowKeyboardReceiver receiver;
            readonly INativeWindowPasteReceiver editor;
            readonly string text, payload;
            readonly Request r;
            internal readonly NativeWindowKey Key;
            INativeClipboardPublication publication;
            INativeClipboardTransaction transaction;
            INativeClipboardStandby backup;
            Func<bool> advanced;
            bool changed, observed;
            internal string Restoration = "notUsed";

            internal Directed(INativeClipboardProvider clipboard, NativeWriteOperation operation,
                              INativeWindowKeyboardReceiver receiver, INativeWindowPasteReceiver editor, string text, Request r)
            {
                this.clipboard = clipboard;
                this.operation = operation;
                this.receiver = receiver;
                this.editor = editor;
                this.text = text;
                this.r = r;
                payload = editor.PastePayload(text, r);
                Key = editor.PasteKey(r);
                if (Key != null) Key.TemporaryPaste = true;
            }

            internal void Publish()
            {
                publication = Create(clipboard, operation);
                transaction = publication as INativeClipboardTransaction;
                backup = publication as INativeClipboardStandby;
                if (transaction == null || Key != null && backup == null)
                    throw new Failure("input_unavailable", "the clipboard cannot be restored after paste");
                if (backup != null)
                {
                    operation.CheckOwnership();
                    backup.Protect(editor, r);
                }
                receiver.CheckRecipient(r);
                operation.CheckOwnership();
                transaction.PublishTemporary(payload, r);
                receiver.Validate(r);
                if (editor.PastePayload(text, r) != payload)
                    throw new Failure("input_unavailable", "the editor changed its paragraph mode before paste");
                transaction.Validate(r);
                try { advanced = editor.ObservePaste(r); }
                catch (Failure error)
                {
                    // Observation is optional. Recheck the actual recipient
                    // and publication before submitting even without a probe.
                    if (error.Code != "input_unavailable" || error is InputTakenOver) throw;
                    receiver.Validate(r);
                    operation.CheckOwnership();
                    transaction.Validate(r);
                }
            }

            internal void Prepare() { PrepareReader(transaction, receiver, r); }
            internal void Check() { transaction.Validate(r); }

            internal string Observe()
            {
                // A procedure may reply before consuming the temporary text.
                try { observed = advanced != null && advanced(); }
                catch (Failure error)
                {
                    // A read-only probe cannot retroactively reject an
                    // acknowledged paste. Still report cancellation and
                    // actual transport, target or ownership failures.
                    r.Check();
                    if (error.Code != "input_unavailable" || error is InputTakenOver) throw;
                }
                string message = Key == null ? "WM_PASTE" : "the addressed Ctrl+V";
                return observed
                    ? "The editor acknowledged " + message + " and reported a change. Verify the resulting text."
                    : "The editor acknowledged " + message + ". Clipboard consumption is unconfirmed. Check the resulting text before retrying.";
            }

            internal void Close(List<string> preparation)
            {
                if (publication == null) return;
                changed = publication.Changed;
                if (changed)
                {
                    preparation.Add("clipboard");
                    // Do not swap back the user's data while the original
                    // procedure can still be consuming the temporary text.
                    if (operation.Dispatched && !observed && backup != null)
                    {
                        try { backup.AwaitConsumer(); }
                        catch (Exception) { /* The snapshot still needs to be restored. */ }
                    }
                    try { Restoration = transaction.Restore(); }
                    catch (Exception) { Restoration = "failed"; }
                    if (Restoration == "failed") operation.RetireWorker("clipboard restoration was not confirmed");
                }
                try { publication.Dispose(); }
                catch (Exception error) { operation.RetireWorker("clipboard cleanup failed: " + error.Message); }
            }

            internal void RecordPublication(List<object> effects)
            {
                if (changed) effects.Add(Effect("preparation", "clipboard", "clipboard", "SetClipboardData", "invoked"));
            }

            internal void RecordRestoration(List<object> effects)
            {
                if (changed)
                    effects.Add(Effect("cleanup", "clipboard", "clipboard", "SetClipboardData",
                                       Restoration == "restored" ? "invoked" : Restoration == "ownershipLost" ? "notInvoked" : "possible"));
            }
        }

        static object Effect(string stage, string device, string transport, string mechanism, string state)
        {
            return Wire.Obj("stage", stage, "device", device, "transport", transport, "mechanism", mechanism, "state", state);
        }

        internal static void SendGlobal(NativeKeyboard keyboard, INativeClipboardProvider clipboard,
                                        NativeWriteOperation operation, Request r, Dictionary<string, object> result,
                                        List<string> preparation, Action guard)
        {
            keyboard.RequireGlobalInput();
            Send(keyboard, clipboard, operation, r, result, preparation, Text(operation), guard);
        }

        static string Text(NativeWriteOperation operation)
        {
            return (string)Wire.Object(operation.Intent["parameters"])["text"];
        }

        static void Send(NativeKeyboard keyboard, INativeClipboardProvider clipboard, NativeWriteOperation operation,
                         Request r, Dictionary<string, object> result, List<string> preparation, string text,
                         Action receiver)
        {
            Validate(text);
            if (text.Length == 0)
            {
                result["confirmation"] = "confirmed";
                result["detail"] = "Empty paste; no input or clipboard change was needed.";
                return;
            }
            receiver();
            var lease = Create(clipboard, operation);
            try
            {
                lease.Publish(text, r);
                keyboard.SendBatch(operation, NativeKeys.Chord("ctrl+v"), r, result,
                                   () =>
                                   {
                                       // UIA validation can run application callbacks, including
                                       // clipboard writes. Check ownership after those calls.
                                       receiver();
                                       lease.Validate(r);
                                   });
                result["detail"] = "Paste chord sent. Published text remains on the clipboard until overwritten; " +
                                   "check the target to confirm paste completion.";
            }
            finally
            {
                try
                {
                    lease.Dispose();
                }
                catch (Exception error)
                {
                    operation.RetireWorker("clipboard cleanup could not be confirmed: " + error.Message);
                }
                if (lease.Changed)
                    preparation.Add("clipboard");
            }
        }
    }
}
