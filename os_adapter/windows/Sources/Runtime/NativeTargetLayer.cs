// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;

namespace ComputerUse.Windows
{
    internal static class NativeTargetLayer
    {
        internal static IntPtr? Above(IntPtr target, Func<IntPtr, IntPtr> previous, Func<IntPtr, bool> alive,
                                      Func<IntPtr, bool> visible, Func<IntPtr, bool> decoration,
                                      Func<IntPtr, uint, IntPtr> monitor)
        {
            // A local focus change can move hidden IME helpers around the
            // SDK's own click-through pointer without raising the application.
            // WS_VISIBLE also applies to helpers parked outside all monitors.
            // Use MONITOR_DEFAULTTONULL so even a partial intersection on
            // another display counts, without substituting a nearby monitor.
            return FirstAbove(target, previous, alive, h => visible(h) && !decoration(h) && monitor(h, 0) != IntPtr.Zero);
        }

        internal static bool IsAbove(IntPtr upper, IntPtr lower, Func<IntPtr, IntPtr> previous, Func<IntPtr, bool> alive)
        {
            return upper != IntPtr.Zero && FirstAbove(lower, previous, alive, h => h == upper) == upper;
        }

        // Zero is an observed top position. Null means we lost the walk.
        static IntPtr? FirstAbove(IntPtr target, Func<IntPtr, IntPtr> previous, Func<IntPtr, bool> alive,
                                  Func<IntPtr, bool> matches)
        {
            if (target == IntPtr.Zero) return null;
            // GW_HWNDPREV is relative to a live window. A skipped helper
            // can cross the target mid-walk. On a cycle only, discard the
            // incomplete chain and sample once more from the same target.
            for (int attempt = 0; attempt < 2; attempt++)
            {
                if (!alive(target)) return null;
                var visited = new HashSet<IntPtr> { target };
                var current = target;
                while (true)
                {
                    var next = previous(current);
                    if (next == IntPtr.Zero) return alive(current) ? (IntPtr?)IntPtr.Zero : null;
                    if (!alive(next)) return null;
                    if (!visited.Add(next)) break;
                    if (matches(next)) return next;
                    current = next;
                }
            }
            return null;
        }
    }
}
