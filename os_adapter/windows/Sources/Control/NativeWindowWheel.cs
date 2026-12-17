// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;

namespace ComputerUse.Windows
{
    internal static class NativeWindowWheel
    {
        internal static void Execute(NativeWriteOperation op, NativeInputContract contract, Request request,
                                     Dictionary<string, object> receipt)
        {
            var parameters = Wire.Object(op.Intent["parameters"]);
            string direction = (string)parameters["direction"];
            uint message = direction == "left" || direction == "right" ? 0x020eu : 0x020au;
            int sign = direction == "up" || direction == "right" ? 1 : -1;
            double remaining = Convert.ToDouble(parameters["pages"]), completed = 0;
            bool pending = false, beforeSend = false;
            var effects = new List<object>();
            try
            {
                while (remaining > 0)
                {
                    // One page approximates three detents. Split pages so the signed
                    // high word never overflows and each dispatch keeps its viewport.
                    double page = Math.Min(1, remaining);
                    int delta = sign * Math.Max(1, (int)Math.Round(page * 360));
                    if (contract.CheckScrollViewport != null) contract.CheckScrollViewport(request);
                    contract.WindowPoint.Refresh(request);
                    op.CheckOwnership();
                    int timeout = Math.Max(1, (int)Math.Min(500, request.Deadline - Wire.Now));
                    contract.WindowPoint.Send(message, delta << 16, timeout, () => {
                        op.CheckOwnership();
                        beforeSend = request.Effect;
                        request.Sending();
                        op.Dispatched = pending = true;
                        receipt["dispatch"] = "unknown";
                    });
                    pending = false;
                    completed += page;
                    remaining -= page;
                    receipt["dispatch"] = "dispatched";
                    request.Check();
                }
                receipt["detail"] = "The addressed window acknowledged the wheel messages. Observe the viewport for movement.";
            }
            catch (Exception error)
            {
                if (pending && error is DirectedNotSent)
                {
                    pending = false;
                    request.Effect = beforeSend;
                    request.Dispatched = op.Dispatched = completed > 0;
                    receipt["dispatch"] = completed > 0 ? "partial" : "notDispatched";
                }
                if (completed > 0 && remaining > 0) receipt["dispatch"] = "partial";
                var failure = error as Failure;
                receipt["errorCode"] = failure != null ? failure.Code : op.Dispatched ? "execution_unknown" : "input_unavailable";
                receipt["detail"] = error.Message + " Acknowledged " + completed + " page(s)." +
                                    (pending ? " The next wheel message is unconfirmed." : "");
                if (!op.InputRevoked && !op.Dispatched && Equals(receipt["errorCode"], "input_unavailable"))
                    receipt["retryReason"] = "routeUnavailable";
            }
            finally
            {
                if (NativePointerEntry.Record(effects, contract.WindowPoint))
                    receipt["preparation"] = new[] { "localMouseEntry" };
                if (op.Dispatched)
                    effects.Add(Wire.Obj("stage", "input", "device", "mouse", "transport", "process",
                                         "mechanism", "SendMessageTimeoutW", "state", pending ? "possible" : "invoked"));
                PointerDelivery.Record(effects, contract.WindowPoint);
                receipt["impact"] = Wire.Obj("coverage", "complete", "effects", effects,
                                              "foregroundChanged", "unknown", "clipboardRestoration", "notUsed");
            }
        }
    }
}
