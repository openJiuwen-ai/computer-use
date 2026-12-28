// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;

namespace ComputerUse.Windows
{
    internal interface INativeForegroundWindow
    {
        void Show(Dictionary<string, object> target, Request request);
        void Prepare(Dictionary<string, object> target, bool focus, bool text, Request request, List<string> preparation);
        void Check(Dictionary<string, object> target, bool focus, bool text, bool pointer, Request request);
        NativePointerPoint Point(Dictionary<string, object> target, object pixel, Request request);
    }

    // Keep the binding until activation. Only the existing desktop dispatchers own
    // physical batches, paired releases, clipboard restoration and held gestures.
    internal sealed class NativeForegroundInput
    {
        readonly string kind;
        readonly Dictionary<string, object> parameters, target, end;
        readonly object pixel, endPixel;
        readonly bool pointer, text, focus;
        internal static bool Handles(Dictionary<string, object> intent)
        {
            string kind = (string)intent["kind"];
            return kind == "showWindow" || kind != "click" && Wire.Object(intent["parameters"]).ContainsKey("windowPoint");
        }

        static Dictionary<string, object> Locator(object raw, string session, bool pointer, out object pixel)
        {
            var locator = Wire.Object(raw);
            Wire.Keys(locator, "target,point");
            var binding = NativeBinding.Resolve(locator["target"], session);
            pixel = locator["point"];
            if (!binding.ContainsKey("surface") || binding["surface"] == null || binding["instance"] == null ||
                (binding["capture"] != null) != (pixel != null) || pointer && pixel == null && binding["node"] == null)
                throw new Failure("invalid_request", "foreground input requires the original window and point or control");
            if (pixel != null)
            {
                var point = Wire.Object(pixel);
                Wire.Keys(point, "x,y");
                Wire.Num(point, "x", 0, Int32.MaxValue);
                Wire.Num(point, "y", 0, Int32.MaxValue);
            }
            return binding;
        }

        internal NativeForegroundInput(Dictionary<string, object> intent, Dictionary<string, object> global,
                                       NativeKeyboard keyboard, bool held)
        {
            kind = Wire.Str(intent, "kind");
            string session = Wire.Str(global, "session");
            parameters = new Dictionary<string, object>(Wire.Object(intent["parameters"]));
            if (kind == "showWindow")
            {
                Wire.Keys(parameters, "window");
                target = NativeBinding.Resolve(parameters["window"], session);
                if (target["surface"] == null || target["node"] != null || target["capture"] != null)
                    throw new Failure("invalid_request", "showWindow requires an exact window binding");
                return;
            }
            pointer = kind == "scroll" || kind == "drag" || kind == "drag_begin";
            text = kind == "insert" || kind == "replace" || kind == "paste";
            target = Locator(parameters["windowPoint"], session, pointer, out pixel);
            parameters.Remove("windowPoint");
            focus = (text || kind == "key" || kind == "focus") && target["node"] != null;
            if (kind == "focus" && !focus || !pointer && kind != "key" && pixel != null)
                throw new Failure("invalid_request", "invalid foreground keyboard target");
            var payload = Wire.Obj("kind", kind, "parameters", parameters);
            if (kind == "drag")
            {
                Wire.Keys(parameters, "windowEnd");
                var last = Wire.Object(parameters["windowEnd"]);
                if (last.ContainsKey("target")) end = Locator(last, session, true, out endPixel);
                else
                {
                    Wire.Keys(last, "x,y");
                    endPixel = last;
                    Wire.Num(last, "x", Int32.MinValue, Int32.MaxValue);
                    Wire.Num(last, "y", Int32.MinValue, Int32.MaxValue);
                }
                parameters.Remove("windowEnd");
            }
            else if (kind == "scroll")
            {
                Wire.Keys(parameters, "direction", "pages");
                if (!parameters.ContainsKey("pages")) parameters["pages"] = 1;
                if (!new[] { "up", "down", "left", "right" }.Contains(Wire.Str(parameters, "direction")))
                    throw new Failure("invalid_request", "invalid scroll direction");
                Wire.Num(parameters, "pages", double.Epsilon, 9007199254740991d);
            }
            else if (held && kind == "drag_begin")
            {
                Wire.Keys(parameters, "gestureId,timeoutMs");
                new NativeDragRequest(kind, parameters, true);
            }
            else if (kind == "openMenu" || kind == "action") NativeExecution.ValidateIntent(payload);
            else keyboard.ValidateIntent(payload);
        }

