// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

namespace ComputerUse.Windows
{
    internal static class NativeCompositeEditorLayout
    {
        internal static bool CanTraverse(bool layoutRole, bool? controlElement, bool? keyboardFocusable, bool actionable)
        {
            return !actionable && (layoutRole || controlElement == false && keyboardFocusable == false);
        }
    }
}
