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
                result["detail"] = "Native object operation returned.";
                if (unit == "native_value_replace")
                    ObserveObjectEffectPass.Run(plan, state, r, result, provider);
                r.Check();
            }
            catch (Exception error)
            {
                if (operation.ClickV1 && operation.Click.CallInFlight)
                    operation.Click.Unknown();
                BuildObjectFailurePass.Run(error, operation, result);
            }

            return result;
        }
    }
}
