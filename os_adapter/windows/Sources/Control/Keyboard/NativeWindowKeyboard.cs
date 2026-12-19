// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;

namespace ComputerUse.Windows
{
    internal interface INativeWindowKeyboardProvider
    {
        INativeWindowKeyboardReceiver ResolveKeyboard(Dictionary<string, object> target, string[] within,
                                                       string kind, KeyboardSession session, Request request);
    }

    internal interface INativeWindowKeyboardReceiver
    {
        void Validate(Request request);
        void CheckRecipient(Request request, bool continuingElement = false);
        void RequireFullSelection(Request request);
        NativeWindowKey ResolveKey(ushort key, Request request);
        // Validate the recipient at the point required by its transport.
        // Call ready after the last HWND and queue queries, just before
        // submission. Neither check counts as an entered message.
        void Send(uint message, int value, int data, Action validate, Func<int> ready,
                  bool queued, Action entering);
    }

    internal interface INativeAddressedKeyboardProvider
    {
        INativeWindowKeyboardReceiver Address(Dictionary<string, object> target, string[] within,
                                              string kind, bool pasteChord, Request request);
    }

    internal interface INativeWindowUnicodeText
    {
        bool AcceptsUnicodeText(Request request);
    }

    // Shared hosts can acknowledge WM_CHAR before processing the edit.
    // The final refresh is observational only, never a reason to retry.
    internal interface INativeWindowTextContinuation
    {
        Action ObserveEdit(Request request, bool final);
    }

    // Windowless document ranges use the editor's own selection and a
    // paired Delete, never the HWND edit-control selection messages.
    internal interface INativeWindowRangeReplacement
    {
        bool UsesTextRange { get; }
        void SelectAll(Request request, Action entering);
    }

    internal interface INativeWindowPasteReceiver
    {
        bool EditPaste { get; }
        NativeWindowKey PasteKey(Request request);
        string PastePayload(string text, Request request);
        Func<bool> ObservePaste(Request request);
    }

    internal interface INativeWindowPasteMenu
    {
        NativePasteCommand FindPasteCommand(Request request);
    }

    internal interface INativeWindowSelectionInsert
    {
        NativeSelectionInsertOffer SelectionInsert(INativeAppInsertPinOwner pin, Request request);
    }

    internal interface INativeWindowCommands
    {
        Func<Request, Action> Command(Dictionary<string, object> target, string[] within, string chord, Request request);
    }

    internal interface INativeWindowShortcut
    {
        NativeWindowKey Shortcut(EditorChord key, bool virtualInput, Request request);
    }

    // The owner must release this queue in the same execution request,
    // including a failed preparation, a partial edit or cancellation.
    internal interface INativeWindowActivation
    {
        bool RequiresActivation { get; }
        void Activate(NativeWindowKey key, Request request, Action<string> entering);
        void FinishInput();
    }

    internal interface INativeWindowKeyboardPair
    {
        bool WindowOnly { get; }
        int KeyData(ushort code);
        Action PrepareTabNavigation(NativeWindowKey key, Request request, KeyboardPreparation trace);
        void Reserve(NativeWindowKey key, Request request);
        NativeWindowKey DirectAfterQueueRejection(NativeWindowKey key, Request request);
    }

    internal sealed class NativeWindowKey
    {
        internal ushort Code;
        internal int Data, Modifiers;
        internal string Characters, Mechanism, ModifierDelivery;
        internal bool Queued, CharacterOnly, TemporaryPaste, Accelerator;
        internal bool TabNavigation
        {
            get {
                return Modifiers == QueueModifiers.Control &&
                       (Code == 9 || Code == 0x21 || Code == 0x22 || Code >= '1' && Code <= '9') ||
                       Modifiers == (QueueModifiers.Control | QueueModifiers.Shift) && Code == 9;
            }
        }
        internal uint EditCommand;
        internal uint DownMessage { get { return QueueModifiers.SystemKey(Modifiers) ? 0x104u : 0x100u; } }
        internal uint UpMessage { get { return DownMessage + 1; } }

        internal static string Translation(System.Text.StringBuilder output, int count)
        {
            // ToUnicodeEx can leave a spacing accent for a dead key.
            // Deliver the physical key pair without a spurious WM_CHAR.
            return count > 0 ? output.ToString(0, count) : "";
        }

