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
                if (plan.Unit != "native_text_edit" || plan.Contract.SelectionInsert != null || value == null)
                    throw new Failure("invalid_request", "the whole-value query belongs only to its selected replacement unit");
                return value.ReadValueReplacement(plan.Target, plan.Contract.Within, r);
            }
            var exact = provider as INativeExactActionObjectProvider;
            if (plan.Evidence == NativeObjectEvidenceRequirement.ExactAction && exact != null &&
                !plan.Contract.FixedClickChoice && !plan.Contract.RequireCollapsedExpansion)
            {
                var exactState = exact.ReadAction(plan.Target, plan.Contract.Within, plan.Contract.Action, r);
                if (plan.Contract.ClickTargetCondition != null)
                    plan.Contract.ClickTargetCondition.Require(r);
                return exactState;
            }
            if (!plan.Contract.RequireCollapsedExpansion)
            {
                var click = plan.Contract.Click == null ? null : provider as INativeClickObjectProvider;
                var ordinary = click == null ? provider.Read(plan.Target, plan.Contract.Within, r)
                                             : click.ReadClick(plan.Target, plan.Contract.Within, r);
                if (plan.Contract.ClickTargetCondition != null)
                    plan.Contract.ClickTargetCondition.Require(r);
                return ordinary;
            }
            if (plan.Unit != "native_action" || plan.Contract.Action != "ExpandCollapse.Expand")
                throw new Failure("invalid_request",
                                  "the collapsed expansion condition belongs only to its selected Expand action");
            var expansion = provider as INativeExpansionObjectProvider;
            if (expansion == null)
                throw new Failure("input_unavailable", "the selected Expand condition cannot currently be confirmed");
            var state = expansion.ReadExpansion(plan.Target, plan.Contract.Within, r);
            if (plan.Contract.ClickTargetCondition != null)
                plan.Contract.ClickTargetCondition.Require(r);
            return state;
        }
        internal static void CheckState(NativeObjectState state, NativeInputContract contract,
                                        NativeObjectEvidenceRequirement evidence = NativeObjectEvidenceRequirement.SemanticSnapshot)
        {
            if (evidence == NativeObjectEvidenceRequirement.ValueReplacement)
            {
                if (state.SelectionReplacement != null)
                    throw new Failure("input_unavailable", "the target now requires a native selection replacement");
                if (contract.Unit != "native_text_edit" || contract.SelectionInsert != null ||
                    state.Enabled != true || state.Replaceable != true)
                    throw new Failure("input_unavailable", "the original ValuePattern is not confirmed enabled and writable");
                return;
            }
            if (evidence == NativeObjectEvidenceRequirement.ExactAction)
            {
                if (contract.Unit != "native_action" || contract.FixedClickChoice || contract.RequireCollapsedExpansion ||
                    state.ExactAction == null || !NativeObjectActionPermission.Allows(state.Enabled, contract) ||
                    state.ExactAction.Name != contract.Action ||
                    !state.ExactAction.Available)
                    throw new Failure("input_unavailable",
                                      "the selected exact UIA action is not confirmed available with its required permission");
                return;
            }
            if (contract.FixedClickChoice && contract.Unit == "native_action" && contract.Action == "Invoke.Invoke" &&
                (contract.ActionIntent != null ? !NativeClickAction.UnambiguousInvoke(state) :
                                                 state.Actions.Contains("ExpandCollapse.Expand")))
                throw new Failure(
                    "input_unavailable",
                    "the selected Invoke control acquired a competing click action; no requested action was sent");
            if (contract.FixedClickChoice && contract.Action == "Toggle.Toggle" && !NativeClickAction.DefaultToggle(state))
                throw new Failure("input_unavailable", "the original checkbox no longer has an unambiguous Toggle action");
            if (contract.RequireCollapsedExpansion &&
                (contract.Unit != "native_action" || contract.Action != "ExpandCollapse.Expand" ||
                 state.CollapsedExpansion != true))
                throw new Failure(
                    "input_unavailable",
                    "the selected Expand control is no longer confirmed collapsed; no requested action was sent");
            if (!NativeObjectActionPermission.Allows(state.Enabled, contract))
                throw new Failure("input_unavailable", "the selected control does not allow the requested action");
            if (contract.ActionIntent != null && NativeClickAction.Select(state, contract.ActionIntent == "openMenu") != contract.Action)
                throw new Failure("input_unavailable", "the selected UIA action no longer represents the original intent");
            // These click substitutions used the declared control type to identify its primary action.
            if ((contract.FixedClickChoice || contract.RequireCollapsedExpansion) && state.Role != contract.Role)
                throw new Failure("input_unavailable", "the selected control's primary click action is no longer confirmed");
            if (contract.Unit == "native_action" &&
                    (!state.ActionsComplete || state.Actions.Count(x => x == contract.Action) != 1) ||
                contract.Unit == "native_text_edit" && state.Replaceable != true)
                throw new Failure("input_unavailable", "the selected native capability is no longer available");
        }
    }
}
