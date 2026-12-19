// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;

namespace ComputerUse.Windows
{
    internal interface INativeWindowPointProvider
    {
        // Resolves the original receiver without consulting the desktop z-order.
        INativeWindowPoint ResolvePoint(Dictionary<string, object> target, string[] within,
                                        Dictionary<string, object> parameters, Request request);
    }

    // A press can belong to an independent owner. Cancellation must never
    // masquerade as a button release over the original command.
    internal interface INativeWindowPair
    {
        void CancelPair();
    }

    // A borrowed capture and its approach are observable even if the
    // requested button or wheel dispatch is later cancelled.
    internal interface INativePointerEntry
    {
        string EntryEffect { get; }
    }

    internal static class NativePointerEntry
    {
        internal static bool Record(List<object> effects, object source)
        {
            var owner = source as INativePointerEntry;
            if (owner == null || owner.EntryEffect == null) return false;
            effects.Insert(0, Wire.Obj("stage", "preparation", "device", "mouse", "transport", "process",
                "mechanism", "SetCapture + WM_MOUSEMOVE", "state", owner.EntryEffect));
            return true;
        }
    }

    internal interface INativeWindowPoint
    {
        // Resample the original binding and geometry before each pair.
        void Refresh(Request request, bool resolveChild = false);
        bool DoubleClicks { get; }
        void Send(uint message, int buttons, int timeout, Action entering);
    }

    internal static class NativeWindowPoint
    {
        internal static void RefreshPoint(NativeInputContract contract, Request request, bool first)
        {
            // A screenshot addresses the window and its pixel. The child found
            // while inspecting it is provisional until input begins. Never
            // retarget a bound element, the second click or a later wheel page.
            var target = contract.Target;
            contract.WindowPoint.Refresh(request, first && target != null &&
                                         target["capture"] != null && target["node"] == null);
        }

        internal static object Inspect(INativeWindowPointProvider provider, NativeWriteOperation op,
                                       Dictionary<string, object> target, string[] within, Request r)
        {
            bool click = Equals(op.Intent["kind"], "click");
            if (provider == null || (click ? !op.ClickV1 : !Equals(op.Intent["kind"], "scroll")))
                throw new Failure("input_unavailable", "no negotiated window-directed pointer is available");
            INativeWindowPoint receiver;
            try
            {
                receiver = (INativeWindowPoint)NativePointerProperty.Read(
                    () => provider.ResolvePoint(target, within, Wire.Object(op.Intent["parameters"]), r), r);
            }
            catch (InputAddressUnavailable conflict)
            {
                r.Check();
                if (!r.MinimumInput || !op.DispatchEvidence || op.InputTerminated) throw;
                var unavailable = Context(target, within, new object[0], "no");
                unavailable["addressIssue"] = conflict.Issue;
                unavailable["unavailableReason"] = conflict.Message;
                return unavailable;
            }
            if (receiver == null)
                throw new Failure("input_unavailable", "the original window did not expose an addressable point");
            var contract = new NativeInputContract {
                Id = "primitive:" + Guid.NewGuid().ToString("N"), Unit = "pointer_sequence", Supported = true,
                Target = new Dictionary<string, object>(target), Within = (string[])within.Clone(), WindowPoint = receiver,
                Click = click ? new NativeClickOffer("windows.windowMessage", "pointer", "surface_pointer", "ready", null, new string[0]) : null
            };
            return Offer(op, contract, r);
        }

        internal static object Offer(NativeWriteOperation op, NativeInputContract contract, Request r)
        {
            op.Contracts.Add(contract.Id, contract);
            var primitive = Wire.Obj("id", contract.Id, "unit", contract.Unit, "channel", "pointer", "globalInput", "no",
                                     "supported", "yes", "readiness", "yes", "pending", new string[0],
                                     "backgroundPreparation", "no");
            if (contract.Click != null) primitive["click"] = contract.Click.WireValue();
            else primitive["preparationOptions"] = new string[0];
            var captured = contract.Click == null || r.MinimumInput ? null : NativeCapturedPointClick.Offer(op, contract, r);
            var offers = captured == null ? new[] { primitive } : new[] { captured, primitive };
            return Context(contract.Target, contract.Within, offers, "yes");
        }

        static Dictionary<string, object> Context(Dictionary<string, object> target, string[] within,
                                                  object[] offers, string pointerRoute)
        {
            return Wire.Obj("kind", "inputContext", "binding", target, "observed", "observation:" + Guid.NewGuid().ToString("N"),
                            "targetLabel", "Original window point", "identity", "yes", "withinScope", "yes",
                            "enabled", "unknown", "blockedBy", new string[0], "within", within, "primitives", offers,
                            "input", Wire.Obj("foregroundSurface", null, "keyboardSurface", null, "focusedNode", null,
                                              "focusAncestors", new string[0], "editor", null, "editorOwner", null,
                                              "selectionKnown", "unknown", "geometryCurrent", "yes", "windowRoute", "yes",
                                              "pointerRoute", pointerRoute));
        }

    }
}
