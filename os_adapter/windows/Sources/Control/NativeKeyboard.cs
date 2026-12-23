// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;

namespace ComputerUse.Windows
{
    internal static class NativeKeys
    {
        static readonly Dictionary<string, ushort> Known =
            new Dictionary<string, ushort> { { "Return", 13 },
                                             { "Tab", 9 },
                                             { "Escape", 27 },
                                             { "BackSpace", 8 },
                                             { "Delete", 46 },
                                             { "Insert", 45 },
                                             { "Apps", 93 },
                                             { "space", 32 },
                                             { "Left", 37 },
                                             { "Right", 39 },
                                             { "Up", 38 },
                                             { "Down", 40 },
                                             { "Home", 36 },
                                             { "End", 35 },
                                             { "Page_Up", 33 },
                                             { "Page_Down", 34 },
                                             // Win32 OEM keys; characters still depend on the host layout.
                                             { "-", 0xBD },
                                             { "=", 0xBB },
                                             { "[", 0xDB },
                                             { "]", 0xDD },
                                             { "\\", 0xDC },
                                             { ";", 0xBA },
                                             { "'", 0xDE },
                                             { ",", 0xBC },
                                             { ".", 0xBE },
                                             { "/", 0xBF },
                                             { "`", 0xC0 } };
        // The input owner verifies the same primary-key domain as the
        // parser. Which shortcuts have an effect belongs to the receiver.
        internal static bool IsPrimary(int code)
        {
            return code >= '0' && code <= '9' || code >= 'A' && code <= 'Z' ||
                   code >= 112 && code <= 135 || Known.ContainsValue((ushort)code);
        }

        // AcceleratorKey is optional. A provider may use a different
        // spelling or omit the menu entirely. Neither prevents key delivery.
        internal static string Accelerator(string key, bool realizeMenu = false)
        {
            if (key.IndexOf('+') < 0) return null;
            var chord = EditorChord.From(Chord(key));
            if (chord == null) return null;
            // A published accelerator needs no preparation. Only a command
            // chord can justify opening menus to discover an unpublished one.
            if (realizeMenu && ((chord.Modifiers & QueueModifiers.Super) != 0 ||
                !chord.Control && (chord.Modifiers & QueueModifiers.Alt) == 0 ||
                !EditorChord.IsPrintable(chord.Code) && (chord.Code < 112 || chord.Code > 135))) return null;
            string primary = key.Substring(key.LastIndexOf('+') + 1);
            switch (primary)
            {
                case "Page_Up": primary = "Page Up"; break;
                case "Page_Down": primary = "Page Down"; break;
                case "Return": primary = "Enter"; break;
                case "BackSpace": primary = "Backspace"; break;
                default: primary = Char.ToUpperInvariant(primary[0]) + primary.Substring(1); break;
            }
            return (chord.Control ? "Ctrl+" : "") +
                   ((chord.Modifiers & QueueModifiers.Alt) != 0 ? "Alt+" : "") +
                   (chord.Shift ? "Shift+" : "") +
                   ((chord.Modifiers & QueueModifiers.Super) != 0 ? "Win+" : "") + primary;
        }

