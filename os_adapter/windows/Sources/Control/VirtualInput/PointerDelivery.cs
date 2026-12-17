// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System.Collections.Generic;

namespace ComputerUse.Windows
{
    internal interface INativePointerDelivery
    {
        PointerDelivery Delivery { get; }
    }

    internal sealed class PointerDelivery
    {
        // The transport belongs to the reservation. Per-step observations
        // are consumed by Record, including across a held drag's calls.
        internal bool QueuedButtons;
        bool moved, queueEdge, queueRelease, sentMove;
        string point;

        internal static bool Queued(object receiver)
        {
            var source = receiver as INativePointerDelivery;
            return source != null && source.Delivery.QueuedButtons;
        }

        internal void DragCommand(string op)
        {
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
