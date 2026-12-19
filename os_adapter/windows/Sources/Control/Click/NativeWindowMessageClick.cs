// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;

namespace ComputerUse.Windows
{
    internal static class NativeWindowMessageClick
    {
        internal const string Mechanism = "SendMessageTimeoutW";
        internal static bool IsMessage(string mechanism)
        {
            return mechanism == Mechanism || mechanism == "PostMessageW";
        }
        internal static void Execute(NativeWriteOperation op, NativeInputContract contract, Request r,
                                     Dictionary<string, object> receipt)
        {
            var p = Wire.Object(op.Intent["parameters"]);
            string button = p.ContainsKey("button") ? (string)p["button"] : "left";
            int count = p.ContainsKey("count") ? Convert.ToInt32(p["count"]) : 1;
            uint down = button == "left" ? 0x201u : button == "right" ? 0x204u : 0x207u;
            int pressed = button == "left" ? 1 : button == "right" ? 2 : 16;
            var receiver = contract.WindowPoint;
            var effects = new List<object>();
            bool needsRelease = false, releaseInFlight = false;
            string transport = Mechanism;
            try
            {
                for (int i = 0; i < count; i++)
                {
                    op.CheckOwnership();
                    NativeWindowPoint.RefreshPoint(contract, r, i == 0);
                    // Send may take local capture and deliver an approach MOVE
                    // before its requested-input callback.
                    op.CheckOwnership();
                    uint press = i == 1 && receiver.DoubleClicks ? down + 2 : down;
                    receiver.Send(press, pressed, Timeout(r), () => {
                        op.CheckOwnership();
                        if (PointerDelivery.Queued(receiver)) transport = "PostMessageW";
                        op.Click.BeginCall(r, transport, 1);
                        needsRelease = true;
                    });
                    op.Click.Returned(1, 1, r);
                    op.CheckOwnership();
                    receiver.Send(down + 1, 0, Timeout(r), () => {
                        op.CheckOwnership();
                        op.Click.BeginCall(r, transport, 1);
                        // An ambiguous UP may already have fired Click. Never send it twice.
                        needsRelease = false;
                        releaseInFlight = true;
                    });
                    releaseInFlight = false;
                    op.Click.Returned(1, 1, r);
                }
                op.Click.Completed();
                receipt["detail"] = transport == Mechanism
                    ? "The original window processed the requested mouse button messages."
                    : "The original window's queue accepted the button messages. Application outcome unverified.";
            }
            catch (DirectedNotSent)
            {
                // Only this event was refused. An earlier DOWN still needs
                // cancellation and any completed clicks remain completed.
                if (op.Click.CallInFlight) op.Click.NotSent(r);
                throw;
            }
            finally
            {
                NativePointerEntry.Record(effects, receiver);
                if (op.Click.CallEntered)
                    effects.Add(Effect("input", op.Click.CallInFlight ? "possible" : "invoked", transport));
                PointerDelivery.Record(effects, receiver);
                // After an uncertain UP only the original pair owner can
                // confirm its cancellation. Preserve the delivery uncertainty.
                var owned = receiver as INativeWindowPair;
                if (releaseInFlight && owned == null) op.Cleanup = "unknown";
                else if (needsRelease || releaseInFlight)
                {
                    var cleanup = owned != null ? "DirectedInput.Cancel" : Mechanism;
                    try
                    {
                        if (owned != null) owned.CancelPair();
                        else receiver.Send(down + 1, 0, 100, () => { });
                        effects.Add(Effect("cleanup", "invoked", cleanup));
                    }
                    catch { op.Cleanup = "failed"; effects.Add(Effect("cleanup", "possible", cleanup)); }
                }
                receipt["impact"] = Wire.Obj("coverage", "complete", "effects", effects, "foregroundChanged", "unknown",
                                             "clipboardRestoration", "notUsed");
            }
        }
        static object Effect(string stage, string state, string mechanism = Mechanism)
        {
            return Wire.Obj("stage", stage, "device", "mouse", "transport", "process", "mechanism", mechanism, "state", state);
        }
        static int Timeout(Request r) { return Math.Max(1, (int)Math.Min(500, r.Deadline - Wire.Now)); }
    }
}
