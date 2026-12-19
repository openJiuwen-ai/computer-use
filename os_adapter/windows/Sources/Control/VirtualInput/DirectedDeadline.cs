// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;

namespace ComputerUse.Windows
{
    // Positive evidence from the sole sender for one command only. A
    // timeout waiting for that sender can never produce this exception.
    internal sealed class DirectedNotSent : Failure
    {
        // The addressed message and the unaddressed position marker have
        // different write boundaries. Absence of a sender reply proves neither.
        internal bool? PointPosted;
        internal DirectedNotSent(string code, string detail) : base(code, detail) { }

        internal static Failure FromOwner(Failure failure, string operation, bool entered, bool pointPosted)
        {
            var refused = failure as DirectedNotSent;
            if (refused == null)
            {
                // Only the actual sender knows that it did not cross the
                // first business input boundary. A missing IPC reply has
                // no such proof. An UP or MOVE already has a pending DOWN.
                if (operation != "press" || entered || failure is InputTakenOver) return failure;
                refused = new DirectedNotSent(failure.Code, failure.Message);
            }
            refused.PointPosted = pointPosted;
            return refused;
        }

        internal static DirectedNotSent FromWire(Dictionary<string, object> reply)
        {
            var error = new DirectedNotSent(Wire.Str(reply, "code"), Wire.Str(reply, "detail"));
            object point;
            if (reply.TryGetValue("pointPosted", out point) && point is bool) error.PointPosted = (bool)point;
            return error;
        }
    }

    // Applies only to new input. Pair cleanup has its own bounded budget
    // and must remain possible after this command or its owner has ended.
    internal struct DirectedDeadline
    {
        readonly double until;
        readonly Func<bool> connected;

        internal DirectedDeadline(double until, Func<bool> connected)
        {
            this.until = until;
            this.connected = connected;
        }

        // Only at the two pre-write barriers in the stable driver. Once
        // handed to the owner its reply is required to claim no dispatch.
        internal static void BeforeWrite(Request request)
        {
            try { request.Check(); }
            catch (Failure error) { throw new DirectedNotSent(error.Code, error.Message); }
        }

        // The delivery already happened. Observation cannot revoke it.
        internal double ObservationBudget(double now) { return Math.Max(0, until - now); }

        internal int Remaining(double now, int limit)
        {
            if (!connected())
                throw new DirectedNotSent("input_unavailable", "directed controller disconnected before dispatch");
            if (now >= until)
                throw new DirectedNotSent("deadline_exceeded", "directed command expired before dispatch");
            return (int)Math.Max(1, Math.Min(limit, until - now));
        }
    }
}
