// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

namespace ComputerUse.Windows
{
    internal static class QueueModifiers
    {
        static bool Set(byte[] state, int code, bool down)
        {
            byte previous = state[code];
            state[code] = (byte)((previous & 127) | (down ? 128 : 0));
            return previous != state[code];
        }

        // A receiver may query the aggregate key or either side. For a
        // side-neutral chord use the left key. Clear inherited right keys
        // without changing toggles or any unrelated key in this snapshot.
        internal static bool Project(byte[] state, int mask)
        {
            bool shift = (mask & 1) != 0, control = (mask & 2) != 0;
            bool changed = Set(state, 16, shift);
            changed |= Set(state, 17, control);
            // The synchronous path never issues a system-key chord.
            changed |= Set(state, 18, false);
            changed |= Set(state, 0xa0, shift);
            changed |= Set(state, 0xa1, false);
            changed |= Set(state, 0xa2, control);
            changed |= Set(state, 0xa3, false);
            changed |= Set(state, 0xa4, false);
            changed |= Set(state, 0xa5, false);
            return changed;
        }
    }
}