        internal object Execute(NativeWriteOperation original, NativePointer mouse,
                                INativeObjectProvider objects, Request r, Func<NativeWriteOperation, object> deliver)
        {
            NativeGlobalInput.Require(r.GlobalInputAllowed);
            var window = mouse.ForegroundWindow;
            var preparation = new List<string>();
            var receipt = Wire.Obj("target", original.Original, "dispatch", "notDispatched", "confirmation", "unavailable",
                "detail", "No foreground input dispatched.", "preparation", new object[0], "cleanup", "complete",
                "errorCode", null, "retryReason", null, "context", null);
            Action check = () => window.Check(target, focus, text, pointer, r);
            NativeWriteOperation inner = null;
            try
            {
                bool empty = text && kind != "replace" && Equals(parameters["text"], "");
                if (kind == "showWindow")
                {
                    r.Check();
                    window.Show(target, r);
                    check();
                }
                else if (!empty)
                {
                    window.Prepare(target, focus, text, r, preparation);
                    check();
                }
                if (kind == "key" && pixel != null)
                    mouse.PositionCursor(window.Point(target, pixel, r), r, preparation);
                if (pointer)
                {
                    var at = window.Point(target, pixel, r);
                    if (kind == "drag")
                    {
                        var last = end != null ? window.Point(end, endPixel, r) :
                            new NativePointerPoint((int)Math.Floor(Convert.ToDouble(Wire.Object(endPixel)["x"])),
                                                   (int)Math.Floor(Convert.ToDouble(Wire.Object(endPixel)["y"])));
                        parameters["fromX"] = at.X;
                        parameters["fromY"] = at.Y;
                        parameters["toX"] = last.X;
                        parameters["toY"] = last.Y;
                    }
                    else
                    {
                        parameters["x"] = at.X;
                        parameters["y"] = at.Y;
                    }
                    check();
                }
                if (kind == "showWindow")
                {
                    receipt["confirmation"] = "confirmed";
                    receipt["detail"] = "The selected window is in the foreground.";
                }
                else if (kind == "focus")
                {
                    receipt["confirmation"] = "confirmed";
                    receipt["detail"] = "The requested control has keyboard focus.";
                }
                else if (kind == "openMenu" || kind == "action")
                {
                    var action = kind == "openMenu" ? "ExpandCollapse.Expand" : Wire.Str(parameters, "action");
                    var provider = objects as INativeExactActionObjectProvider;
                    if (provider == null) throw new Failure("unsupported_operation", "native action unavailable");
                    var state = provider.ReadAction(target, new string[0], action, r);
                    if (state.Enabled == false || state.ExactAction == null || !state.ExactAction.Available)
                        throw new Failure("input_unavailable", "the requested action is not available");
                    var invoke = objects.Prepare(state, "native_action", action, null, r);
                    check();
                    r.Sending();
                    original.Dispatched = true;
                    receipt["dispatch"] = "unknown";
                    invoke();
                    receipt["dispatch"] = "dispatched";
                    receipt["detail"] = "Dispatched the requested foreground control action.";
                }
                else
                {
                    inner = new NativeWriteOperation(original.Original, Wire.Obj("kind", kind, "parameters", parameters)) {
                        DisplayPointer = original.DisplayPointer, DispatchEvidence = original.DispatchEvidence,
                        CheckReceiver = check
                    };
                    receipt = Wire.Object(deliver(inner));
                }
            }
            catch (Exception error)
            {
                var failure = error as Failure;
                receipt["errorCode"] = failure != null ? failure.Code : "input_unavailable";
                receipt["detail"] = error.Message;
                if (inner != null && inner.Dispatched) receipt["dispatch"] = "unknown";
            }
            finally
            {
                if (inner != null)
                {
                    original.Dispatched = inner.Dispatched;
                    original.Cleanup = inner.Cleanup;
                    if (inner.WorkerRetirementReason != null) original.RetireWorker(inner.WorkerRetirementReason);
                }
            }
            // Here activation is the requested action. A failed recheck after
            // restoration or activation cannot imply the desktop was untouched.
            if (kind == "showWindow")
            {
                bool confirmed = receipt["errorCode"] == null;
                if (r.Effect)
                {
                    original.Dispatched = r.Dispatched = true;
                    receipt["dispatch"] = confirmed ? "dispatched" : "unknown";
                }
                var effect = Wire.Obj("stage", "input", "device", "focus", "transport", "activation",
                    "mechanism", "foreground", "state", !r.Effect ? "notInvoked" : confirmed ? "invoked" : "possible");
                receipt["impact"] = Wire.Obj("coverage", "partial", "effects", new[] { effect },
                    "foregroundChanged", "unknown", "clipboardRestoration", "notUsed");
            }
            receipt["cleanup"] = original.Cleanup;
            receipt["preparation"] = preparation.Cast<object>().Concat(Wire.Array(receipt["preparation"])).ToArray();
            if (original.DispatchEvidence) r.SystemInput.Include(receipt);
            return receipt;
        }
    }
}
