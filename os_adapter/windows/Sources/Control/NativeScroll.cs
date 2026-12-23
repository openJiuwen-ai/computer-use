// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;

namespace ComputerUse.Windows
{
    internal sealed class NativeScrollState
    {
        internal object Native;
        internal string Role, Label, ContainingViewport;
        internal bool? Enabled, LocatorEnabled, Scrollable;
        internal bool HasPattern;
        internal double? Percent, ViewSize;
    }

    internal interface INativeWindowViewport
    {
        NativeScrollState ReadViewport(string direction, bool needsPosition, Request request);
    }

    internal interface INativeScrollProvider
    {
        NativeScrollState Read(Dictionary<string, object> target, string[] within, string direction,
                               bool needsPosition, Request request);
        Action Prepare(NativeScrollState state, string direction, double pages, Request request);
    }

    // One UIA scroll recipe retains the original locator and its exact viewport for every page.
    internal sealed class NativeScroll
    {
        readonly INativeScrollProvider provider;
        internal NativeScroll(INativeScrollProvider provider)
        {
            this.provider = provider;
        }

        internal static void Validate(Dictionary<string, object> intent)
        {
            if ((string)intent["kind"] != "scroll")
                throw new Failure("invalid_request", "native scrolling requires a scroll intent");
            var p = Wire.Object(intent["parameters"]);
            Wire.Keys(p, "direction,pages");
            if (!new[] { "up", "down", "left", "right" }.Contains(Wire.Str(p, "direction")))
                throw new Failure("invalid_request", "invalid scroll direction");
            Wire.Num(p, "pages", double.Epsilon, 9007199254740991d);
        }

        internal static double FractionalPosition(NativeScrollState state, string direction, double pages)
        {
            if (!state.Percent.HasValue || !state.ViewSize.HasValue || Double.IsNaN(state.Percent.Value) ||
                Double.IsNaN(state.ViewSize.Value) || state.Percent < 0 || state.Percent > 100 || state.ViewSize <= 0 ||
                state.ViewSize >= 100)
                throw new Failure(
                    "input_unavailable",
                    "fractional scrolling requires the provider's current scroll percentage and viewport size");
            double delta = pages * state.ViewSize.Value / (100 - state.ViewSize.Value) * 100;
            return Math.Max(
                0, Math.Min(100, state.Percent.Value + (direction == "up" || direction == "left" ? -delta : delta)));
        }

        internal object InspectPoint(NativeWriteOperation op, Dictionary<string, object> target, string[] within,
                                     object wheel, Request r)
        {
            var plan = op.Contracts.Values.FirstOrDefault(item => item.WindowPoint is INativeWindowViewport);
            if (plan == null) return wheel;
            // Resolve the viewport before any wheel dispatch. A pattern query
            // failure does not invalidate independent HWND coordinates.
            object sampled = NativePointerProperty.Optional(() => Inspect(op, target, within, r, plan.WindowPoint), r);
            var original = op.UnavailableScrollPattern;
            if (sampled != null)
            {
                var unit = Wire.Object(Wire.Array(Wire.Object(sampled)["primitives"])[0]);
                // A missing fractional metric invalidates only the pattern.
                // Retain its viewport identity for every addressed wheel page.
                if (original == null) original = op.Contracts[(string)unit["id"]];
            }
            if (original != null && original.ContainingViewport != null)
            {
                string direction = Wire.Str(Wire.Object(op.Intent["parameters"]), "direction");
                plan.CheckScrollViewport = request => RequireWheelViewport(original, direction, request);
            }
            if (sampled == null) return wheel;
            var facts = Wire.Object(sampled);
            var pointer = Wire.Object(wheel);
            facts["primitives"] = Wire.Array(facts["primitives"]).Concat(Wire.Array(pointer["primitives"])).ToArray();
            facts["input"] = pointer["input"];
            return facts;
        }

        NativeScrollState Read(NativeInputContract contract, string direction, bool position, Request request)
        {
            var point = contract.WindowPoint as INativeWindowViewport;
            return point != null ? point.ReadViewport(direction, position, request)
                                 : provider.Read(contract.Target, contract.Within, direction, position, request);
        }

