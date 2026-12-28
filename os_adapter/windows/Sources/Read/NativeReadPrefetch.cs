// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;

namespace ComputerUse.Windows
{
    // Chrome can reject the first whole-window cache with a short provider
    // timeout. Retry only when that failure returned quickly and the same
    // observation still has time for another walk.
    internal static class NativeReadPrefetch
    {
        internal static bool Retry(double failedMs, double remainingMs)
        {
            return failedMs >= 0 && failedMs < 1000 && remainingMs >= 1500;
        }

        // IsOffscreen describes one object. A container can still have a
        // visible descendant, and an absent property is not evidence to prune.
        internal static bool KeepForegroundBranch(int retainedChildren, object offscreen, object focused)
        {
            return retainedChildren != 0 || !Equals(offscreen, true) || Equals(focused, true);
        }

        internal static bool ForegroundText(Dictionary<string, object> values, bool hasTextRange, bool hasChildren)
        {
            object role, focused, name, readOnly;
            values.TryGetValue("ControlType", out role);
            values.TryGetValue("HasKeyboardFocus", out focused);
            values.TryGetValue("Name", out name);
            values.TryGetValue("Value.IsReadOnly", out readOnly);
            // Keep the legacy HWND editor supplement even when the native
            // provider advertises no TextPattern. The range of a grouping
            // TextChild can repeat an entire subtree at every nesting level.
            return Equals(role, "ControlType.Edit") || Equals(role, "ControlType.Document") ||
                   Equals(focused, true) || hasTextRange &&
                       (Equals(readOnly, false) || !hasChildren && String.IsNullOrEmpty(name as string));
        }
    }
}
