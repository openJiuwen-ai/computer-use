// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System.Collections.Generic;

namespace ComputerUse.Windows
{
    // null denotes a client receiver. HTNOWHERE (0) is a real result,
    // distinct from a frame probe that has not returned a hit code.
    internal static class PointerFrame
    {
        internal const int Pending = int.MinValue;

        // MapWindowPoints returns a signed displacement, not a BOOL.
        internal static bool Mapped(int offset, int lastError)
        {
            return offset != 0 || lastError == 0;
        }

        // Non-client edges carry a hit code. A captured drag continues
        // with client-coordinate MOVE/UP and the remaining button state.
        internal static uint Message(uint down, uint up, bool first, bool end, int? hit, out int state)
        {
            uint message = first ? down : end ? up : 0x200u;
            state = hit.HasValue ? (hit == Pending ? 0 : hit.Value) : end ? 0 : 1;
            return hit.HasValue ? message - 0x160u : message;
        }

        internal static int? Refresh(int? before, int? current)
        {
            if (before.HasValue && current.HasValue)
            {
                if (current == Pending) return before;
                if (before == Pending) return current;
            }
            if (before != current)
                throw new Failure("input_unavailable", "the addressed window region changed");
            return current;
        }
    }

    internal interface INativePointerDelivery
    {
        PointerDelivery Delivery { get; }
    }

    internal sealed class PointerDelivery
    {
        // The transport belongs to the reservation. Per-step observations
        // are consumed by Record, including across a held drag's calls.
        internal bool QueuedButtons;
        internal bool QueuedFrame;

        // Some single-surface windows defer the button transition until
        // their queue pumps. Sending directly can leave capture held even
        // after both procedures return. The receiver still validates the
        // background root, child topology and local capture requirements.
        internal static bool PreferQueue(uint button, bool single, string mode)
        {
            return single && button == 0x201 && mode != "0";
        }

        bool moved, queueEdge, queueRelease, sentMove;
        internal string NestedCancellation;
        string point;

        internal static bool Queued(object receiver)
        {
            var source = receiver as INativePointerDelivery;
            return source != null && source.Delivery.QueuedButtons;
        }

        internal void DragCommand(string op)
        {
            // The non-client path posts every event, even when the
            // application subsequently handles MOVE/UP in a captured child.
            if (QueuedFrame)
            {
                queueEdge = true;
                return;
            }
            if (!QueuedButtons) return;
            if (op == "move") sentMove = moved = true;
            else if (op == "press" || op == "up")
            {
                queueEdge = true;
                queueRelease |= op == "up" && moved;
                moved = false;
            }
        }

        internal static string DragMechanism(object receiver, string fallback)
        {
            var source = receiver as INativePointerDelivery;
            if (source == null || !source.Delivery.queueEdge) return fallback;
            var use = source.Delivery;
            return (use.sentMove ? "SendMessageTimeoutW + " : "") +
                   (use.queueRelease ? "SendNotifyMessageW(WM_MOUSEMOVE) + " : "") + "PostMessageW";
        }

        // A posted thread message has no WindowProc acknowledgement. In
        // particular it is never proof that GetMessagePos was called.
        internal void MessagePoint(bool posted)
        {
            if (posted || point == null) point = posted ? "invoked" : "possible";
        }

        internal static void Record(List<object> effects, object receiver)
        {
            var source = receiver as INativePointerDelivery;
            if (source != null) source.Delivery.Record(effects);
        }

        internal void Record(List<object> effects)
        {
            queueEdge = queueRelease = sentMove = false;
            if (NestedCancellation != null)
            {
                effects.Add(Wire.Obj("stage", "cleanup", "device", "keyboard", "transport", "process",
                                     "mechanism", "PostMessageW(cancel nested drag)", "state", NestedCancellation));
                NestedCancellation = null;
            }
            if (point != null)
            {
                // Keep the entry preparation first and the addressed input
                // after it, even when the result also contains cleanup.
                int index = effects.FindIndex(item => !Equals(Wire.Object(item)["stage"], "preparation"));
                effects.Insert(index < 0 ? effects.Count : index, Wire.Obj(
                    "stage", "preparation", "device", "mouse", "transport", "process",
                    "mechanism", "PostThreadMessageW(WM_MOUSEMOVE)", "state", point));
                point = null;
            }
        }
    }
}