        // Validate the entire chord before any focus preparation or key down.
        internal static NativeKeyEvent[] Chord(string key)
        {
            if (key.Length > 128)
                throw new Failure("invalid_request", "key chord is too long");
            var parts = key.Split('+');
            string last = parts.Last();
            ushort code;
            if (key == "super" || key == "ctrl" || key == "alt" || key == "shift")
                code = (ushort)(key == "super" ? 91 : key == "ctrl" ? 17 : key == "shift" ? 16 : 18);
            else if (!Known.TryGetValue(last, out code))
            {
                int number;
                if (last.Length == 1 && (last[0] >= 'a' && last[0] <= 'z' || last[0] >= '0' && last[0] <= '9'))
                    code = (ushort)Char.ToUpperInvariant(last[0]);
                else if (last.StartsWith("F") && Int32.TryParse(last.Substring(1), out number) && number >= 1 &&
                         number <= 24 && last == "F" + number)
                    code = (ushort)(111 + number);
                else
                    throw new Failure("invalid_request", "unsupported key " + last);
            }

            var modifiers = new List<ushort>();
            foreach (string part in parts.Take(parts.Length - 1))
            {
                ushort modifier = part == "ctrl"    ? (ushort)17
                                  : part == "shift" ? (ushort)16
                                  : part == "alt"   ? (ushort)18
                                  : part == "super" ? (ushort)91
                                                    : (ushort)0;
                if (modifier == 0 || modifiers.Contains(modifier))
                    throw new Failure("invalid_request", "unsupported or duplicate modifier");
                modifiers.Add(modifier);
            }

            return modifiers.Select(m => new NativeKeyEvent(m, false))
                .Concat(new[] { new NativeKeyEvent(code, false), new NativeKeyEvent(code, true) })
                .Concat(modifiers.AsEnumerable().Reverse().Select(m => new NativeKeyEvent(m, true)))
                .ToArray();
        }
    }

    // Declared keyboard units. No native fallback policy, target
    // search, activation during dispatch, or restoration of previous foreground.
    internal sealed class NativeKeyboard
    {
        readonly INativeKeyboardProvider provider;
        readonly INativeKeyboardTextProvider textProvider;
        readonly INativeClipboardProvider clipboard;
        readonly NativePreparePipeline preparationPipeline;
        internal bool SupportsText
        {
            get {
                return textProvider != null;
            }
        }

        internal bool SupportsPaste
        {
            get {
                return SupportsText && clipboard != null;
            }
        }

        internal NativeKeyboard(INativeKeyboardProvider provider, INativeClipboardProvider clipboard = null)
        {
            this.provider = provider;
            textProvider = provider as INativeKeyboardTextProvider;
            this.clipboard = clipboard;
            preparationPipeline = new NativePreparePipeline(provider, Guard);
        }

        internal void ValidateIntent(Dictionary<string, object> intent)
        {
            string kind = (string)intent["kind"];
            var p = Wire.Object(intent["parameters"]);
            if (kind == "focus")
                Wire.Keys(p, "");
            else if (kind == "key")
            {
                Wire.Keys(p, "key");
                NativeKeys.Chord(Wire.Str(p, "key"));
            }
            else if (SupportsText && (kind == "insert" || kind == "replace"))
            {
                Wire.Keys(p, "text");
                NativeText.Validate(Wire.Str(p, "text", true));
            }
            else if (SupportsPaste && kind == "paste")
            {
                Wire.Keys(p, "text");
                NativePaste.Validate(Wire.Str(p, "text", true));
            }
            else
                throw new Failure("unsupported_operation", "this keyboard unit supports focus and key intents");
        }

