// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;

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
        Dictionary<string, object> last;

        internal KeyboardPreparation(NativeWriteOperation op, Request request, List<string> preparation)
        {
            this.op = op;
            this.request = request;
            this.preparation = preparation;
        }

        internal bool Confirmed { get { return last != null && Equals(last["state"], "invoked"); } }

        internal void CheckOwnership() { op.CheckOwnership(); }

        internal void Include(Dictionary<string, object> result)
        {
            if (Effects.Count == 0) return;
            object raw;
            if (!result.TryGetValue("impact", out raw))
            {
                result["impact"] = Wire.Obj("coverage", "complete", "effects", Effects,
                    "foregroundChanged", "unknown", "clipboardRestoration", "notUsed");
                return;
            }
            var impact = Wire.Object(raw);
            Effects.AddRange(Wire.Array(impact["effects"]));
            impact["effects"] = Effects;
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
