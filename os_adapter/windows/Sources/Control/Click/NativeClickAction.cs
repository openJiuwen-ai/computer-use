// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System.Linq;

namespace ComputerUse.Windows
{
    internal static class NativeClickAction
    {
        internal static bool UnambiguousInvoke(NativeObjectState state)
        {
            return !state.Actions.Any(action => action == "ExpandCollapse.Expand" || action == "Toggle.Toggle" ||
                                               action == "SelectionItem.Select");
        }
        internal static bool DefaultToggle(NativeObjectState state)
        {
            return state.Role == "ControlType.CheckBox" && state.ActionsComplete &&
                   state.Actions.Count(action => action == "Toggle.Toggle") == 1 &&
                   !state.Actions.Any(action => action == "Invoke.Invoke" || action == "ExpandCollapse.Expand" ||
                                                action == "SelectionItem.Select");
        }
        // An ordinary left click on a row selects it. Invoke can instead open
        // the item, even when it is the only pattern the provider publishes.
        internal static string Select(NativeObjectState state, bool menu)
        {
            if (!state.ActionsComplete)
                return null;
            string[] actions;
            if (menu)
            {
                if (state.Role != "ControlType.ComboBox" && state.Role != "ControlType.MenuItem" &&
                    state.Role != "ControlType.SplitButton")
                    return null;
                actions = new[] { "ExpandCollapse.Expand" };
            }
            else switch (state.Role)
            {
                case "ControlType.ComboBox":
                case "ControlType.MenuItem":
                    actions = new[] { "ExpandCollapse.Expand", "Invoke.Invoke", "Toggle.Toggle", "SelectionItem.Select" };
                    break;
                case "ControlType.CheckBox":
                    actions = new[] { "Toggle.Toggle", "Invoke.Invoke", "SelectionItem.Select" };
                    break;
                case "ControlType.DataItem":
                case "ControlType.TreeItem":
                case "ControlType.ListItem":
                    actions = new[] { "SelectionItem.Select", "Toggle.Toggle" };
                    break;
                case "ControlType.TabItem":
                case "ControlType.RadioButton":
                    actions = new[] { "SelectionItem.Select", "Toggle.Toggle", "Invoke.Invoke" };
                    break;
                case "ControlType.SplitButton":
                    actions = new[] { "Invoke.Invoke", "Toggle.Toggle", "SelectionItem.Select", "ExpandCollapse.Expand" };
                    break;
                default:
                    actions = new[] { "Invoke.Invoke", "Toggle.Toggle", "SelectionItem.Select" };
                    break;
            }
            string match = actions.FirstOrDefault(state.Actions.Contains);
            return match != null && state.Actions.Count(action => action == match) == 1 ? match : null;
        }
    }
}