        static string Unit(NativeWriteOperation operation)
        {
            string kind = (string)operation.Intent["kind"];
            return kind == "focus" ? "prepare_receiver" : kind == "paste" ? "clipboard_paste" : "key_sequence";
        }
        internal object Inspect(NativeWriteOperation operation, Dictionary<string, object> target, string[] within,
                                Request r)
        {
            ValidateIntent(operation.Intent);
            operation.Bind(target, within);
            string inputKind = (string)operation.Intent["kind"];
            if (NativeWindowKeyboard.Handles(inputKind))
                return NativeWindowKeyboard.Inspect(provider as INativeWindowKeyboardProvider, operation, target, within, r);
            bool directed = operation.DirectedInput && inputKind == "focus" && target["node"] != null;
            var focus = directed ? provider as INativeAddressedFocus : null;
            var state = directed
                ? (r.MinimumInput && focus != null ? null :
                    NativePointerProperty.Optional(() => provider.Read(target, within, r), r)) ?? new NativeKeyboardState()
                : provider.Read(target, within, r);
            r.Check();
            // A covered document can focus its own editor without activating
            // the desktop. Bind that preparation to the original Element.
            INativeWindowKeyboardReceiver local = null;
            var windows = provider as INativeWindowKeyboardProvider;
            if (directed && windows != null && !state.Foreground && !state.Ready && !r.MinimumInput)
            {
                local = NativePointerProperty.Optional(() =>
                {
                    var candidate = windows.ResolveKeyboard(target, within, inputKind, null, r);
                    var activation = candidate as INativeWindowActivation;
                    if (activation == null || !activation.RequiresActivation) return null;
                    candidate.Validate(r);
                    return candidate;
                }, r);
            }
            bool address = local == null && focus != null && !state.Ready;
            bool supported = address || local != null || target["node"] == null || state.Focusable == true || state.Focused || state.LocalFocus;
            var contract = new NativeInputContract { Id = "primitive:" + Guid.NewGuid().ToString("N"),
                                                     Unit = Unit(operation),
                                                     Target = new Dictionary<string, object>(target),
                                                     Within = (string[])within.Clone(),
                                                     Role = state.Role, WindowKeyboard = local,
                                                     Supported = supported,
                                                     Text = false };
            if (address)
                contract.FocusCall = request => focus.ResolveFocus(contract.Target, contract.Within, request);
            operation.Contracts.Add(contract.Id, contract);
            var pending = new List<string>();
            // A provider's disabled hint can rule out its SetFocus route.
            // The directed receiver independently checks its window and
            // must still establish focus on the original editor.
            if (state.Enabled != true && local == null && !address)
                pending.Add("enabled");
            if (!state.Foreground && !state.LocalFocus)
                pending.Add("receiver");
            if (!state.LocalFocus && state.Foreground && (!state.WindowRoute || !state.Focused))
                pending.Add("receiver");
            const string globalInput = "no";
            bool ready = supported && state.Ready;
            bool canFocusHere = address || local != null || state.Foreground && state.Focusable == true;
            string[] preparations = !supported || state.Enabled != true && local == null && !address ? new string[0]
                : ready ? (inputKind == "focus" ? new[] { "background" } : new string[0])
                : canFocusHere ? new[] { "background" } : new string[0];
            var primitive = Wire.Obj("id", contract.Id, "unit", contract.Unit, "channel", "keyboard", "globalInput", globalInput, "supported",
                                 supported ? "yes" : "no", "readiness",
                                 ready ? "yes" : "no", "pending", pending, "preparationOptions", preparations,
                                 "backgroundPreparation", canFocusHere ? "yes" : "no");
            if (address) primitive["mechanismFamily"] = "localFocus";
            return Wire.Obj(
                "kind", "inputContext", "binding", new Dictionary<string, object>(target), "observed",
                "observation:" + Guid.NewGuid().ToString("N"), "targetLabel",
                String.IsNullOrWhiteSpace(state.Label) ? "Native keyboard target" : state.Label, "identity", "yes",
                "withinScope", "yes", "enabled",
                state.Enabled == true    ? "yes"
                : state.Enabled == false ? "no"
                                         : "unknown",
                "blockedBy", new string[0], "nativeRole", state.Role, "actionsComplete", false, "within", within,
                "primitives",
                new[] { primitive },
                "input",
                Wire.Obj("foregroundSurface", state.Foreground ? target["surface"] : null, "keyboardSurface",
                         state.WindowRoute ? target["surface"] : null, "focusedNode",
                         state.Focused ? state.FocusedNode ?? target["node"] : null, "focusAncestors",
                         state.Focused && state.EditorOwner != null ? new[] { state.EditorOwner } : new string[0],
                         "editor", state.EditorNode, "editorOwner", state.EditorOwner, "selectionKnown", "unknown",
                         "geometryCurrent", "unknown", "windowRoute", state.WindowRoute ? "yes" : "no"));
        }

        internal static bool Ready(NativeKeyboardState state, bool replacement)
        {
            return state.Ready && (!replacement || state.TextSelection);
        }

