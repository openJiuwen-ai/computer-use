// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;

namespace ComputerUse.Windows
{
    // Only an explicit global write can use the physical window-click pipeline.
    internal static class NativeGlobalWindowClick
    {
        internal static NativeWriteOperation Resolve(Dictionary<string, object> intent, Dictionary<string, object> global,
                                                     NativePointer pointer)
        {
            var parameters = new Dictionary<string, object>(Wire.Object(intent["parameters"]));
            Wire.Keys(parameters, "windowPoint", "button,count");
            var locator = Wire.Object(parameters["windowPoint"]);
            Wire.Keys(locator, "target,point");
            var target = NativeBinding.Resolve(locator["target"], (string)global["session"]);
            if (target["surface"] == null || (target["node"] == null && target["capture"] == null))
                throw new Failure("invalid_request", "a window click needs an original element or capture");
            parameters.Remove("windowPoint");
            if (target["capture"] != null)
            {
                var pixel = Wire.Object(locator["point"]);
                Wire.Keys(pixel, "x,y");
                parameters["x"] = pixel["x"];
                parameters["y"] = pixel["y"];
            }
            else if (locator["point"] != null)
                throw new Failure("invalid_request", "an element click cannot also carry pixel coordinates");
            var inner = new NativeWriteOperation(target, Wire.Obj("kind", "click", "parameters", parameters), true);
            pointer.Validate(inner.Intent, target);
            return inner;
        }

        internal static object Execute(NativeWriteOperation outer, NativePointer pointer, NativeClickPipeline clicks, Request r)
        {
            NativeGlobalInput.Require(r.GlobalInputAllowed);
            var inner = Resolve(outer.Intent, outer.Original, pointer);
            inner.DisplayPointer = outer.DisplayPointer;
            inner.Bind(inner.Original, new string[0]);
            // Inspection here is physical-only. The existing mechanism owns activation, current
            // geometry, the final recipient check, paired release and partial dispatch accounting.
            pointer.InspectPhysical(inner, inner.Original, inner.Within, r);
            var contract = inner.Contracts.Values.Single();
            var command = Wire.Obj("kind", contract.Unit, "primitiveId", contract.Id, "target", inner.Original,
                                   "foreground", contract.Click.PreparationOptions.Contains("foreground"));
            var receipt = Wire.Object(clicks.Execute(inner, command, r));
            outer.Dispatched = inner.Dispatched;
            outer.Cleanup = inner.Cleanup;
            if (inner.WorkerRetirementReason != null)
                outer.RetireWorker(inner.WorkerRetirementReason);
            receipt["target"] = outer.Original;
            receipt.Remove("click");
            receipt["retryReason"] = null;
            var effects = new List<object>();
            foreach (var effect in inner.Click.Preparation)
                effects.Add(Wire.Obj("stage", "preparation", "device", effect.Kind == "foreground" ? "focus" : "element",
                                     "transport", effect.Kind == "foreground" ? "activation" : "accessibility",
                                     "mechanism", effect.Kind, "state", effect.Dispatch == "notDispatched" ? "notInvoked" :
                                                 effect.Dispatch == "dispatched" ? "invoked" : "possible"));
            if (inner.Click.CallEntered)
                effects.Add(Wire.Obj("stage", "input", "device", "mouse", "transport", "globalHID", "mechanism", "SendInput",
                                     "state", !inner.Click.AcceptanceKnown ? "possible" :
                                              inner.Click.AcceptedEvents > 0 ? "invoked" : "notInvoked"));
            receipt["impact"] = Wire.Obj("coverage", "partial", "effects", effects, "foregroundChanged", "unknown",
                                         "clipboardRestoration", "notUsed");
            return receipt;
        }
    }
}