        internal static NativeWindowKey EditShortcut(ushort modifier, ushort code, int data)
        {
            // The Unicode Edit procedure consumes these control characters.
            // A bare A/Z keydown would be a different, unmodified gesture.
            if (modifier != 17 || code != 'A' && code != 'Z') return null;
            return new NativeWindowKey { CharacterOnly = true, Data = data,
                                         Characters = ((char)(code - 'A' + 1)).ToString() };
        }
    }

    internal static class NativeWindowKeyboard
    {
        const int MessageBudgetMs = 250;

        internal static bool Handles(string kind) { return kind == "insert" || kind == "key" || kind == "replace" || kind == "paste"; }

        internal static object Inspect(INativeWindowKeyboardProvider provider, NativeWriteOperation op,
                                       Dictionary<string, object> target, string[] within, Request r)
        {
            string kind = (string)op.Intent["kind"];
            string reason = null;
            InputAddressUnavailable addressIssue = null;
            var units = new List<object>();
            var prepared = op.VirtualKeyboard ? op.Keyboard.Prepared : null;
            var addressed = provider as INativeAddressedKeyboardProvider;
            bool direct = r.MinimumInput && op.DispatchEvidence && op.DirectedInput && addressed != null;
            bool independentPaste = kind == "paste" && op.DispatchEvidence && op.DirectedInput && addressed != null;
            bool preferMessage = false;
            bool usesPasteKey = false;
            NativePasteCommand menu = null;
            INativeWindowKeyboardReceiver windowShortcut = null;
            try
            {
                if (provider == null)
                    throw new Failure("input_unavailable", "the driver has no window-directed keyboard provider");
                bool app = target["node"] == null && NativeWriteOperation.Same(op.Original, target);
                var commands = provider as INativeWindowCommands;
                Func<Request, Action> command = null;
                if (!direct && kind == "key" && app && commands != null && prepared == null)
                {
                    // Accelerator discovery is a read-only optimization. The
                    // normal keyboard route validates the target independently.
                    command = NativePointerProperty.Optional(() => commands.Command(target, within,
                        Wire.Str(Wire.Object(op.Intent["parameters"]), "key"), r), r);
                }
                var receiver = direct ? addressed.Address(target, within, kind, false, r) :
                                        prepared ?? (app ? op.WindowKeyboardReceiver : null);
                NativeWindowKey shortcut = null;
                if (command == null)
                {
                    if (receiver == null)
                    {
                        receiver = provider.ResolveKeyboard(target, within, kind, op.Keyboard, r);
                        if (app) op.WindowKeyboardReceiver = receiver;
                    }
                    receiver.Validate(r);
                    if (kind == "key") shortcut = Key(receiver, op, r);
                }
                if (kind == "paste")
                {
                    var editor = receiver as INativeWindowPasteReceiver;
                    if (editor == null) throw new Failure("input_unavailable", "the original editor has no addressed paste route");
                    usesPasteKey = editor.PasteKey(r) != null;
                    preferMessage = editor.EditPaste;
                    var commandsOnFrame = receiver as INativeWindowPasteMenu;
                    if (independentPaste && app && !usesPasteKey && !preferMessage && commandsOnFrame != null)
                    {
                        menu = NativePointerProperty.Optional(() => commandsOnFrame.FindPasteCommand(r), r);
                        preferMessage = menu != null;
                    }
                    if (usesPasteKey && !op.DirectedInput)
                        throw new Failure("input_unavailable", "a local paste chord needs the directed input owner");
                    editor.PastePayload(Wire.Str(Wire.Object(op.Intent["parameters"]), "text", true), r);
                }
                var pair = receiver as INativeWindowKeyboardPair;
                if (direct || independentPaste)
                    units.Add(Declare(op, target, within, receiver, null, null, shortcut,
                        family: usesPasteKey ? "pasteKey" : "windowMessages", pasteCommand: menu));
                else if (command == null && pair != null && pair.WindowOnly)
                    windowShortcut = receiver;
                else
                    units.Add(Declare(op, target, within, receiver, command, null, shortcut, provider));
            }
            catch (Exception error)
            {
                r.Check();
                // A missing keyboard address can still leave a selection
                // editor, a value setter, a paste chord or a virtual route.
                if (op.InputTerminated || !NativePointerProperty.ProbeFailure(error)) throw;
                reason = error is Failure ? error.Message : "The keyboard receiver query failed.";
                if (direct && kind != "paste") addressIssue = error as InputAddressUnavailable;
            }

            var extension = provider as INativeVirtualKeyboardProvider;
            // Standard edit controls implement WM_PASTE. A host (including
            // a child HWND) may only process a chord in its input loop.
            // Order the two addresses without running either while probing.
            if (independentPaste && !usesPasteKey)
            {
                var chord = NativePointerProperty.Optional(() =>
                {
                    var candidate = addressed.Address(target, within, kind, true, r);
                    candidate.Validate(r);
                    var editor = candidate as INativeWindowPasteReceiver;
                    return editor != null && editor.PasteKey(r) != null ? candidate : null;
                }, r);
                if (chord != null)
                {
                    units.Insert(preferMessage ? units.Count : 0,
                        Declare(op, target, within, chord, null, null, family: "pasteKey"));
                    reason = null;
                }
            }
            if (!direct && op.VirtualKeyboard && units.Count == 0 && (prepared == null || kind == "key") && extension != null)
            {
                try
                {
                    string key = kind == "key" ? Wire.Str(Wire.Object(op.Intent["parameters"]), "key") : null;
                    // A prepared App range command still needs a fresh offer
                    // from the same receiver. Never prepare a second editor.
                    if (prepared != null) prepared.Validate(r);
                    var offer = extension.InspectVirtual(target, within, kind, key, op.Keyboard, r);
                    if (offer != null && (prepared == null || offer.Document != null && offer.Restore == null))
                    {
                        offer.WindowShortcut = windowShortcut;
                        units.Add(Declare(op, target, within, null, offer.Document, offer, provider: provider));
                        reason = null;
                    }
                }
                catch (Exception error)
                {
                    r.Check();
                    if (op.InputTerminated || !NativePointerProperty.ProbeFailure(error)) throw;
                    reason = error is Failure ? error.Message : "The optional keyboard query failed.";
                }
            }
            // A cold window can restore its own editor. If it cannot, a
            // window shortcut still has the exact original HWND as a target.
            if (windowShortcut != null && units.Count == 0)
            {
                units.Add(Declare(op, target, within, windowShortcut, null, null));
                reason = null;
            }
            var facts = Wire.Obj("kind", "inputContext", "binding", target, "observed", "observation:" + Guid.NewGuid().ToString("N"),
                                 "targetLabel", "Original keyboard target", "identity", "yes", "withinScope", "yes",
                                 "enabled", "unknown", "blockedBy", new string[0], "within", within, "primitives", units,
                                 "input", Wire.Obj("foregroundSurface", null, "keyboardSurface", null, "focusedNode", null,
                                                   "focusAncestors", new string[0], "editor", null, "editorOwner", null,
                                                   "selectionKnown", "unknown", "geometryCurrent", "unknown",
                                                   "windowRoute", units.Count == 0 ? "unknown" : "yes"));
            if (reason != null) facts["unavailableReason"] = reason;
            if (addressIssue != null && units.Count == 0) facts["addressIssue"] = addressIssue.Issue;
            return facts;
        }

