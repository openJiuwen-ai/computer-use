// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;

namespace ComputerUse.Windows
{
    internal static class NativeObjectChecks
    {
        internal static NativeObjectState ReadForContract(ObjectDispatchPlan plan, Request r,
                                                          INativeObjectProvider provider)
        {
            if (plan.Evidence == NativeObjectEvidenceRequirement.ValueReplacement)
            {
                var value = provider as INativeValueReplacementObjectProvider;
                if (plan.Unit != "native_value_replace" || plan.Contract.SelectionInsert != null || value == null)
                    throw new Failure("invalid_request", "the whole-value query belongs only to its selected replacement unit");
                return value.ReadValueReplacement(plan.Target, plan.Contract.Within, r);
            }
            var exact = provider as INativeExactActionObjectProvider;
            if (plan.Evidence == NativeObjectEvidenceRequirement.ExactAction && exact != null &&
                !plan.Contract.FixedClickChoice)
            {
                return exact.ReadAction(plan.Target, plan.Contract.Within, plan.Contract.Action, r);
            }
            if (plan.Contract.ExpansionClick || plan.Contract.ActionIntent == "openMenu" &&
                plan.Contract.Action != NativeClickAction.ShowMenu)
            {
                var expansion = provider as INativeExpansionObjectProvider;
                if (expansion != null)
                {
                    var observed = NativePointerProperty.Optional(
                        () => expansion.ReadExpansion(plan.Target, plan.Contract.Within, r), r);
                    if (observed != null) return observed;
                }
            }
            var click = plan.Contract.Click == null ? null : provider as INativeClickObjectProvider;
            return click == null ? provider.Read(plan.Target, plan.Contract.Within, r)
                                 : click.ReadClick(plan.Target, plan.Contract.Within, r);
        }
        internal static void CheckState(NativeObjectState state, NativeInputContract contract,
                                        NativeObjectEvidenceRequirement evidence = NativeObjectEvidenceRequirement.SemanticSnapshot)
        {
            if (evidence == NativeObjectEvidenceRequirement.ValueReplacement)
            {
                if (state.SelectionReplacement != null)
                    throw new Failure("input_unavailable", "the target now requires a native selection replacement");
                if (contract.Unit != "native_value_replace" || contract.SelectionInsert != null ||
                    state.Replaceable != true)
                    throw new Failure("input_unavailable", "the original ValuePattern is absent or read-only");
                return;
            }
            if (evidence == NativeObjectEvidenceRequirement.ExactAction)
            {
                if (contract.Unit != "native_action" || contract.FixedClickChoice ||
                    state.ExactAction == null ||
                    state.ExactAction.Name != contract.Action ||
                    !state.ExactAction.Available)
                    throw new Failure("input_unavailable",
                                      "the selected exact UIA method is unavailable on the original object");
                return;
            }
            // The original binding is revalidated by the provider. A missing
            // role does not contradict the earlier observation of that node.
            if (state.Role == null) state.Role = contract.Role;
            if (contract.ActionIntent == "openMenu")
            {
                if (NativeClickAction.MenuOpen(state)) return;
                if (!NativeClickAction.MenuActions(state).Contains(contract.Action))
                    throw new Failure("input_unavailable", "the original submenu action is no longer available");
                return;
            }
            if (contract.FixedClickChoice)
            {
                bool secondary;
                string current = NativeClickAction.Ordinary(state, contract.ActionIntent == "click", out secondary);
                bool retainedCollapse = contract.Action == "ExpandCollapse.Collapse" &&
                    state.Role == "ControlType.ComboBox" && state.Expanded == null && state.CollapsedExpansion == null;
                if (current != contract.Action && !retainedCollapse &&
                    NativeClickAction.ButtonPattern(state) != contract.Action)
                    throw new Failure("input_unavailable", "the selected UIA action no longer represents the original click");
            }
            else if (contract.ActionIntent != null && NativeClickAction.Select(state) != contract.Action)
                throw new Failure("input_unavailable", "the selected UIA action no longer represents the original intent");
            if (contract.Unit == "native_action" && !state.Actions.Contains(contract.Action) ||
                contract.Unit == "native_value_replace" && state.Replaceable != true)
                throw new Failure("input_unavailable", "the selected native capability is no longer available");
        }
    }
}