        internal object Inspect(NativeWriteOperation operation, Dictionary<string, object> target, string[] within,
                                Request r, INativeWindowPoint point = null)
        {
            if (point != null) NativePointer.ValidateParameters(operation.Intent, false);
            else
            {
                Validate(operation.Intent);
                if (target["node"] == null || target["capture"] != null)
                    throw new Failure("invalid_request", "native scrolling needs an observed scrolling element");
            }
            var p = Wire.Object(operation.Intent["parameters"]);
            bool needsPosition = Convert.ToDouble(p["pages"]) % 1 != 0;
            var state = point == null ? provider.Read(target, within, (string)p["direction"], needsPosition, r)
                : ((INativeWindowViewport)point).ReadViewport((string)p["direction"], needsPosition, r);
            if (operation.UnavailableScrollPattern != null && state.ContainingViewport != null &&
                operation.UnavailableScrollPattern.ContainingViewport != null &&
                operation.UnavailableScrollPattern.ContainingViewport != state.ContainingViewport)
                throw new Failure("stale_target", "the original scroll viewport changed before fallback");
            bool available = state.HasPattern || state.Scrollable == true;
            if (available && needsPosition)
            {
                try
                {
                    FractionalPosition(state, (string)p["direction"], 0.5);
                }
                catch (Failure)
                {
                    available = false;
                }
            }

            var contract = new NativeInputContract { Id = "primitive:" + Guid.NewGuid().ToString("N"),
                                                     Unit = "native_scroll", WindowPoint = point,
                                                     Target = new Dictionary<string, object>(target),
                                                     Within = (string[])within.Clone(),
                                                     Role = state.Role,
                                                     ContainingViewport = state.ContainingViewport,
                                                     Supported = available };
            operation.Contracts.Add(contract.Id, contract);
            bool? locatorEnabled = state.ContainingViewport == null ? state.Enabled : state.LocatorEnabled;
            return Wire.Obj("kind", "inputContext", "binding", new Dictionary<string, object>(target), "observed",
                            "observation:" + Guid.NewGuid().ToString("N"), "targetLabel",
                            String.IsNullOrWhiteSpace(state.Label) ? "Scrolling control" : state.Label, "identity",
                            "yes", "withinScope", "yes", "enabled",
                            locatorEnabled == true    ? "yes"
                            : locatorEnabled == false ? "no"
                                                     : "unknown",
                            "blockedBy", new string[0], "within", within, "nativeRole", state.Role, "actionsComplete",
                            true, "primitives",
                            new[] { Wire.Obj("id", contract.Id, "unit", contract.Unit, "channel", "object", "globalInput", "no", "supported",
                                             available                  ? "yes"
                                             : state.Scrollable == null ? "unknown"
                                                                        : "no",
                                             "readiness", available ? "yes" : "no", "pending", new string[0],
                                             "backgroundPreparation", "no", "preparationOptions", new string[0]) },
                            "input",
                            Wire.Obj("foregroundSurface", null, "keyboardSurface", null, "focusedNode", null,
                                     "focusAncestors", new string[0], "editor", null, "editorOwner", null,
                                     "selectionKnown", "unknown", "geometryCurrent", "unknown", "windowRoute",
                                     "unknown"));
        }

        internal void RequireWheelViewport(NativeInputContract original, string direction, Request request)
        {
            NativeScrollState current;
            try
            {
                current = Read(original, direction, false, request);
            }
            catch (Exception error)
            {
                request.Check();
                if (!NativePointerProperty.ProbeFailure(error)) throw;
                return; // WindowPoint.Refresh checks the retained point before each wheel dispatch.
            }
            if (current != null && current.ContainingViewport != null &&
                current.ContainingViewport != original.ContainingViewport)
                throw new Failure("stale_target", "the addressed item changed scroll viewports before wheel delivery");
        }

