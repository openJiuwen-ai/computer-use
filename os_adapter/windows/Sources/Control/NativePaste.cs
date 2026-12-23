// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Text;

namespace ComputerUse.Windows
{
    // A selected paste unit never becomes typing, global input or a second paste attempt.
    // A system menu may expose paste even if this frame has no edit
    // control or usable modifier state. Only a plain paste verb WITH
    // the advertised shortcut qualifies. No ID or window class is assumed.
    internal sealed class NativePasteCommand
    {
        internal readonly int Id;
        internal readonly Func<bool> Current;

        internal NativePasteCommand(int id, Func<bool> current) { Id = id; Current = current; }

        internal static bool Matches(string caption)
        {
            string[] parts = caption.Split('\t');
            if (parts.Length != 2) return false;
            string chord = parts[1].Trim().Replace(" ", "").ToUpperInvariant();
            if (chord != "CTRL+V" && chord != "CTRL-V") return false;
            string verb = parts[0].Trim();
            if (verb.EndsWith("(&P)", StringComparison.OrdinalIgnoreCase))
                verb = verb.Substring(0, verb.Length - 4).TrimEnd();
            verb = verb.Replace("&", "");
            return String.Equals(verb, "Paste", StringComparison.OrdinalIgnoreCase) ||
                verb == "粘贴" || verb == "貼上" || verb == "粘貼";
        }
    }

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

        static bool PrepareReader(INativeClipboardTransaction publication, INativeWindowKeyboardReceiver receiver, Request r)
        {
            // Publication wakes other readers. Check across a short interval
            // and again after the recipient queries, which can run callbacks.
            // Only preparation can repeat. Paste is issued at most once.
            double until = Math.Min(r.Deadline - 500, Wire.Now + 150);
            bool previous = false;
            while (Wire.Now < until)
            {
                bool available;
                try { available = publication.ReaderAvailable(r); }
                catch (Exception e)
                {
                    r.Check();
                    if (!NativePointerProperty.ProbeFailure(e)) throw;
                    break;
                }
                if (available && previous)
                {
                    receiver.CheckRecipient(r);
                    try { if (publication.ReaderAvailable(r)) return true; }
                    catch (Exception e)
                    {
                        r.Check();
                        if (!NativePointerProperty.ProbeFailure(e)) throw;
                        break;
                    }
                    available = false;
                }
                previous = available;
                if (Wire.Now + 5 >= until) break;
                r.Wait(5);
            }
            // A competing reader at sampling time says nothing about the
            // application's own OpenClipboard call. A new writer, on the
            // other hand, would make the operation paste different data.
            receiver.CheckRecipient(r);
            publication.Validate(r);
            return false;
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
            string mechanism = "WM_PASTE";
            try
            {
                transfer.Publish();
                Action check = transfer.Prepare;
                var menu = contract.PasteCommand;
                if (menu != null)
                {
                    // A clipboard reader can pump the target's message loop.
                    // Re-resolve the exact menu after that wait. A withdrawn
                    // optimization leaves the ordinary message available.
                    transfer.Prepare();
                    check = transfer.Check;
                    if (!menu.Current()) menu = null;
                    else mechanism = "WM_SYSCOMMAND(Paste)";
                }
                receiver.Send(menu == null ? 0x0302u : 0x0112u, menu == null ? 0 : menu.Id, 0, check,
                              () => (int)Math.Max(1, Math.Min(500, r.Deadline - Wire.Now)), false, () => {
                    transfer.Check();
                    operation.CheckOwnership();
                    r.Sending();
                    operation.Dispatched = pending = true;
                    result["dispatch"] = "unknown";
                });
                pending = false;
                result["dispatch"] = "dispatched";
                result["detail"] = transfer.Observe(mechanism);
                r.Check();
            }
            finally
            {
                transfer.Close(preparation);
                var effects = new List<object>();
                transfer.RecordPublication(effects);
                if (operation.Dispatched)
                    effects.Add(Effect("input", "keyboard", "process", mechanism, pending ? "possible" : "invoked"));
                transfer.RecordRestoration(effects);
                result["impact"] = Wire.Obj("coverage", "complete", "effects", effects,
                                            "foregroundChanged", "unknown", "clipboardRestoration", transfer.Restoration);
                transfer.Report(result);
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
            readonly double started = Wire.Now;
            readonly List<object> samples = new List<object>();

            void Sample(string phase, string status)
            {
                if (!operation.DispatchEvidence || samples.Count >= 6) return;
                var sequence = transaction as INativeClipboardSequence;
                uint code = sequence == null ? 0 : sequence.Sequence;
                samples.Add(Wire.Obj("phase", phase, "status", status, "timeMs", Math.Max(0, Wire.Now - started),
                                     "sequence", code == 0 ? null : (object)code));
            }

            internal void Report(Dictionary<string, object> result)
            {
                if (samples.Count != 0) Wire.Object(result["impact"])["clipboardProgress"] = samples.ToArray();
            }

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
                Sample("publish", "entered");
                transaction.PublishTemporary(payload, r);
                Sample("publish", "published");
                receiver.Validate(r);
                if (editor.PastePayload(text, r) != payload)
                    throw new Failure("input_unavailable", "the editor changed its paragraph mode before paste");
                transaction.Validate(r);
                try { advanced = editor.ObservePaste(r); }
                catch (Exception error)
                {
                    // Observation is optional. Recheck the actual recipient
                    // and publication before submitting even without a probe.
                    r.Check();
                    if (!NativePointerProperty.ProbeFailure(error)) throw;
                    receiver.Validate(r);
                    operation.CheckOwnership();
                    transaction.Validate(r);
                }
            }

            internal void Prepare()
            {
                Sample("reader", PrepareReader(transaction, receiver, r) ? "available" : "unknown");
            }
            internal void Check() { transaction.Validate(r); }

            internal string Observe(string mechanism = "WM_PASTE")
            {
                // A procedure may reply before consuming the temporary text.
                try { observed = advanced != null && advanced(); }
                catch (Exception error)
                {
                    // A read-only probe cannot retroactively reject an
                    // acknowledged paste. Still report cancellation and
                    // actual transport, target or ownership failures.
                    r.Check();
                    if (!NativePointerProperty.ProbeFailure(error)) throw;
                }
                string message = Key == null ? mechanism : "the addressed Ctrl+V";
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
                    Sample("consumer", observed ? "changeObserved" : operation.Dispatched ? "unknown" : "notSent");
                    // Do not swap back the user's data while the original
                    // procedure can still be consuming the temporary text.
                    if (operation.Dispatched && !observed && backup != null)
                    {
                        try { backup.AwaitConsumer(); }
                        catch (Exception) { /* The snapshot still needs to be restored. */ }
                    }
                    try { Restoration = transaction.Restore(); }
                    catch (Exception) { Restoration = "failed"; }
                    Sample("restore", Restoration);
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