        internal NativeKeyboardState Guard(NativeInputContract contract, Request r, bool preparing = false)
        {
            var state = provider.Read(contract.Target, contract.Within, r, contract.Text);
            r.Check();
            if (!NativeBinding.IsGlobal(contract.Target))
                NativeKeyboardStateChecks.Validate(contract, state, preparing);
            return state;
        }

        internal INativeGlobalKeyboardAuthority RequireGlobalInput()
        {
            var authority = provider as INativeGlobalKeyboardAuthority;
            if (authority == null)
                throw new Failure("invalid_request", "object keyboard has no desktop input channel");
            authority.RequireGlobalInput();
            return authority;
        }

        internal void SendBatch(NativeWriteOperation operation, NativeKeyEvent[] events, Request r,
                                Dictionary<string, object> result, Action guard)
        {
            if (!NativeBinding.IsGlobal(operation.Original))
                throw new Failure("invalid_request", "desktop key batches require an explicit Computer operation");
            var desktop = RequireGlobalInput();
            provider.RequireIdle(events, r);
            // A foreground UIA query can run application callbacks. Check clipboard
            // ownership and the pinned sequence after those callbacks, next to SendInput.
            if (operation.CheckReceiver != null) operation.CheckReceiver();
            guard();
            events = DesktopKeyBatch.Owned(events, desktop.Held);
            bool priorInput = operation.Dispatched, priorEffect = r.Effect, priorRequestInput = r.Dispatched;
            r.Sending();
            operation.Dispatched = true;
            result["dispatch"] = "unknown";
            int? accepted = null;
            try
            {
                int sent = r.SystemInput.Send("input", events.Length, () => desktop.Send(events));
                if (sent >= 0 && sent <= events.Length)
                    accepted = sent;
                if (sent == 0)
                {
                    operation.Dispatched = priorInput;
                    r.Effect = priorEffect;
                    r.Dispatched = priorRequestInput;
                    result["dispatch"] = priorInput ? "partial" : "notDispatched";
                }
                else if (sent > 0 && sent < events.Length)
                    result["dispatch"] = "partial";
                if (sent != events.Length)
                    throw new Failure(sent == 0 && !priorInput ? "input_unavailable" : "execution_unknown",
                                      "SendInput accepted " + sent + "/" + events.Length +
                                          " events; input was not replayed");
                result["dispatch"] = "dispatched";
            }
            finally
            {
                if (accepted != events.Length)
                {
                    var held = new List<NativeKeyEvent>();
                    foreach (var e in events.Take(accepted ?? events.Length))
                    {
                        if (!e.Up)
                            held.Add(e);
                        else if (accepted.HasValue)
                        {
                            int index = held.FindLastIndex(key => key.Code == e.Code && key.Unicode == e.Unicode);
                            if (index >= 0)
                                held.RemoveAt(index);
                        }
                    }
                    var releases = held.AsEnumerable().Reverse().Select(e => { e.Up = true; return e; }).ToArray();
                    try
                    {
                        if (releases.Length != 0 &&
                            r.SystemInput.Send("cleanup", releases.Length, () => desktop.Send(releases)) != releases.Length)
                            operation.Cleanup = "failed";
                    }
                    catch
                    {
                        operation.Cleanup = "failed";
                    }
                }
            }
        }

        static void DispatchFocus(NativeWriteOperation operation, NativeInputContract contract, Request r,
                                  Dictionary<string, object> result)
        {
            operation.CheckOwnership();
            var call = contract.FocusCall(r);
            r.Check();
            operation.CheckOwnership();
            if (call.Send == null)
            {
                result["confirmation"] = "confirmed";
                result["detail"] = "The original element already has local keyboard focus.";
                return;
            }
            var effect = Wire.Obj("stage", "input", "device", "focus", "transport",
                call.Mechanism == "UIA.SetFocus" || call.Mechanism == "LegacyIAccessible.Select" ? "accessibility" : "process",
                "mechanism", call.Mechanism, "state", "possible");
            result["impact"] = Wire.Obj("coverage", "complete", "foregroundChanged", "unknown",
                "effects", new[] { effect }, "clipboardRestoration", "notUsed");
            r.Sending();
            operation.Dispatched = true;
            result["dispatch"] = "unknown";
            call.Send();
            result["dispatch"] = "dispatched";
            effect["state"] = "invoked";
            result["detail"] = "Dispatched a focus request to the original element. Keyboard focus is unconfirmed.";
        }

