// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;

namespace ComputerUse.Windows
{
    // One selected addressed UIA unit; last guard/mark/send are adjacent.
    internal sealed class NativeObjectPipeline
    {
        readonly INativeObjectProvider provider;
        internal NativeObjectPipeline(INativeObjectProvider provider)
        {
            this.provider = provider;
        }

        internal object Execute(NativeWriteOperation operation, Dictionary<string, object> command, Request r)
        {
            var target = Wire.Object(command["target"]);
            string unit = Wire.Str(command, "kind"), id = Wire.Str(command, "primitiveId");
            var result =
                Wire.Obj("target", new Dictionary<string, object>(target), "dispatch", "notDispatched", "detail",
                         "No native input dispatched.", "preparation", new string[0], "confirmation", "unavailable",
                         "cleanup", "complete", "errorCode", null, "retryReason", null, "context", null);
            try
            {
                var plan = ResolveNativeTargetPass.Run(operation, command, target, unit, id, provider);
                if (plan.Contract.SelectionInsert != null)
                {
                    NativeSelectionInsertPipeline.Run(plan.Contract.SelectionInsert, plan.Text, operation, r, result);
                    return result;
                }
                var state = ReadInitialTargetPass.Run(plan, r, provider);
                // A second default action on an open submenu would close it.
                // Confirm the live state of the original object, independently
                // of whether it was expanded during inspection.
                if (operation.DispatchEvidence && plan.Contract.ActionIntent == "openMenu" &&
                    NativeClickAction.MenuOpen(state))
                {
                    r.Check();
                    result["confirmation"] = "confirmed";
                    result["satisfiedIntent"] = "openMenu";
                    result["detail"] = "The original menu is already open.";
                    return result;
                }
                if (plan.Evidence == NativeObjectEvidenceRequirement.ValueReplacement &&
                    state.TextValueKnown && String.Equals(state.TextValue, plan.Text, StringComparison.Ordinal))
                {
                    r.Check();
                    result["confirmation"] = "confirmed";
                    result["detail"] = "The original control already holds the requested value.";
                    return result;
                }
                if (plan.Contract.Action == NativeClickAction.ShowMenu || plan.Contract.Action == NativeClickAction.SelectMenu)
                {
                    if (!operation.DirectedInput || plan.Contract.ExplicitAction || state.DispatchMenu == null)
                        throw new Failure("input_unavailable", "the native menu input owner is unavailable");
                    CheckDispatchConditionsPass.Run(plan, r, provider);
                    state.DispatchMenu(operation, r, result);
                    return result;
                }
                var mutate = PrepareNativeUnitPass.Run(plan, state, r, provider);
                CheckDispatchConditionsPass.Run(plan, r, provider);
                MarkDispatchInFlightPass.Run(operation, r, result);
                SendNativeUnitPass.Run(mutate, result);
                if (operation.ClickV1)
                    operation.Click.Completed();
                result["detail"] = plan.Contract.Action == "Window.Close"
                    ? "A close request was sent to the original window. Check for a save prompt."
                    : "Native object operation returned.";
                if (unit == "native_value_replace")
                    ObserveObjectEffectPass.Run(plan, state, r, result, provider);
                r.Check();
            }
            catch (Exception error)
            {
                if (error is DirectedNotSent && !operation.ClickV1)
                {
                    r.Dispatched = operation.Dispatched = false;
                    r.Effect = operation.SelectionPreparationStarted;
                    result["dispatch"] = "notDispatched";
                }
                if (operation.ClickV1 && operation.Click.CallInFlight)
                    operation.Click.Unknown();
                BuildObjectFailurePass.Run(error, operation, result);
            }

            return result;
        }
    }
}
