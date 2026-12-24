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
            // A SplitButton exposes a separate drop arrow. Its main Invoke
            // remains the ordinary click even with ExpandCollapse available.
            return !state.Actions.Any(action => action == "Toggle.Toggle" || action == "SelectionItem.Select" ||
                action == "ExpandCollapse.Expand" && state.Role != "ControlType.SplitButton");
        }
        internal static bool DefaultSelection(NativeObjectState state)
        {
            return new[] { "ControlType.DataItem", "ControlType.TreeItem", "ControlType.ListItem",
                           "ControlType.TabItem", "ControlType.RadioButton" }.Contains(state.Role) &&
                   Select(state) == "SelectionItem.Select";
        }
        internal static bool DefaultToggle(NativeObjectState state)
        {
            return state.Role == "ControlType.CheckBox" && state.Actions.Contains("Toggle.Toggle");
        }
        internal static bool ExpansionTarget(NativeObjectState state)
        {
            // A flyout button can expose Invoke as well as Expand. A split
            // button's primary region, a toggle and a selection remain distinct.
            bool flyout = state.Role == "ControlType.Button" &&
                !state.Actions.Contains("Toggle.Toggle") && !state.Actions.Contains("SelectionItem.Select");
            return (flyout || state.Role == "ControlType.ComboBox" || state.Role == "ControlType.MenuItem") &&
                   state.Actions.Contains("ExpandCollapse.Expand") && state.DispatchMenu == null;
        }

        // Use the same click meaning at discovery and immediately before
        // dispatch. A different pattern on the same object (e.g. expansion
        // on a selectable tree row) need not compete with that meaning.
        internal static string Ordinary(NativeObjectState state, bool fallback, out bool secondary)
        {
            secondary = false;
            string action = Select(state);
            if (ExpansionTarget(state))
            {
                if (state.CollapsedExpansion == true) return "ExpandCollapse.Expand";
                if (state.Role == "ControlType.Button" || !fallback) return null;
                secondary = true;
                if (state.Expanded == true && state.Role == "ControlType.ComboBox" &&
                    state.Actions.Contains("ExpandCollapse.Collapse")) return "ExpandCollapse.Collapse";
                return state.CollapsedExpansion == null ? "ExpandCollapse.Expand" : null;
            }
            if (action == null) return null;
            if (state.Role == "ControlType.MenuItem" && (state.DispatchMenu != null ||
                action == LegacyDefault || action == OpenSubmenu)) return action;
            if (action == LegacyDefault && (state.Role == "ControlType.CheckBox" ||
                state.Role == "ControlType.Button" && UnambiguousInvoke(state))) return action;
            if (DefaultToggle(state) || DefaultSelection(state)) return action;
            if (action == "Invoke.Invoke" && UnambiguousInvoke(state) &&
                new[] { "ControlType.Button", "ControlType.Hyperlink", "ControlType.SplitButton",
                        "ControlType.ComboBox", "ControlType.MenuItem" }.Contains(state.Role)) return action;
            if (!fallback) return null;
            // A single live activation pattern can serve a custom or
            // incompletely described object after its directed point.
            secondary = true;
            var activations = new[] { "Invoke.Invoke", "Toggle.Toggle", "SelectionItem.Select", "ExpandCollapse.Expand" };
            return activations.Contains(action) && activations.Count(state.Actions.Contains) == 1 ? action : null;
        }
        // The preferred legacy method and an equivalent UIA pattern are two
        // different delivery mechanisms. Check the meaning of the selected
        // action even if the preferred one is still visible on refresh.
        internal static string ButtonPattern(NativeObjectState state)
        {
            if (state.Role == "ControlType.Button" && UnambiguousInvoke(state) &&
                state.Actions.Contains("Invoke.Invoke"))
                return "Invoke.Invoke";
            return DefaultToggle(state) ? "Toggle.Toggle" : null;
        }
        // An ordinary left click on a row selects it. Invoke can instead open
        // the item, even when it is the only pattern the provider publishes.
        // A submenu can expose both an accessibility method and a directed
        // owner command. Order is a preference, not a final-check condition.
        internal static bool MenuOpen(NativeObjectState state)
        {
            return state.Expanded == true &&
                (state.Role == "ControlType.MenuItem" || state.Role == "ControlType.ComboBox");
        }

        internal static string[] MenuActions(NativeObjectState state)
        {
            return new[] { ShowMenu, "ExpandCollapse.Expand", OpenSubmenu }
                .Where(name => state.Actions.Contains(name) &&
                    (name != ShowMenu || state.DispatchMenu != null) &&
                    (name != "ExpandCollapse.Expand" || state.Role != "ControlType.TreeItem"))
                .ToArray();
        }

        internal static string Select(NativeObjectState state)
        {
            // On one retained object each name identifies a pattern method.
            // An incomplete catalogue can still establish that exact method.
            string[] actions;
            switch (state.Role)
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
            return actions.FirstOrDefault(state.Actions.Contains);
        }
    }
}
