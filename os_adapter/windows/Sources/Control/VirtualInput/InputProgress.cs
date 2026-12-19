// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;

namespace ComputerUse.Windows
{
    // An addressable procedure return or successful post is transport
    // acceptance. Neither proves an edit, an undo or an application command.
    internal static class InputProgress
    {
        internal static void Record(NativeWriteOperation op, Dictionary<string, object> result, string unit,
                                    int planned, int accepted, bool pending, Exception error, bool held = false)
        {
            if (!op.VirtualKeyboard || planned == 0) return;
            var failure = error as Failure;
            string reason = error == null ? null
                            : error is InputTakenOver ? "userTakeover"
                            : failure != null && failure.Code == "cancelled" ? "cancelled"
                            : failure != null && failure.Code == "deadline_exceeded" ? "deadline"
                            : op.Cleanup != "complete" && accepted == planned ? "cleanup"
                            : !pending && error is InputObservationUnavailable ? "observation"
                            : pending || failure == null || failure.Code == "execution_unknown" ||
                              error is InputProbeUnavailable ? "transport"
                            : accepted != 0 || failure.Code == "stale_target" ? "recipientChanged"
                            : "unavailable";
            if (reason == "userTakeover") op.InputRevoked = true;
            if (!op.DispatchEvidence) return;
            result["inputProgress"] = Wire.Obj(
                "unit", unit, "planned", planned, "acceptedAtLeast", accepted, "confirmedAtLeast", 0,
                "moreMayHaveRun", pending, "stopReason", reason, "held", held ? new[] { "key" } : new string[0]);
        }
    }

    internal sealed class InputObservationUnavailable : Failure
    {
        internal InputObservationUnavailable(string detail) : base("execution_unknown", detail) { }
    }

    internal sealed class InputProbeUnavailable : Failure
    {
        internal InputProbeUnavailable() : base("input_unavailable", "the editor did not answer the native capability query") { }
    }
}
