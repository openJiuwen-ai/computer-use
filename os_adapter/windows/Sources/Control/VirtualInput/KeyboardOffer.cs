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

    // Only the native driver can construct either capability. Restore is a
    // preparation-only step. A new inspection must offer the pinned receiver
    // before its first character or key can be dispatched.
    internal sealed class KeyboardOffer
    {
        internal Func<Request, Action> Document;
        internal INativeWindowKeyboardReceiver WindowShortcut;
        internal Func<Request, Action, Action, INativeWindowKeyboardReceiver> Restore;

        internal void Prepare(NativeWriteOperation op, Request r, Dictionary<string, object> result,
                              List<string> preparation)
        {
            if (Restore == null || !op.VirtualKeyboard || op.Keyboard.Prepared != null || op.InputTerminated)
                throw new Failure("invalid_request", "no outstanding window keyboard preparation");

            var effect = Wire.Obj("stage", "preparation", "device", "focus", "transport", "process",
                                  "mechanism", "WM_SETFOCUS", "state", "notInvoked");
            result["impact"] = Wire.Obj("coverage", "complete", "effects", new[] { effect },
                                        "foregroundChanged", "unknown", "clipboardRestoration", "notUsed");
            try
            {
                INativeWindowKeyboardReceiver pinned;
                try
                {
                    pinned = Restore(r, () => {
                        r.Check();
                        op.CheckOwnership();
                        r.Effect = true;
                        // A lost acknowledgement cannot start another restoration.
                        op.InputRevoked = true;
                        preparation.Add("local keyboard receiver");
                        effect["state"] = "possible";
                    }, () => {
                        effect["state"] = "invoked";
                        op.CheckOwnership();
                    });
                }
                catch (Failure error)
                {
                    // A locally acknowledged restoration may find a button
                    // or another non-editor. Keep the original App HWND.
                    if (error.Code != "input_unavailable" || WindowShortcut == null ||
                        !Equals(effect["state"], "invoked")) throw;
                    pinned = WindowShortcut;
                }
                if (pinned == null || !op.InputRevoked || !Equals(effect["state"], "invoked"))
                    throw new Failure("input_unavailable", "the window did not establish a local keyboard receiver");
                pinned.Validate(r);
                op.CheckOwnership();
                op.Keyboard.Prepared = pinned;
                op.InputRevoked = false;
                result["confirmation"] = "confirmed";
                result["detail"] = "Restored and checked the original window's local keyboard receiver.";
            }
            catch (InputTakenOver) { op.InputRevoked = true; throw; }
        }
    }
}