        static void Check(NativeScrollState state, NativeInputContract contract)
        {
            if (contract.ContainingViewport != null && state.ContainingViewport == null)
                throw new Failure("input_unavailable", "the original scroll pattern cannot identify its viewport");
            if (contract.ContainingViewport != state.ContainingViewport)
                throw new Failure("stale_target", "the original scroll item no longer belongs to the selected viewport");
            if (!state.HasPattern && state.Scrollable != true)
                throw new Failure("input_unavailable", "the addressed scroll pattern is no longer available");
        }

        internal object Execute(NativeWriteOperation operation, Dictionary<string, object> command, Request r)
        {
            var target = Wire.Object(command["target"]);
            double remaining = 0, completed = 0;
            bool inFlight = false;
            NativeInputContract contract = null;
            var result =
                Wire.Obj("target", new Dictionary<string, object>(target), "dispatch", "notDispatched", "detail",
                         "No native scrolling dispatched.", "preparation", new string[0], "confirmation", "unavailable",
                         "cleanup", "complete", "errorCode", null, "retryReason", null, "context", null);
            try
            {
                if (!operation.Contracts.TryGetValue((string)command["primitiveId"], out contract) ||
                    contract.Unit != "native_scroll" || !contract.Supported ||
                    !NativeWriteOperation.Same(contract.Target, target))
                    throw new Failure("stale_target", "the scrolling contract expired or belongs to another element");
                if ((string)command["kind"] != "native_scroll" || (bool)command["foreground"])
                    throw new Failure("invalid_request", "native scrolling cannot activate or prepare a window");
                if (contract.WindowPoint != null) NativePointer.ValidateParameters(operation.Intent, false);
                else Validate(operation.Intent);
                var p = Wire.Object(operation.Intent["parameters"]);
                string direction = (string)p["direction"];
                remaining = Convert.ToDouble(p["pages"]);
                while (remaining > 0)
                {
                    double amount = Math.Min(1, remaining);
                    bool needsPosition = amount != 1;
                    var state = Read(contract, direction, needsPosition, r);
                    Check(state, contract);
                    var mutate = provider.Prepare(state, direction, amount, r);
                    // A pattern getter can execute provider code. Recheck the
                    // exact target/scope before every page, including page two.
                    // This final guard consumes capability/boundary facts, not
                    // position metrics already consumed by the prepared recipe.
                    Check(Read(contract, direction, false, r), contract);
                    operation.CheckOwnership();
                    r.Sending();
                    operation.Dispatched = true;
                    result["dispatch"] = "unknown";
                    inFlight = true;
                    mutate();
                    inFlight = false;
                    completed += amount;
                    result["dispatch"] = "dispatched";
                    remaining -= amount;
                    r.Check();
                }

                result["detail"] = "Native scrolling returned.";
            }
            catch (Exception error)
            {
                if (completed > 0 && remaining > 0)
                    result["dispatch"] = "partial";
                var desktopCleanup = error as NativeDesktopCleanupFailure;
                if (desktopCleanup != null)
                    operation.RetireWorker(desktopCleanup.Reason);
                var failure = error as Failure ?? (desktopCleanup == null ? null : desktopCleanup.OriginalFailure);
                result["errorCode"] = failure != null        ? failure.Code
                                      : operation.Dispatched ? "execution_unknown"
                                                             : "input_unavailable";
                result["detail"] =
                    String.IsNullOrWhiteSpace(error.Message) ? "Native scrolling failed." : error.Message;
                if (completed > 0)
                    result["detail"] += " Provider calls returned for " + completed + " page(s).";
                if (inFlight)
                    result["detail"] += " The effect of the last scroll call is unconfirmed.";
                if (operation.RouteUnavailable(error, (string)result["errorCode"]))
                {
                    operation.UnavailableScrollPattern = contract;
                    result["retryReason"] = "routeUnavailable";
                }
            }

            if (inFlight || completed > 0)
                result["impact"] = Wire.Obj("coverage", "complete", "foregroundChanged", "unknown",
                    "clipboardRestoration", "notUsed", "effects", new[] {
                        Wire.Obj("stage", "input", "device", "element", "transport", "accessibility",
                                 "mechanism", "UIA.ScrollPattern", "state", inFlight ? "possible" : "invoked")
                    });
            return result;
        }
    }
}