        static object Declare(NativeWriteOperation op, Dictionary<string, object> target, string[] within,
                              INativeWindowKeyboardReceiver receiver, Func<Request, Action> command, KeyboardOffer offer,
                              NativeWindowKey shortcut = null, INativeWindowKeyboardProvider provider = null,
                              string family = null, NativePasteCommand pasteCommand = null)
        {
            string kind = (string)op.Intent["kind"];
            var contract = new NativeInputContract {
                Id = "primitive:" + Guid.NewGuid().ToString("N"), Unit = kind == "paste" ? "clipboard_paste" : "key_sequence",
                Supported = true, Target = new Dictionary<string, object>(target), Within = (string[])within.Clone(),
                WindowKeyboard = receiver, WindowCommand = command, VirtualKeyboard = offer,
                AppMessageLoopKey = target["node"] == null && shortcut != null && (shortcut.Accelerator || shortcut.Queued),
                PasteCommand = pasteCommand,
                CommandFallback = command == null ? null : provider,
                Text = kind != "key", Replacement = kind == "replace"
            };
            op.Contracts.Add(contract.Id, contract);
            bool prepare = offer != null && offer.Restore != null;
            var unit = Wire.Obj("id", contract.Id, "unit", contract.Unit, "channel", "keyboard", "globalInput", "no",
                                "supported", "yes", "readiness", prepare ? "no" : "yes",
                                "pending", prepare ? new[] { "receiver" } : new string[0],
                                "backgroundPreparation", prepare ? "yes" : "no",
                                "preparationOptions", prepare ? new[] { "background" } : new string[0]);
            if (family != null) unit["mechanismFamily"] = family;
            else if (offer != null && offer.Document != null || op.VirtualKeyboard && shortcut != null && shortcut.Mechanism != null)
                unit["mechanismFamily"] = "documentCommand";
            else if (prepare || op.VirtualKeyboard && op.Keyboard.Prepared != null) unit["mechanismFamily"] = "virtualRuntime";
            if (contract.Text && (op.IntentEvidence || op.ExactEditor) && target["node"] != null)
                unit["keyboardEditing"] = kind;
            return unit;
        }

