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
        internal static bool Conflicts(IntPtr expected, IntPtr focus, IntPtr caret)
        {
            var live = Live(focus, caret);
            return live != IntPtr.Zero && live != expected;
        }
    }
}
