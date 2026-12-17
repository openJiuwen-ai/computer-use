// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System.Linq;

namespace ComputerUse.Windows
{
    internal static class NativeClickAction
    {
        internal const string ShowMenu = "Win32.OpenMenu";
        internal const string SelectMenu = "Win32.SelectMenuItem";
        internal const string LegacyDefault = "LegacyIAccessible.DoDefaultAction";
        internal const string OpenSubmenu = "LegacyIAccessible.OpenSubmenu";

        internal static bool UnambiguousInvoke(NativeObjectState state)
        {
            return !state.Actions.Any(action => action == "ExpandCollapse.Expand" || action == "Toggle.Toggle" ||
                                               action == "SelectionItem.Select");
        }
        internal static bool DefaultSelection(NativeObjectState state)
        {
            return state.ActionsComplete && new[] { "ControlType.DataItem", "ControlType.TreeItem", "ControlType.ListItem",
                                                    "ControlType.TabItem", "ControlType.RadioButton" }.Contains(state.Role) &&
                   Select(state, false) == "SelectionItem.Select";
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
                actions = state.Role == "ControlType.MenuItem"
                    ? new[] { ShowMenu, "ExpandCollapse.Expand", OpenSubmenu } : new[] { "ExpandCollapse.Expand" };
            }
            else switch (state.Role)
            {
                case "ControlType.MenuItem":
                    actions = new[] { ShowMenu, SelectMenu, "ExpandCollapse.Expand", OpenSubmenu, LegacyDefault, "Invoke.Invoke", "Toggle.Toggle", "SelectionItem.Select" };
                    break;
                case "ControlType.ComboBox":
                    actions = new[] { "ExpandCollapse.Expand", "Invoke.Invoke", "Toggle.Toggle", "SelectionItem.Select" };
                    break;
                case "ControlType.Button":
                    actions = new[] { LegacyDefault, "Invoke.Invoke", "Toggle.Toggle", "SelectionItem.Select" };
                    break;
                case "ControlType.CheckBox":
                    actions = new[] { LegacyDefault, "Toggle.Toggle", "Invoke.Invoke", "SelectionItem.Select" };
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