        static NativeWindowKey Key(INativeWindowKeyboardReceiver receiver, NativeWriteOperation op, Request r)
        {
            var chord = NativeKeys.Chord((string)Wire.Object(op.Intent["parameters"])["key"]);
            // Only a proven synchronous receiver can borrow modifier state.
            // Posted keys can be consumed after that state has changed.
            var shortcuts = receiver as INativeWindowShortcut;
            var key = EditorChord.From(chord);
            var pair = receiver as INativeWindowKeyboardPair;
            if (pair != null && pair.WindowOnly)
            {
                if (op.Original["node"] != null)
                    throw new Failure("input_unavailable", "the window has no local keyboard receiver for the requested key");
            }
            else if (shortcuts != null && key != null && key.EditorModifiers)
            {
                try
                {
                    var command = shortcuts.Shortcut(key, op.VirtualKeyboard, r);
                    if (command != null) return command;
                }
                catch (InputProbeUnavailable)
                {
                    // No input has entered the optional editor command.
                    // Required lifetime and document queries still apply.
                    r.Check();
                    receiver.Validate(r);
                }
            }
            // A missing editor command says nothing about the application's
            // own bindings. Reserve one synchronous DOWN/UP with the whole
            // modifier state. Never synthesize text for an unknown shortcut.
            if (op.VirtualKeyboard && pair != null && key != null && !key.Plain)
                return new NativeWindowKey {
                    Code = key.Code, Modifiers = key.Modifiers, Characters = "", Accelerator = true,
                    Data = pair.KeyData(key.Code) | (QueueModifiers.SystemKey(key.Modifiers) ? 1 << 29 : 0)
                };
            if (chord.Length != 2 || chord[0].Code == 91 && (!op.VirtualKeyboard || pair == null))
                throw new Failure("input_unavailable", "the recipient cannot isolate this key sequence; use computer.press_key for global input");
            return receiver.ResolveKey(chord[0].Code, r);
        }

        // Use a separate reservation to keep Ctrl out of the payload. A
        // possibly delivered DOWN always owes an UP on the original HWND,
        // including when the user takes over before the next character.
        static void SelectByKey(INativeWindowKeyboardReceiver receiver, NativeWriteOperation op, Request r,
                                Action<NativeWindowKey> activate, Action entered)
        {
            var pair = (INativeWindowKeyboardPair)receiver;
            var select = new NativeWindowKey { Code = 'A', Modifiers = 2, Data = pair.KeyData('A'), Characters = "" };
            activate(select);
            pair.Reserve(select, r);
            bool down = false;
            try
            {
                receiver.Send(select.DownMessage, select.Code, select.Data, () => receiver.CheckRecipient(r), () => {
                    r.Check();
                    op.CheckOwnership();
                    return (int)Math.Max(1, Math.Min(MessageBudgetMs, r.Deadline - Wire.Now));
                }, false, () => { down = true; entered(); });
            }
            finally
            {
                if (down)
                {
                    try
                    {
                        receiver.Send(select.UpMessage, select.Code, select.Data | unchecked((int)0xc0000000),
                                      () => { }, () => 100, false, () => { });
                    }
                    catch { op.Cleanup = "unknown"; throw; }
                }
            }
        }

