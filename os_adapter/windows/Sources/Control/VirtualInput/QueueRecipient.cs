// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;

namespace ComputerUse.Windows
{
    internal static class QueueRecipient
    {
        internal static IntPtr Live(IntPtr focus, IntPtr caret)
        {
            return focus != IntPtr.Zero ? focus : caret;
        }

        // Runs only after the worker proves a recipient through live,
        // retained, or local editor evidence. An empty sample is not a veto.
        internal static bool Conflicts(IntPtr expected, IntPtr focus, IntPtr caret, IntPtr menu = default(IntPtr))
        {
            var live = menu != IntPtr.Zero ? menu : Live(focus, caret);
            return live != IntPtr.Zero && live != expected;
        }

        internal static bool PointerConflict(IntPtr? current, bool anotherLoop, IntPtr expected)
        {
            return anotherLoop || current.HasValue && current.Value != expected;
        }
    }
}
