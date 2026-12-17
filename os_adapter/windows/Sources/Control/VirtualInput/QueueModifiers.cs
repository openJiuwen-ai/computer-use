// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;

namespace ComputerUse.Windows
{
    internal static class QueueModifiers
    {
        internal const int Shift = 1, Control = 2, Alt = 4, Super = 8;
        internal const int All = Shift | Control | Alt | Super;

        // Ctrl+Alt uses the ordinary key path (including AltGr layouts).
        internal static bool SystemKey(int mask) { return (mask & (Control | Alt)) == Alt; }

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
            bool shift = (mask & Shift) != 0, control = (mask & Control) != 0;
            bool alt = (mask & Alt) != 0, super = (mask & Super) != 0;
            bool changed = Set(state, 16, shift);
            changed |= Set(state, 17, control);
            changed |= Set(state, 18, alt);
            changed |= Set(state, 0x5b, super);
            changed |= Set(state, 0x5c, false);
            changed |= Set(state, 0xa0, shift);
            changed |= Set(state, 0xa1, false);
            changed |= Set(state, 0xa2, control);
            changed |= Set(state, 0xa3, false);
            changed |= Set(state, 0xa4, alt);
            changed |= Set(state, 0xa5, false);
            return changed;
        }

        // Only release the high bits this chord set. A user who took over
        // during DOWN may now physically own one of the same keys.
        internal static void Release(byte[] state, int mask, Func<int, bool> held)
        {
            if ((mask & Shift) != 0) { Clear(state, 16, held); Clear(state, 0xa0, held); }
            if ((mask & Control) != 0) { Clear(state, 17, held); Clear(state, 0xa2, held); }
            if ((mask & Alt) != 0) { Clear(state, 18, held); Clear(state, 0xa4, held); }
            if ((mask & Super) != 0) Clear(state, 0x5b, held);
        }

        static void Clear(byte[] state, int code, Func<int, bool> held)
        {
            if (held == null || !held(code)) Set(state, code, false);
        }
    }
}
