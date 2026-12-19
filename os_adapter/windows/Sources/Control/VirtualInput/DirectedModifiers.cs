// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;

namespace ComputerUse.Windows
{
    // Some queues cannot expose a private keyboard table. A synchronous
    // receiver can still process the full message sequence. This separate
    // journal owns only the edges it submitted, including an uncertain DOWN.
    internal sealed class DirectedModifiers
    {
        readonly Stack<int> held = new Stack<int>();
        readonly int mask;

        internal DirectedModifiers(int mask) { this.mask = mask; }

        internal void Press(Func<int, bool> borrowed, Action<int> send)
        {
            PressIf(QueueModifiers.Control, 17, borrowed, send);
            PressIf(QueueModifiers.Shift, 16, borrowed, send);
            PressIf(QueueModifiers.Alt, 18, borrowed, send);
            PressIf(QueueModifiers.Super, 91, borrowed, send);
        }

        void PressIf(int flag, int code, Func<int, bool> borrowed, Action<int> send)
        {
            if ((mask & flag) == 0 || borrowed(code)) return;
            held.Push(code);
            send(code);
        }

        internal void Release(Action<int> send)
        {
            Exception failure = null;
            while (held.Count != 0)
            {
                int key = held.Pop();
                try { send(key); }
                catch (Exception error) { if (failure == null) failure = error; }
            }
            if (failure != null) throw failure;
        }
    }
}