        internal object Execute(NativeWriteOperation operation, Dictionary<string, object> command, Request r)
        {
            var target = Wire.Object(command["target"]);
            var preparation = new List<string>();
            var result =
                Wire.Obj("target", new Dictionary<string, object>(target), "dispatch", "notDispatched", "detail",
                         "No requested keyboard input dispatched.", "preparation", preparation, "confirmation",
                         "unavailable", "cleanup", "complete", "errorCode", null, "retryReason", null, "context", null);
            bool global = NativeBinding.IsGlobal(target);
            try
            {
                NativeInputContract contract;
                if (global)
                {
                    // Global input binds the session and intent at begin. It has no
                    // object offer; the live desktop is sampled only at dispatch.
                    contract = new NativeInputContract { Unit = Unit(operation), Target = target, Within = new string[0],
                                                         Text = (string)operation.Intent["kind"] != "key" };
                }
                else if (!operation.Contracts.TryGetValue((string)command["primitiveId"], out contract) ||
                         !contract.Supported || contract.Unit != Unit(operation) ||
                         !NativeWriteOperation.Same(contract.Target, target))
                    throw new Failure("stale_target", "the keyboard contract expired or belongs to another target");
                bool preparing = (string)command["kind"] == "prepare_receiver";
                if (!global && !preparing && ((string)command["kind"] != contract.Unit || contract.Unit == "prepare_receiver" ||
                                   (bool)command["foreground"]))
                    throw new Failure("invalid_request",
                                      "keyboard dispatch cannot activate a window or change its unit");
                ValidateIntent(operation.Intent);
                if (!global && NativeWindowKeyboard.Handles((string)operation.Intent["kind"]))
                {
                    bool restore = contract.VirtualKeyboard != null && contract.VirtualKeyboard.Restore != null;
                    if (preparing != restore || (bool)command["foreground"] ||
                        !restore && contract.WindowKeyboard == null && contract.WindowCommand == null)
                        throw new Failure("input_unavailable", "object keyboard input requires a window-directed contract");
                    if (restore) contract.VirtualKeyboard.Prepare(operation, r, result, preparation);
                    else
                    {
                        var trace = new KeyboardPreparation(operation, r, preparation);
                        try
                        {
                            var local = contract.WindowKeyboard as INativeWindowKeyboardPreparation;
                            if (local != null && NativeWriteOperation.Same(operation.Original, target))
                                contract.WindowKeyboard = local.PrepareReceiver((string)operation.Intent["kind"],
                                                                                contract.AppMessageLoopKey, r, trace);
                            if (contract.Unit == "clipboard_paste")
                                NativePaste.SendDirected(clipboard, operation, contract, r, result, preparation);
                            else NativeWindowKeyboard.Execute(operation, contract, r, result, preparation,
                                accelerator: trace.PrepareCommand(provider as INativeMenuAccelerator, contract));
                        }
                        finally { trace.Finish(result); }
                    }
                }
                else if (global && contract.Text && !Equals(operation.Intent["kind"], "replace") &&
                    ((string)Wire.Object(operation.Intent["parameters"])["text"]).Length == 0)
                {
                    result["confirmation"] = "confirmed";
                    result["detail"] = "Empty text; no input, clipboard change or focus preparation was needed.";
                }
                else if (preparing)
                {
                    if ((bool)command["foreground"] || contract.Unit != "prepare_receiver")
                        throw new Failure("input_unavailable", "object focus does not activate another window");
                    if (contract.FocusCall != null)
                        DispatchFocus(operation, contract, r, result);
                    else if (contract.WindowKeyboard != null)
                        NativeWindowKeyboard.Execute(operation, contract, r, result, preparation);
                    else if (preparationPipeline.Run(contract, r, preparation))
                    {
                        result["confirmation"] = "confirmed";
                        result["detail"] = "The selected receiver is ready for keyboard input.";
                    }
                    else
                    {
                        result["errorCode"] = "input_unavailable";
                        result["retryReason"] = "preparationUnavailable";
                        result["detail"] =
                            "Preparation did not establish the selected keyboard receiver; no requested key was sent.";
                    }
                }
                else
                {
                    if (!global) throw new Failure("invalid_request", "global keyboard input requires a Computer command");
                    if (contract.Unit == "clipboard_paste")
                    {
                        var state = Guard(contract, r);
                        if (!state.Ready)
                            throw new Failure("input_unavailable", "the foreground paste recipient is not ready");
                        var sequence = textProvider.BeginSequence(state, r);
                        NativePaste.SendGlobal(this, clipboard, operation, r, result, preparation,
                                               () =>
                                               {
                                                   if (operation.CheckReceiver != null) operation.CheckReceiver();
                                                   sequence.Validate(r);
                                               });
                    }
                    else if (contract.Text)
                    {
                        bool replace = Equals(operation.Intent["kind"], "replace");
                        if (replace)
                        {
                            SendBatch(operation, NativeKeys.Chord("ctrl+a"), r, result, r.Check);
                            result["dispatch"] = "partial";
                        }
                        if (replace && Equals(Wire.Object(operation.Intent["parameters"])["text"], ""))
                        {
                            SendBatch(operation, NativeKeys.Chord("BackSpace"), r, result, r.Check);
                            result["detail"] = "Select-all and Backspace sent to the foreground control.";
                        }
                        else NativeTypedText.Send(this, textProvider, operation, contract, r, result, preparation);
                    }
                    else
                    {
                        string key = (string)Wire.Object(operation.Intent["parameters"])["key"];
                        var events = NativeKeys.Chord(key);
                        SendBatch(operation, events, r, result,
                                  () =>
                                  {
                                      if (!Guard(contract, r).Ready)
                                          throw new Failure(
                                              "input_unavailable",
                                              "the selected control or working window is not the keyboard receiver");
                                  });
                        result["detail"] = "Key sequence sent; read to verify its effect.";

                    }

                    r.Check(); // Return/Escape may have legitimately closed the target.
                }
            }
            catch (Exception error)
            {
                var desktopCleanup = error as NativeDesktopCleanupFailure;
                if (desktopCleanup != null)
                    operation.RetireWorker(desktopCleanup.Reason);
                var failure = NativeAppInsertRecipientFailure.FailureForClassification(
                    error as Failure ?? (desktopCleanup == null ? null : desktopCleanup.OriginalFailure));
                result["errorCode"] = failure != null        ? failure.Code
                                      : operation.Dispatched ? "execution_unknown"
                                                             : "input_unavailable";
                result["detail"] =
                    String.IsNullOrWhiteSpace(error.Message) ? "Native keyboard operation failed." : error.Message;
                if (!global && operation.RouteUnavailable(error, (string)result["errorCode"]) &&
                    !preparation.Contains("clipboard"))
                    result["retryReason"] =
                        (string)command["kind"] == "prepare_receiver" ? "preparationUnavailable" : "routeUnavailable";
            }

            result["cleanup"] = operation.Cleanup;
            if (operation.Cleanup != "complete")
            {
                result["retryReason"] = null;
                result["errorCode"] = result["errorCode"] ?? "execution_unknown";
                result["detail"] = (string)result["detail"] +
                                   " Input or clipboard cleanup could not be confirmed; reconnect before more input.";
            }

            return result;
        }
    }
}