        internal static void Execute(NativeWriteOperation op, NativeInputContract contract, Request r,
                                     Dictionary<string, object> result, List<string> preparation,
                                     NativePaste.Directed paste = null)
        {
            var receiver = contract.WindowKeyboard;
            Action invoke = null;
            if (contract.WindowCommand != null)
            {
                // Only the read-only lookup may fall through. Once Invoke
                // starts the command could already have run.
                try { invoke = contract.WindowCommand(r); }
                catch (Failure error)
                {
                    if (error.Code != "input_unavailable" || !op.VirtualKeyboard || op.InputTerminated ||
                        contract.CommandFallback == null) throw;
                    r.Check();
                    op.CheckOwnership();
                    receiver = op.Keyboard.Prepared ?? contract.CommandFallback.ResolveKeyboard(
                        contract.Target, contract.Within, "key", op.Keyboard, r);
                }
            }
            if (invoke != null)
            {
                if (op.VirtualKeyboard && op.Keyboard.Prepared != null) op.Keyboard.Prepared.Validate(r);
                bool document = contract.VirtualKeyboard != null;
                var effect = Wire.Obj("stage", "input", "device", "element", "transport", "accessibility",
                                      "mechanism", document ? "UIA.TextPattern/Select" : "UIA.AcceleratorKey/Invoke",
                                      "state", "possible");
                try { op.CheckOwnership(); }
                catch (InputTakenOver stoppedBeforeInvoke)
                {
                    InputProgress.Record(op, result, "command", 1, 0, false, stoppedBeforeInvoke);
                    throw;
                }
                r.Sending();
                op.Dispatched = true;
                result["dispatch"] = "unknown";
                result["impact"] = Wire.Obj("coverage", "complete", "effects", new[] { effect },
                                             "foregroundChanged", "unknown", "clipboardRestoration", "notUsed");
                bool accepted = false;
                try
                {
                    invoke();
                    accepted = true;
                    effect["state"] = "invoked";
                    result["dispatch"] = "dispatched";
                    result["detail"] = document ? "Sent the selection command to the original text range." :
                        "Invoked the original window's unique matching accelerator command.";
                    r.Check();
                }
                catch (Exception error)
                {
                    InputProgress.Record(op, result, "command", 1, accepted ? 1 : 0, !accepted, error);
                    throw;
                }
                InputProgress.Record(op, result, "command", 1, 1, false, null);
                return;
            }
            receiver.Validate(r);
            bool focusOnly = contract.Unit == "prepare_receiver";
            var activation = op.VirtualKeyboard || paste != null || focusOnly ? receiver as INativeWindowActivation : null;
            var range = contract.Replacement ? receiver as INativeWindowRangeReplacement : null;
            bool useRange = range != null && range.UsesTextRange;
            bool preparing = false, prepared = false;
            var focus = new List<string>();
            KeyboardPreparation navigation = null;
            Action returnFocus = null;
            Exception releaseError = null, focusError = null;
            Action<NativeWindowKey> activate = keyToPrepare => {
                if (activation == null || !activation.RequiresActivation) return;
                r.Check();
                op.CheckOwnership();
                // Reserving the input owner and changing application focus
                // are independent. Even a reuse or failed preparation can
                // leave a pair that needs to be closed.
                preparing = true;
                activation.Activate(keyToPrepare, r, mechanism => {
                    r.Effect = true;
                    if (focus.Count == 0) preparation.Add("local keyboard receiver");
                    if (mechanism == "LegacyIAccessible.Select") preparation.Add("document editor focus");
                    focus.Add(mechanism);
                    r.Check();
                    op.CheckOwnership();
                });
                prepared = true;
                op.CheckOwnership();
                receiver.CheckRecipient(r);
            };
            bool attempted = false, pending = false, down = false, upPending = false, selectionDone = false, finished = false;
            bool continuingElement = false;
            Request continuationCheck = r;
            int completed = 0, planned = 0;
            string unitName = "command";
            bool unicodeEntered = false;
            Exception stopped = null;
            NativeWindowKey key = null;
            string cleanup = null;
            Action<uint, int, int> send = (message, value, data) => {
                // DOWN may commit a cell or close a popup. KEYUP belongs
                // to the same native receiver even when logical focus has
                // advanced. Send still enforces its HWND and generation.
                // A character generated for that DOWN can itself edit the
                // document (e.g. Backspace). Only its paired UP is cleanup.
                bool release = down && message == key.UpMessage;
                receiver.Send(message, value, data, () => {
                    if (paste != null && !release) paste.Prepare();
                    else if (!release) receiver.CheckRecipient(continuingElement ? continuationCheck : r, continuingElement);
                }, () => {
                    (continuingElement ? continuationCheck : r).Check();
                    if (paste != null && !release) paste.Check();
                    if (!release && !continuingElement) op.CheckOwnership();
                    return (int)Math.Max(1, Math.Min(MessageBudgetMs, r.Deadline - Wire.Now));
                }, key != null && key.Queued, () => {
                    r.Effect = r.Dispatched = op.Dispatched = true;
                    attempted = pending = true;
                    if (message == 0x0109) unicodeEntered = true;
                    result["dispatch"] = "unknown";
                    if (key != null && message == key.DownMessage) down = true;
                    if (release) { down = false; upPending = true; }
                });
                completed++;
                pending = false;
                upPending = false;
                result["dispatch"] = "dispatched";
            };
            Action finishActivation = () => {
                if (!preparing) return;
                preparing = false;
                try { activation.FinishInput(); }
                catch (Exception error)
                {
                    releaseError = new Failure("execution_unknown", "document input cleanup: " + error.Message);
                    op.RetireWorker(releaseError.Message);
                }
            };
            bool selectionKey = false, selectionKeyDone = false;
            Action selectAll = () => {
                Action entered = () => {
                    r.Effect = true;
                    op.BeginSelection();
                    preparation.Add("selection");
                };
                try
                {
                    if (useRange)
                    {
                        range.SelectAll(r, () => {
                            r.Check();
                            op.CheckOwnership();
                            entered();
                        });
                    }
                    else
                    {
                        receiver.Send(0x00b1, 0, -1, () => receiver.CheckRecipient(r), () => {
                            r.Check();
                            op.CheckOwnership();
                            return (int)Math.Max(1, Math.Min(MessageBudgetMs, r.Deadline - Wire.Now));
                        }, false, entered);
                    }
                    op.SelectionReturned();
                    selectionDone = true;
                    receiver.RequireFullSelection(r);
                    return;
                }
                catch (Failure error)
                {
                    if (error.Code != "input_unavailable" || error is InputTakenOver ||
                        !op.VirtualKeyboard || !(receiver is INativeWindowKeyboardPair)) throw;
                }
                // Selection is preparation, not the edit. An absent range or
                // an unreadable selection must not veto the addressed payload.
                // Isolate Ctrl from the subsequent text (or Delete) reservation.
                r.Check();
                op.CheckOwnership();
                receiver.Validate(r);
                finishActivation();
                if (releaseError != null) throw releaseError;
                SelectByKey(receiver, op, r, activate, () => {
                    op.BeginSelection();
                    selectionKey = r.Effect = true;
                    preparation.Add("selection shortcut");
                });
                op.SelectionReturned();
                selectionKeyDone = true;
                finishActivation();
                if (releaseError != null) throw releaseError;
                r.Check();
                op.CheckOwnership();
                receiver.Validate(r);
                activate(key);
            };
            try
            {
                string text = paste == null && contract.Text ? (string)Wire.Object(op.Intent["parameters"])["text"] : null;
                bool clearRange = useRange && text.Length == 0;
                if (focusOnly)
                {
                    activate(null);
                    if (!prepared) throw new Failure("input_unavailable", "the local editor focus route changed");
                    result["confirmation"] = "confirmed";
                    result["detail"] = "The selected document editor has local keyboard focus.";
                }
                else if (text != null && !clearRange)
                {
                    // Some controls filter WM_CHAR control characters but
                    // implement WM_UNICHAR. Probe once, before selection. A
                    // typed newline must not become a Submit/Return command.
                    bool unicodeBreaks = false;
                    var unicodeText = receiver as INativeWindowUnicodeText;
                    if (unicodeText != null && (text.IndexOf('\r') >= 0 || text.IndexOf('\n') >= 0))
                    {
                        try { unicodeBreaks = unicodeText.AcceptsUnicodeText(r); }
                        catch (InputProbeUnavailable) { r.Check(); }
                    }
                    var starts = op.VirtualKeyboard ? TextBoundary.Starts(text) : null;
                    // A voluntary stop after the first UTF-16 unit should
                    // yield at the next text element. Keep identity checks
                    // and the original hard deadline, including during the
                    // observation between two scalars of the same element.
                    if (starts != null && r.Token.CanBeCanceled)
                        continuationCheck = new Request(System.Threading.CancellationToken.None, 0) { Deadline = r.Deadline };
                    if (text.Length != 0) { planned = text.Length; unitName = "utf16"; activate(null); }
                    else if (contract.Replacement) planned = 1;
                    if (contract.Replacement)
                    {
                        selectAll();
                        if (text.Length == 0) send(0x0303, 0, 0); // WM_CLEAR on the selected text.
                    }
                    var continuation = receiver as INativeWindowTextContinuation;
                    double yieldBy = 0;
                    for (int i = 0; i < text.Length;)
                    {
                        // A grapheme is the normal yield boundary. A shared
                        // host can still hand off its editor after *any*
                        // scalar, including the base of a combining sequence.
                        int scalarEnd = i + (Char.IsSurrogatePair(text, i) ? 2 : 1);
                        continuingElement = starts != null && !starts[i];
                        if (!continuingElement)
                        {
                            r.Check();
                            if (starts != null) yieldBy = Wire.Now + MessageBudgetMs;
                        }
                        else if (Wire.Now >= yieldBy)
                        {
                            // One grapheme can contain arbitrarily many marks.
                            // After one send budget, check at every scalar so
                            // it cannot suppress takeover for the whole call.
                            r.Check();
                            op.CheckOwnership();
                        }
                        Action progress = null;
                        var next = starts != null && scalarEnd < text.Length && !starts[scalarEnd] ? continuationCheck : r;
                        bool final = scalarEnd == text.Length;
                        if (continuation != null)
                            progress = continuation.ObserveEdit(next, final);
                        while (i < scalarEnd)
                        {
                            char unit = text[i++];
                            send(unicodeBreaks && (unit == '\r' || unit == '\n') ? 0x0109u : 0x0102u, unit, 1);
                            continuingElement = op.VirtualKeyboard;
                        }
                        if (final) finished = true;
                        if (progress != null)
                        {
                            try { progress(); }
                            catch (InputObservationUnavailable)
                            {
                                // A filtered character need not change the value.
                                // Refresh the original recipient before continuing,
                                // without replaying the accepted prefix.
                                next.Check();
                                if (!final)
                                {
                                    op.CheckOwnership();
                                    receiver.Validate(next);
                                }
                            }
                        }
                    }
                    if (!attempted) result["confirmation"] = "confirmed";
                }
                else
                {
                    key = clearRange ? receiver.ResolveKey(0x2e, r) : paste == null ? Key(receiver, op, r) : paste.Key;
                    if (key.EditCommand != 0)
                    {
                        planned = 1;
                        send(key.EditCommand, 0, 0);
                    }
                    else
                    {
                        unitName = "keyEvent";
                        planned = key.Characters.Length + (key.CharacterOnly ? 0 : 2);
                        if (!key.CharacterOnly)
                        {
                            activate(key);
                            if (clearRange) selectAll();
                            var pair = receiver as INativeWindowKeyboardPair;
                            if (pair != null)
                            {
                                // Ctrl+PageUp/Down may be resolved as synchronous navigation.
                                // Its transport does not determine whether the frame needs focus.
                                if (key.TabNavigation && op.Original["node"] == null && contract.Target["node"] == null)
                                {
                                    navigation = new KeyboardPreparation(op, r, preparation);
                                    returnFocus = pair.PrepareTabNavigation(key, r, navigation);
                                    r.Check();
                                }
                                op.CheckOwnership();
                                pair.Reserve(key, r);
                            }
                            if (paste != null) paste.Publish();
                            try { send(key.DownMessage, key.Code, key.Data); }
                            catch (DirectedNotSent error)
                            {
                                // Only the sender can disprove DOWN. An accepted
                                // post, timeout or failed UP must never replay it.
                                if (attempted || !key.Queued || pair == null || error.Code != "input_unavailable") throw;
                                r.Check();
                                op.CheckOwnership();
                                var direct = pair.DirectAfterQueueRejection(key, r);
                                if (direct == null) throw;
                                key = direct;
                                planned = 2 + key.Characters.Length;
                                op.CheckOwnership();
                                pair.Reserve(key, r);
                                send(key.DownMessage, key.Code, key.Data);
                            }
                        }
                        foreach (char unit in key.Characters)
                            send(0x102, unit, key.Data);
                        if (!key.CharacterOnly) send(key.UpMessage, key.Code, key.Data | unchecked((int)0xc0000000));
                    }
                }
                finished = true;
                if (!focusOnly)
                    result["detail"] = paste != null ? paste.Observe() : !attempted ? "Empty text required no input." :
                        key != null && key.Queued ? "The original window's input queue accepted the key messages." :
                        "Dispatched the addressed keyboard messages. Read the window to verify their effect.";
                r.Check();
            }
            catch (Exception error)
            {
                stopped = error;
                if (attempted && !finished)
                    result["dispatch"] = pending ? "unknown" : "partial";
                if (upPending) { op.Cleanup = "unknown"; cleanup = "possible"; }
                if (down)
                {
                    // Pair a possibly received DOWN on the same live HWND, even on cancellation.
                    try
                    {
                        receiver.Send(key.UpMessage, key.Code, key.Data | unchecked((int)0xc0000000),
                                      () => { }, () => 100, key.Queued, () => { });
                        cleanup = "invoked";
                    }
                    catch { op.Cleanup = "failed"; cleanup = "possible"; }
                }
                throw;
            }
            finally
            {
                // Reservation can fail after the frame took focus. Pair any
                // pending UP first, then give back only our own temporary focus.
                if (returnFocus != null)
                {
                    try { op.CheckOwnership(); returnFocus(); }
                    catch (InputTakenOver error) { focusError = error; }
                    catch (Exception error)
                    {
                        focusError = error;
                        if (op.Cleanup == "complete") op.Cleanup = "failed";
                    }
                }
                // Release the clipboard while the same input owner still
                // holds its independent backup and this call's reservation.
                if (paste != null) paste.Close(preparation);
                finishActivation();
                if (!focusOnly && (attempted || stopped is InputTakenOver || prepared || focus.Count != 0 ||
                                   selectionKey || returnFocus != null))
                    InputProgress.Record(op, result, unitName, planned, completed, pending,
                                         stopped ?? focusError ?? releaseError, cleanup == "possible");
                var effects = new List<object>();
                for (int i = 0; i < focus.Count; i++)
                    effects.Add(Wire.Obj("stage", "preparation", "device", focus[i] == "SetWindowPos" ? "application" : "focus",
                                         "transport", focus[i] == "LegacyIAccessible.Select" ? "accessibility" : "process",
                                         "mechanism", focus[i], "state", i < focus.Count - 1 || prepared ? "invoked" : "possible"));
                if (navigation != null) effects.AddRange(navigation.Effects);
                if (paste != null) paste.RecordPublication(effects);
                if (preparation.Contains("selection"))
                    effects.Add(Wire.Obj("stage", "preparation", "device", "element",
                                         "transport", useRange ? "accessibility" : "process",
                                         "mechanism", useRange ? "TextRange.Select" : "EM_SETSEL",
                                         "state", selectionDone ? "invoked" : "possible"));
                if (selectionKey) effects.Add(Effect("preparation", "keyboard", "Ctrl+A", selectionKeyDone ? "invoked" : "possible"));
                if (key != null && key.ModifierDelivery != null)
                    effects.Add(Effect("preparation", "keyboard", key.ModifierDelivery, "invoked"));
                if (attempted) effects.Add(Effect("input", "keyboard", key != null && key.Queued ? "PostMessageW" :
                                                  key != null && key.Mechanism != null ? key.Mechanism :
                                                  key != null && key.EditCommand == 0x304 ? "WM_UNDO" :
                                                  key != null && key.EditCommand == 0x454 ? "EM_REDO" :
                                                  key != null && key.CharacterOnly ? "WM_CHAR(control)" :
                                                  unicodeEntered ? "SendMessageTimeoutW (WM_UNICHAR)" : "SendMessageTimeoutW",
                                                  completed > 0 ? "invoked" : "possible"));
                if (cleanup != null) effects.Add(Effect("cleanup", "keyboard", key.UpMessage == 0x105 ? "WM_SYSKEYUP" : "WM_KEYUP", cleanup));
                if (navigation != null && navigation.FocusReturn != null) effects.Add(navigation.FocusReturn);
                if (paste != null) paste.RecordRestoration(effects);
                if (releaseError != null) effects.Add(Effect("cleanup", "keyboard", "document input cleanup", "possible"));
                result["impact"] = Wire.Obj("coverage", "complete", "effects", effects, "foregroundChanged", "unknown",
                                            "clipboardRestoration", paste == null ? "notUsed" : paste.Restoration);
                if (paste != null) paste.Report(result);
            }
            if (focusError != null) throw focusError;
            if (releaseError != null) throw releaseError;
        }

        static object Effect(string stage, string device, string mechanism, string state)
        {
            return Wire.Obj("stage", stage, "device", device, "transport", "process", "mechanism", mechanism, "state", state);
        }
    }
}
