// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;

namespace ComputerUse.Windows
{
    // QUERY/RESOURCE: inspect only the native input declaration capability.
    // State writes: original native resource/operation fields explicitly passed by reference.
    // Failure boundary: original native errors propagate to the owning scope/receipt.
    internal static class CollectInputContextPass
    {
        internal const string Effects = "QUERY/RESOURCE";
        internal static object Run(NativeQueryRequest scope, Request r, NativeWriteOperation write, Func<NativeWriteOperation, Dictionary<string, object>, string[], Request, object> inspectInput)
        {
            r.MinimumInput = scope.Query.ContainsKey("minimum");
            var within = Wire.Array(scope.Query["within"]).Cast<string>().ToArray();
            // Spend the implicit reserve once. After a confirmed zero the
            // Gate may ask for independent object methods with time left.
            // Explicit address inspections always keep the hard deadline.
            var previous = write.ReservedAddressResult;
            write.ReservedAddressResult = null;
            if (r.MinimumInput)
            {
                write.UsedAddressReserve = true;
                if (previous != null && !write.InputTerminated && write.Selected != null &&
                    NativeWriteOperation.Same(write.Selected, scope.Target) && write.Within.SequenceEqual(within))
                {
                    r.Check();
                    return previous;
                }
            }
            if (write.UsedAddressReserve || !write.CanInspectAddress || scope.Target["surface"] == null)
                return inspectInput(write, scope.Target, within, r);

            double start = Wire.Now, hard = r.Deadline;
            // Only the optional, read-only part gets a soft deadline. A
            // deadline_exceeded escaping this pass would end the native lease.
            if (hard - start <= write.ProbeReserve)
            {
                write.UsedAddressReserve = r.MinimumInput = true;
                var result = inspectInput(write, scope.Target, within, r);
                write.ReservedAddressResult = result;
                return result;
            }
            try
            {
                r.Deadline = hard - write.ProbeReserve;
                return inspectInput(write, scope.Target, within, r);
            }
            catch (Failure error)
            {
                if (error.Code != "deadline_exceeded" || r.Effect || r.Dispatched || Wire.Now >= hard ||
                    r.Token.IsCancellationRequested) throw;
                throw new Failure("observation_incomplete",
                    "Optional input observation exhausted its time. The original address is retained.");
            }
            finally
            {
                r.Deadline = hard;
                write.ObservedProbe(Wire.Now - start);
            }
        }
    }
}
