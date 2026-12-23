// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Windows.Automation;

namespace ComputerUse.Windows
{
    // One per negotiated operation. A renewed contract is disposable, but
    // it cannot replace the original document or a prepared local editor.
    internal sealed class KeyboardSession
    {
        internal ScintillaDocument Document;
        internal INativeWindowKeyboardReceiver Prepared;
    }

    internal interface INativeVirtualKeyboardProvider
    {
        KeyboardOffer InspectVirtual(Dictionary<string, object> target, string[] within, string kind, string key,
                                      KeyboardSession session, Request request);
    }

    internal interface INativeWindowKeyboardPreparation
    {
        INativeWindowKeyboardReceiver PrepareReceiver(string kind, bool messageLoopKey, Request request, KeyboardPreparation trace);
    }

    internal interface INativeMenuAccelerator
    {
        Action PrepareAccelerator(NativeInputContract contract, string chord, Request request, KeyboardPreparation trace);
    }

    // A host can acknowledge a focus notification without restoring its
    // editor. Keep separate receipts for the original notification and
    // any subsequent activation, including a lost reply to the latter.
    internal sealed class KeyboardPreparation
    {
        readonly NativeWriteOperation op;
        readonly Request request;
        readonly List<string> preparation;
        internal readonly List<object> Effects = new List<object>();
        internal Dictionary<string, object> FocusReturn;
        internal Action CloseFlyout;
        Dictionary<string, object> last;

        internal KeyboardPreparation(NativeWriteOperation op, Request request, List<string> preparation)
        {
            this.op = op;
            this.request = request;
            this.preparation = preparation;
        }

        internal bool Confirmed { get { return last != null && Equals(last["state"], "invoked"); } }

        internal void CheckOwnership() { op.CheckOwnership(); }

        internal Action PrepareCommand(INativeMenuAccelerator provider, NativeInputContract contract)
        {
            if (provider == null || !contract.AppMessageLoopKey || contract.WindowCommand != null ||
                !NativeWriteOperation.Same(op.Original, contract.Target)) return null;
            var key = Wire.Str(Wire.Object(op.Intent["parameters"]), "key");
            try
            {
                var invoke = provider.PrepareAccelerator(contract, key, request, this);
                if (invoke != null) return invoke;
            }
            catch (Exception error)
            {
                // A lost Expand reply or a stale menu item can leave preparation
                // effects, but the command itself is invoked only after this returns.
                request.Check();
                op.CheckOwnership();
                if (op.InputTerminated || request.Dispatched ||
                    !(error is ElementNotAvailableException || error is COMException ||
                      NativePointerProperty.ProbeFailure(error))) throw;
            }
            // Cleanup must succeed before the original receiver is revalidated.
            ReleaseFlyout();
            return null;
        }

        // Release our menu before trying another header or the original
        // keyboard receiver. A failed cleanup must not be attempted twice.
        internal void ReleaseFlyout()
        {
            var close = CloseFlyout;
            if (close == null) return;
            CloseFlyout = null;
            try { close(); }
            catch (Exception) { op.Cleanup = "unknown"; throw; }
        }

        internal void Finish(Dictionary<string, object> result)
        {
            if (Effects.Count == 0) return;
            object raw;
            if (!result.TryGetValue("impact", out raw))
            {
                result["impact"] = Wire.Obj("coverage", "complete", "effects", Effects,
                    "foregroundChanged", "unknown", "clipboardRestoration", "notUsed");
            }
            else
            {
                var impact = Wire.Object(raw);
                Effects.AddRange(Wire.Array(impact["effects"]));
                impact["effects"] = Effects;
            }
            // An accepted menu command owns any subsequent UI changes.
            if (CloseFlyout == null || Equals(result["dispatch"], "dispatched")) return;
            try { CloseFlyout(); }
            catch (Exception) { op.Cleanup = "unknown"; }
        }

        internal void Enter(string mechanism, bool cleanup = false)
        {
            // Focus return has its own bounded UIA scope, even on cancellation.
            if (!cleanup) request.Check();
            op.CheckOwnership();
            request.Effect = true;
            if (last == null && !preparation.Contains("local keyboard receiver")) preparation.Add("local keyboard receiver");
            last = Wire.Obj("stage", cleanup ? "cleanup" : "preparation", "device", "focus",
                            "transport", mechanism == "LegacyIAccessible.Select" ? "accessibility" : "process",
                            "mechanism", mechanism, "state", "possible");
            if (cleanup) FocusReturn = last;
            else Effects.Add(last);
        }

        internal void Menu(bool expand)
        {
            if (expand) request.Check();
            op.CheckOwnership();
            request.Effect = true;
            if (expand && !preparation.Contains("menu accelerator")) preparation.Add("menu accelerator");
            last = Wire.Obj("stage", expand ? "preparation" : "cleanup", "device", "element",
                            "transport", "accessibility", "mechanism", expand ? "ExpandCollapse.Expand" : "ExpandCollapse.Collapse",
                            "state", "possible");
            Effects.Add(last);
        }

        internal void Acknowledge(bool repositioned = false)
        {
            last["state"] = "invoked";
            if (repositioned)
                Effects.Add(Wire.Obj("stage", "preparation", "device", "application", "transport", "process",
                                     "mechanism", "SetWindowPos", "state", "invoked"));
            op.CheckOwnership();
        }
    }

    // Only the native driver can construct either capability. Restore is a
    // preparation-only step. A new inspection must offer the pinned receiver
    // before its first character or key can be dispatched.
    internal sealed class KeyboardOffer
    {
        internal Func<Request, Action> Document;
        internal INativeWindowKeyboardReceiver WindowShortcut;
        internal Func<Request, KeyboardPreparation, INativeWindowKeyboardReceiver> Restore;

        internal void Prepare(NativeWriteOperation op, Request r, Dictionary<string, object> result,
                              List<string> preparation)
        {
            if (Restore == null || !op.VirtualKeyboard || op.Keyboard.Prepared != null || op.InputTerminated)
                throw new Failure("invalid_request", "no outstanding window keyboard preparation");

            var trace = new KeyboardPreparation(op, r, preparation);
            result["impact"] = Wire.Obj("coverage", "complete", "effects", trace.Effects,
                                        "foregroundChanged", "unknown", "clipboardRestoration", "notUsed");
            try
            {
                INativeWindowKeyboardReceiver pinned;
                try
                {
                    pinned = Restore(r, trace);
                }
                catch (Failure error)
                {
                    // A locally acknowledged restoration may find a button
                    // or another non-editor. Keep the original App HWND.
                    if (error.Code != "input_unavailable" || WindowShortcut == null || !trace.Confirmed) throw;
                    pinned = WindowShortcut;
                }
                if (pinned == null || !trace.Confirmed)
                    throw new Failure("input_unavailable", "the window did not establish a local keyboard receiver");
                pinned.Validate(r);
                op.CheckOwnership();
                op.Keyboard.Prepared = pinned;
                result["confirmation"] = "confirmed";
                result["detail"] = "Restored and checked the original window's local keyboard receiver.";
            }
            catch (InputTakenOver) { op.InputRevoked = true; throw; }
        }
    }
}
