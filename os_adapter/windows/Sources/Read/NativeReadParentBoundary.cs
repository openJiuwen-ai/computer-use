// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

namespace ComputerUse.Windows
{
    // Prefetch can reuse the Raw View walk parent for ordinary content. Combo,
    // menu and window boundaries still need the live parent: a popup can be
    // listed under the opening control while its Raw View parent is elsewhere.
    internal static class NativeReadParentBoundary
    {
        // Official UIA ControlType IDs. Kept numeric so the portable native
        // tests can exercise the boundary without loading the WPF client.
        internal const int ComboBox = 50003;
        internal const int Menu = 50009;
        internal const int MenuItem = 50011;
        internal const int ToolTip = 50022;
        internal const int Window = 50032;

        internal static bool NeedsLiveParent(int nodeType, int parentType)
        {
            if (nodeType == 0 || parentType == 0)
                return true;
            return BoundaryControl(nodeType) || BoundaryControl(parentType);
        }

        internal static bool BoundaryControl(int controlType)
        {
            return controlType == Window || controlType == Menu || controlType == MenuItem ||
                   controlType == ComboBox || controlType == ToolTip;
        }
    }
}
