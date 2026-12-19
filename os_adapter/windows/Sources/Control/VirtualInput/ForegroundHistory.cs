// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;

namespace ComputerUse.Windows
{
    // An EVENT_SYSTEM_FOREGROUND callback can arrive before the system
    // foreground has changed or for an HWND which is only locally active.
    // Sample and subscribe against one sequence of actual foreground owners.
    internal sealed class ForegroundHistory
    {
        readonly Func<IntPtr> read;
        readonly List<WeakReference> watching = new List<WeakReference>();
        IntPtr last;
        long version;

        internal ForegroundHistory(Func<IntPtr> read) { this.read = read; }

        internal IntPtr Sample(out long stamp)
        {
            lock (this)
            {
                var current = read();
                if (current != IntPtr.Zero && current != last)
                {
                    last = current;
                    version++;
                }
                stamp = version;
                for (int index = watching.Count - 1; index >= 0; index--)
                {
                    var watch = watching[index].Target as Watch;
                    if (watch == null || !watch.Update(current)) watching.RemoveAt(index);
                }
                return current;
            }
        }

        // Each live operation owns its watch. Remember a positive handoff
        // between two sends, including one seen by a foreground event. A
        // change of foreground owner alone is desktop impact, not input.
        internal Func<bool> Observe(IntPtr target, Func<uint?> activity, Func<bool> pressed)
        {
            var watch = new Watch(this, target, activity, pressed);
            lock (this)
            {
                watching.Add(new WeakReference(watch));
                watch.Owns();
            }
            return watch.Owns;
        }

        internal static string Reason(Func<bool> owns)
        {
            var watch = owns == null ? null : owns.Target as Watch;
            return watch == null ? null : watch.Revoked;
        }

        sealed class Watch
        {
            readonly ForegroundHistory history;
            readonly IntPtr target;
            readonly Func<uint?> activity;
            readonly Func<bool> pressed;
            uint? baseline;
            internal volatile string Revoked;

            internal Watch(ForegroundHistory history, IntPtr target, Func<uint?> activity, Func<bool> pressed)
            {
                this.history = history;
                this.target = target;
                this.activity = activity;
                this.pressed = pressed;
            }

            internal bool Update(IntPtr foreground)
            {
                if (target == IntPtr.Zero) return true;
                if (pressed()) Revoked = "pointerDownOnTarget";
                else if (foreground == target)
                {
                    uint? now = activity();
                    if (baseline.HasValue && now.HasValue && now != baseline) Revoked = "targetInputActivity";
                    if (now.HasValue) baseline = now;
                }
                else if (foreground != IntPtr.Zero) baseline = null;
                return Revoked == null;
            }

            internal bool Owns()
            {
                long stamp;
                history.Sample(out stamp);
                return Revoked == null;
            }
        }
    }

    internal sealed class PointerEntry
    {
        bool known;
        int x, y;

        internal bool Observe(bool pressed, bool observed, int currentX, int currentY)
        {
            if (pressed) return true;
            if (!observed) return false;
            bool moved = known && (currentX != x || currentY != y);
            x = currentX;
            y = currentY;
            known = true;
            return moved;
        }

        // Called only for a queue lease that cleans itself up on failure,
        // before a requested DOWN. Recheck the original endpoint without
        // the lease. A lost sender or handoff is never a capability miss.
        internal static T TryCapture<T>(Func<T> acquire, Action recheck) where T : class
        {
            T lease;
            try { lease = acquire(); }
            catch (Failure error)
            {
                if (error.Code != "input_unavailable" || error is InputTakenOver || error is DirectedNotSent)
                    throw;
                lease = null;
            }
            if (lease == null) recheck();
            return lease;
        }
    }
}
