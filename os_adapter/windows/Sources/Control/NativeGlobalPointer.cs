// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;

namespace ComputerUse.Windows
{
    internal interface INativeGlobalPointer
    {
        NativeCaptureGeometry ScreenFor(NativePointerPoint[] points, Request r);
        NativePointerPoint Locate(Dictionary<string, object> target, object pixel, Request r);
    }

    internal sealed partial class NativePointer
    {
        internal INativeForegroundWindow ForegroundWindow { get { return provider as INativeForegroundWindow; } }

        internal NativePointerPoint Locate(Dictionary<string, object> target, object pixel, Request r)
        {
            return ((INativeGlobalPointer)provider).Locate(target, pixel, r);
        }

        internal void PositionCursor(NativePointerPoint point, Request r, List<string> preparation)
        {
            var plan = new NativePointerPlan { Points = new[] { point } };
            provider.RequireIdle(r);
            plan.Screen = ((INativeGlobalPointer)provider).ScreenFor(plan.Points, r);
            var move = plan.Move(0);
            r.Check();
            if (r.SystemInput.Send("preparation", 1, () => provider.Send(new[] { move })) != 1)
                throw new Failure("input_unavailable", "system cursor movement failed");
            r.Effect = true;
            preparation.Add("move system cursor to requested point");
            r.Wait(15);
        }

        internal object ExecuteGlobal(NativeWriteOperation op, Request r)
        {
            var preparation = new List<string>();
            var effects = new List<object>();
            var receipt = Wire.Obj("target", op.Original, "dispatch", "notDispatched", "confirmation", "unavailable",
                                   "detail", "No global pointer input dispatched.", "preparation", preparation,
                                   "cleanup", "complete", "errorCode", null, "retryReason", null, "context", null);
            bool down = false, entered = false, inFlight = false;
            int submitted = 0;
            NativePointerPlan plan = null;
            try
            {
                NativeGlobalInput.Require(r.GlobalInputAllowed);
                ValidateParameters(op.Intent, true);
                var p = Wire.Object(op.Intent["parameters"]);
                string kind = (string)op.Intent["kind"];
                Func<string, string, NativePointerPoint> point = (x, y) =>
                    new NativePointerPoint((int)Math.Floor(Convert.ToDouble(p[x])), (int)Math.Floor(Convert.ToDouble(p[y])));
                var start = kind == "drag" ? point("fromX", "fromY") : point("x", "y");
                var end = kind == "drag" ? point("toX", "toY") : start;
                plan = GesturePlan(kind, p, start, end);
                provider.RequireIdle(r);
                plan.Screen = ((INativeGlobalPointer)provider).ScreenFor(plan.Points, r);

                Action<NativePointerEvent[]> send = events =>
                {
                    bool priorEffect = r.Effect, priorRequestInput = r.Dispatched;
                    r.Sending();
                    entered = true;
                    inFlight = true;
                    bool prior = down;
                    foreach (var e in events)
                        if ((e.Flags & plan.Down) != 0) down = true;
                    int count = r.SystemInput.Send("input", events.Length, () => provider.Send(events));
                    if (count < 0 || count > events.Length)
                        throw new Failure("execution_unknown", "SendInput returned an invalid event count");
                    inFlight = false;
                    if (count == 0)
                    {
                        r.Effect = priorEffect;
                        r.Dispatched = priorRequestInput;
                    }
                    down = prior;
                    for (int i = 0; i < count; i++)
                    {
                        if ((events[i].Flags & plan.Down) != 0) down = true;
                        if ((events[i].Flags & plan.Up) != 0) down = false;
                    }
                    submitted += count;
                    if (count != events.Length)
                        throw new Failure(submitted == 0 ? "input_unavailable" : "execution_unknown",
                                          "SendInput accepted only " + count + " of " + events.Length + " events");
                };
                if (op.CheckReceiver != null) op.CheckReceiver();
                op.Indicate(start, kind != "scroll", plan.Count, kind == "drag");
                if (kind == "scroll")
                {
                    PrepareWheelPoint(plan, preparation, r, effects: effects);
                    foreach (var wheel in plan.WheelEvents()) send(new[] { wheel });
                }
                else if (kind == "click")
                    for (int i = 0; i < plan.Count; i++)
                    {
                        if (i > 0) r.Wait(60);
                        send(new[] { plan.Move(0), new NativePointerEvent(plan.Down), new NativePointerEvent(plan.Up) });
                    }
                else
                {
                    send(new[] { plan.Move(0), new NativePointerEvent(plan.Down) });
                    for (int i = 1; i < plan.PointCount; i++)
                    {
                        r.Wait(12);
                        op.Indicate(plan.Point(i), dragging: true);
                        send(new[] { plan.Move(i) });
                    }
                    send(new[] { new NativePointerEvent(plan.Up) });
                }
                receipt["dispatch"] = "dispatched";
                receipt["detail"] = "SendInput accepted " + submitted + " global pointer events.";
            }
            catch (Exception error)
            {
                var failure = error as Failure;
                receipt["errorCode"] = failure != null ? failure.Code : inFlight ? "execution_unknown" : "input_unavailable";
                receipt["dispatch"] = submitted > 0 ? "partial" : inFlight ? "unknown" : "notDispatched";
                receipt["detail"] = submitted > 0 ? error.Message + "; at least " + submitted + " events accepted." : error.Message;
            }
            finally
            {
                op.Dispatched = inFlight || submitted > 0;
                if (entered)
                    effects.Add(Wire.Obj("stage", "input", "device", "mouse", "transport", "globalHID",
                                         "mechanism", "SendInput", "state", inFlight && submitted == 0 ? "possible"
                                                    : submitted == 0 ? "notInvoked" : "invoked"));
                if (down)
                {
                    string state = "invoked";
                    try
                    {
                        if (r.SystemInput.Send("cleanup", 1, () => provider.Send(new[] { new NativePointerEvent(plan.Up) })) != 1)
                        {
                            op.Cleanup = "failed";
                            state = "notInvoked";
                        }
                    }
                    catch { op.Cleanup = "failed"; state = "possible"; }
                    effects.Add(Wire.Obj("stage", "cleanup", "device", "mouse", "transport", "globalHID",
                                         "mechanism", "SendInput", "state", state));
                }
                receipt["impact"] = Wire.Obj("coverage", "complete", "effects", effects,
                                             "foregroundChanged", "unknown", "clipboardRestoration", "notUsed");
                receipt["cleanup"] = op.Cleanup;
                if (op.Cleanup != "complete")
                    receipt["errorCode"] = receipt["errorCode"] ?? "execution_unknown";
            }
            return receipt;
        }
    }
}
