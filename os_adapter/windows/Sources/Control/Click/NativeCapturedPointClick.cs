// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;

namespace ComputerUse.Windows
{
    internal interface INativeCapturedClick : INativeWindowPoint
    {
        NativeCapturedAction DefaultClick(Request request);
    }

    internal sealed class NativeCapturedAction
    {
        internal const string EmptyEditor = "IAccessible.accDoDefaultAction";
        internal readonly string Name;
        internal readonly bool MenuItem;
        internal readonly Action Invoke;
        internal readonly Action<Action<string>> Prepare;
        internal readonly Action<NativeWriteOperation, Request, Dictionary<string, object>> DispatchMenu;

        internal NativeCapturedAction(string name, Action<NativeWriteOperation, Request, Dictionary<string, object>> menu)
        {
            Name = name;
            DispatchMenu = menu;
        }

        internal NativeCapturedAction(string name, Action invoke, Action<Action<string>> prepare = null, bool menuItem = false)
        {
            Name = name;
            MenuItem = menuItem;
            Invoke = invoke;
            Prepare = prepare;
        }
    }

    // Only a plain left click at the verified point can use a primary
    // action. Forced and repeated gestures keep their message semantics.
    internal static class NativeCapturedPointClick
    {
        internal static Dictionary<string, object> Offer(NativeWriteOperation op, NativeInputContract mouse, Request r)
        {
            var receiver = mouse.WindowPoint as INativeCapturedClick;
            var p = Wire.Object(op.Intent["parameters"]);
            bool element = mouse.Target["node"] != null;
            if (receiver == null || !op.ClickEquivalence || !element && mouse.Target["capture"] == null ||
                (p.ContainsKey("button") && !Equals(p["button"], "left")) ||
                (p.ContainsKey("count") && Convert.ToInt32(p["count"]) != 1) ||
                (p.ContainsKey("pointerOnly") && (bool)p["pointerOnly"]))
                return null;
            var action = NativePointerProperty.Optional(() => receiver.DefaultClick(r), r);
            // Element buttons are already offered by the object provider.
            if (action == null || element && action.Name != NativeCapturedAction.EmptyEditor) return null;
            if (action.DispatchMenu != null && !op.DirectedInput) return null;
            var route = action.DispatchMenu != null ? "windows.menu.capturedItem" :
                action.MenuItem ? "windows.uia.capturedMenuItem" : action.Name == NativeCapturedAction.EmptyEditor
                ? "windows.msaa.emptyEditorClick" : action.Name == NativeClickAction.LegacyDefault
                ? "windows.uia.capturedCheckBoxDefault" : "windows.uia.capturedButtonInvoke";
            var contract = new NativeInputContract {
                Id = "primitive:" + Guid.NewGuid().ToString("N"), Unit = "native_action", Supported = true,
                Action = action.Name, Target = mouse.Target, Within = mouse.Within, WindowPoint = receiver,
                Click = new NativeClickOffer(route, "semantic", "object_action", "ready", null, new string[0])
            };
            op.Contracts.Add(contract.Id, contract);
            var click = contract.Click.WireValue();
            click["equivalence"] = element ? "elementClick" : "capturedPointClick";
            return Wire.Obj("id", contract.Id, "unit", contract.Unit, "channel", "object", "globalInput", "no",
                            "action", Wire.Obj("name", contract.Action, "description", "Activate the verified control at the requested point"),
                            "supported", "yes", "readiness", "yes", "pending", new string[0], "backgroundPreparation", "no",
                            "click", click);
        }

        internal static void Execute(NativeWriteOperation op, NativeInputContract contract, Request r,
                                     Dictionary<string, object> receipt)
        {
            var receiver = (INativeCapturedClick)contract.WindowPoint;
            // Recheck the original control and its action at this pixel.
            NativeWindowPoint.RefreshPoint(contract, r, contract.Action == "Invoke.Invoke");
            var click = receiver.DefaultClick(r);
            if (click == null || click.Name != contract.Action)
                throw new Failure("input_unavailable", "the original control lost its verified click action");
            if (click.DispatchMenu != null)
            {
                click.DispatchMenu(op, r, receipt);
                return;
            }
            var effects = new List<object>();
            try
            {
                if (op.DirectedInput && click.Prepare != null)
                {
                    op.CheckOwnership();
                    NativePreparationEffect focus = null;
                    bool prepared = false;
                    try
                    {
                        click.Prepare(mechanism => {
                            r.Effect = true;
                            if (focus == null) focus = op.Click.Preparing("localDocumentFocus");
                            effects.Add(Wire.Obj("stage", "preparation", "device",
                                                 mechanism == "SetWindowPos" ? "application" : "focus",
                                                 "transport", mechanism == "LegacyIAccessible.Select" ? "accessibility" : "process",
                                                 "mechanism", mechanism, "state", "possible"));
                            r.Check();
                            op.CheckOwnership();
                        });
                        prepared = true;
                    }
                    catch (Failure error)
                    {
                        if (error.Code != "input_unavailable" || error is InputTakenOver) throw;
                        r.Check();
                    }
                    if (focus != null)
                    {
                        if (prepared)
                        {
                            focus.Dispatch = "dispatched";
                            focus.Observation = "confirmed";
                            foreach (var effect in effects) Wire.Object(effect)["state"] = "invoked";
                        }
                        // Activation can change the document and its layout.
                        // Re-resolve the action on the retained control only.
                        op.CheckOwnership();
                        receiver.Refresh(r);
                        click = receiver.DefaultClick(r);
                        if (click == null || click.Name != contract.Action)
                            throw new Failure("input_unavailable", "the original editor action changed after local activation");
                    }
                }
                receiver.Refresh(r);
                op.CheckOwnership();
                op.Click.BeginCall(r, "UIA", 1);
                var input = Wire.Obj("stage", "input", "device", "element", "transport", "accessibility",
                                     "mechanism", click.Name, "state", "possible");
                effects.Add(input);
                click.Invoke();
                op.Click.Completed();
                input["state"] = "invoked";
                receipt["detail"] = "The control at the verified point returned from its primary click action.";
            }
            finally
            {
                receipt["impact"] = Wire.Obj("coverage", "complete", "foregroundChanged", "unknown",
                                              "clipboardRestoration", "notUsed", "effects", effects);
            }
        }
    }
}
