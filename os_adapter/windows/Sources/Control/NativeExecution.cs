// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;

namespace ComputerUse.Windows
{
    // The native adapter supplies facts and exactly one addressed mutation.
    // Python chooses which declared action represents the user's intention.
    internal sealed class NativeExecution
    {
        static readonly string[] ObjectCapabilities = { "nativeBoundContracts",  "nativeUnitReadinessV2",
                                                        "nativeActionIntents",   "nativeWindowScope",
                                                        "nativeTextReplacement", "desktopCoordination",
                                                        "nativeClickPipelineV1", "nativeClickPipelineV3", "nativeIntentEvidenceV1",
                                                        "nativeActionIntentOffersV1",
                                                        "nativeDirectedFallbackV1", "nativeWindowCloseBinding",
                                                        "nativeDispatchEvidenceV1" };
        internal string[] Capabilities
        {
            get {
                return ObjectCapabilities.Concat(keyboard == null ? new string[0] : new[] { "nativeKeyboardIntents" })
                    .Concat(keyboard != null && keyboard.SupportsText ? new[] { "nativeTextInput" } : new string[0])
                    .Concat(pointer == null ? new string[0] : new[] { "nativePointer" })
                    .Concat(pointer != null && pointer.SupportsElements ? new[] { "nativeElementPointer" }
                                                                        : new string[0])
                    .Concat(pointer != null && pointer.SupportsDesktop ? new[] { "nativeDesktopInput" } : new string[0])
                    .Concat(new[] { "nativeGlobalInputIntentsV1" })
                    .Concat(SupportsShowWindow ? new[] { "nativeGlobalInput:showWindow" } : new string[0])
                    .Concat(SupportsGlobalPointer && pointer.ForegroundWindow != null && desktopKeyboard != null
                            ? new[] { "nativeForegroundInputV1" } : new string[0])
                    .Concat(desktopKeyboard != null || SupportsGlobalPointer || SupportsShowWindow
                            ? new[] { "nativeGlobalInput" } : new string[0])
                    .Concat(desktopKeyboard == null ? new string[0] : new[] { "nativeGlobalInput:key" })
                    .Concat(desktopKeyboard != null && desktopKeyboard.SupportsText ? new[] { "nativeGlobalInput:insert" } : new string[0])
                    .Concat(desktopKeyboard != null && desktopKeyboard.SupportsPaste ? new[] { "nativeGlobalInput:paste" } : new string[0])
                    .Concat(SupportsGlobalPointer ? new[] { "nativeGlobalInput:click", "nativeGlobalInput:scroll",
                                                           "nativeGlobalInput:drag", "nativePointLocation", "nativeGlobalWindowClickV1" } : new string[0])
                    .Concat(heldDrag == null ? new string[0] : new[] { "nativeGlobalInput:drag_begin", "nativeGlobalInput:drag_move",
                                                                        "nativeGlobalInput:drag_end", "nativeHeldDragStateV1" })
                    .Concat(appDrag == null ? new string[0] : new[] { "nativeAppHeldDragV1", "nativeAppInput:drag_begin",
                                                                        "nativeAppInput:drag_move", "nativeAppInput:drag_end" })
                    .Concat(currentReceiver == null ? new string[0] : new[] { "nativeCurrentReceiver" })
                    .Concat(scroll == null ? new string[0] : new[] { "nativeScrollPattern" })
                    .ToArray();
            }
        }

        readonly INativeObjectProvider provider;
        readonly NativeObjectPipeline objects;
        readonly NativeClickPipeline clicks;
        readonly NativeKeyboard keyboard;
        readonly NativeKeyboard desktopKeyboard;
        readonly NativePointer pointer;
        readonly NativeScroll scroll;
        readonly INativeCurrentReceiverProvider currentReceiver;
        readonly INativeHeldDrag heldDrag;
        readonly INativeAppDragEndpoints appDrag;
        bool SupportsGlobalPointer
        {
            get { return pointer != null && pointer.SupportsGlobal; }
        }
        bool SupportsShowWindow
        {
            get { return pointer != null && pointer.ForegroundWindow != null; }
        }

        internal object LocatePoint(Dictionary<string, object> target, object pixel, Request r)
        {
            if (!SupportsGlobalPointer)
                throw new Failure("unsupported_operation", "point location is unavailable");
            var point = pointer.Locate(target, pixel, r);
            r.Check();
            return Wire.Obj("point", Wire.Obj("x", point.X, "y", point.Y));
        }
        internal NativeExecution(INativeObjectProvider provider, NativeKeyboard keyboard = null,
                                 NativePointer pointer = null, NativeScroll scroll = null,
                                 NativeKeyboard desktopKeyboard = null,
                                 INativeCurrentReceiverProvider currentReceiver = null, INativeHeldDrag heldDrag = null,
                                 INativeAppDragEndpoints appDrag = null)
        {
            this.heldDrag = heldDrag;
            this.appDrag = heldDrag is INativeAppHeldDrag ? appDrag : null;
            this.provider = provider;
            this.objects = new NativeObjectPipeline(provider);
            this.keyboard = keyboard;
            this.pointer = pointer;
            this.scroll = scroll;
            this.desktopKeyboard = desktopKeyboard;
            this.currentReceiver = currentReceiver;
            this.clicks = new NativeClickPipeline(objects, pointer, provider as INativeMenuOwner);
        }

        internal IDisposable Acquire(Request r)
        {
            if (heldDrag != null) heldDrag.Admit("other", Wire.Obj(), false, r);
            return provider.Acquire(r);
        }

        internal void Validate(Dictionary<string, object> intent, Dictionary<string, object> target)
        {
            if (NativeBinding.IsGlobal(target))
            {
                string kind = (string)intent["kind"];
                if (NativeForegroundInput.Handles(intent))
                {
                    if (!SupportsShowWindow || kind != "showWindow" && (!SupportsGlobalPointer || desktopKeyboard == null))
                        throw new Failure("unsupported_operation", "foreground input is unavailable");
                    new NativeForegroundInput(intent, target, desktopKeyboard, heldDrag != null);
                }
                else if (heldDrag != null && NativeDragRequest.IsHeld(kind))
                    new NativeDragRequest(kind, Wire.Object(intent["parameters"]));
                else if (SupportsGlobalPointer && kind == "click" && Wire.Object(intent["parameters"]).ContainsKey("windowPoint"))
                    NativeGlobalWindowClick.Resolve(intent, target, pointer);
                else if (SupportsGlobalPointer && new[] { "click", "scroll", "drag" }.Contains(kind))
                    NativePointer.ValidateParameters(intent, true);
                else if (desktopKeyboard != null && new[] { "key", "insert", "paste" }.Contains(kind))
                    desktopKeyboard.ValidateIntent(intent);
                else throw new Failure("unsupported_operation", "the requested Windows desktop input is unavailable");
            }
            else if (NativeDragRequest.IsHeld((string)intent["kind"]) && appDrag != null)
            {
                if (target["surface"] == null || target["instance"] == null || target["rootWindow"] == null)
                    throw new Failure("invalid_request", "directed drag requires a bound application window");
                new NativeDragRequest((string)intent["kind"], Wire.Object(intent["parameters"]), true);
            }
            else if (Equals(intent["kind"], "drag") && target["surface"] != null)
            {
                if (appDrag == null) throw new Failure("input_unavailable", "no window-directed drag provider is available");
                new NativeWindowDrag(target, intent);
            }
            else if (pointer != null && (NativePointer.Intent(intent, target) || pointer.ElementIntent(intent, target)))
                pointer.Validate(intent, target);
            else if (target["surface"] == null)
                throw new Failure("unsupported_operation", "captured desktop input supports pointer intents");
            else if (target["capture"] != null)
                throw new Failure("unsupported_operation", "this native unit does not implement the captured-image intent");
            else if ((string)intent["kind"] == "scroll" && scroll != null)
                NativeScroll.Validate(intent);
            else if (KeyboardIntent(intent) && keyboard != null)
                keyboard.ValidateIntent(intent);
            else
                ValidateIntent(intent);
        }

        static bool KeyboardIntent(Dictionary<string, object> intent)
        {
            return new[] { "focus", "key", "insert", "paste" }.Contains((string)intent["kind"]);
        }

        internal static void ValidateIntent(Dictionary<string, object> intent)
        {
            string kind = Wire.Str(intent, "kind");
            var p = Wire.Object(intent["parameters"]);
            if (kind == "replace")
            {
                Wire.Keys(p, "text");
                string text = Wire.Str(p, "text", true);
                NativeText.Validate(text);
            }
            else if (kind == "action")
            {
                Wire.Keys(p, "action");
                if (Wire.Str(p, "action").Length > 16384)
                    throw new Failure("invalid_request", "native action name is too long");
            }
            else if (kind == "openMenu")
                Wire.Keys(p, "");
            else if (kind == "click")
            {
                Wire.Keys(p, "", "button,count");
                if (p.ContainsKey("button") && !new[] { "left", "right", "middle" }.Contains(Wire.Str(p, "button")))
                    throw new Failure("invalid_request", "invalid click button");
                if (p.ContainsKey("count"))
                    Wire.Num(p, "count", 1, 2, true);
                if (p.ContainsKey("button") && (string)p["button"] != "left" ||
                    p.ContainsKey("count") && Convert.ToInt32(p["count"]) != 1)
                    throw new Failure("unsupported_operation",
                                      "this object unit cannot synthesize right or repeated pointer clicks");
            }
            else
                throw new Failure(
                    "unsupported_operation",
                    "this Windows native slice provides addressed actions and whole-value replacement only");
        }

        internal object InspectCurrentReceiver(NativeWriteOperation operation, Dictionary<string, object> target,
                                               Request r)
        {
            if (currentReceiver == null)
                throw new Failure("unsupported_operation", "native current receiver discovery is unavailable");
            if (operation.Dispatched)
                throw new Failure("execution_unknown", "current receiver discovery cannot follow dispatched input");
            var evidence = operation.Receiver(currentReceiver, target, r);
            r.Check();
            return Wire.Obj("kind", "inputContext", "binding", new Dictionary<string, object>(target), "observed",
                            "observation:" + Guid.NewGuid().ToString("N"), "targetLabel", "Current receiver container",
                            "identity", "yes", "withinScope", "yes", "enabled", "unknown", "blockedBy", new string[0],
                            "primitives", new object[0], "within", new string[0], "input",
                            Wire.Obj("foregroundSurface", null, "keyboardSurface", null, "focusedNode", null,
                                     "focusAncestors", new string[0], "editor", null, "editorOwner", null,
                                     "selectionKnown", "unknown", "geometryCurrent", "unknown", "windowRoute",
                                     "unknown", "currentReceiver", evidence.WireValue()));
        }

        internal object Inspect(NativeWriteOperation operation, Dictionary<string, object> target, string[] within,
                                Request r)
        {
            operation.Bind(target, within);
            operation.Contracts.Clear();
            // A captured drag still addresses two endpoints. Resolving a
            // single click point would lose the release location.
            if (Equals(operation.Intent["kind"], "drag") && target["surface"] != null && appDrag != null)
                return NativeWindowDrag.Inspect(operation, target, within, r);
            Dictionary<string, object> directEdit = null;
            if (r.MinimumInput)
            {
                if (target["surface"] == null)
                    throw new Failure("invalid_request", "original-address inspection needs a retained window");
                if (pointer != null && NativePointer.Intent(operation.Intent, target))
                    return pointer.Inspect(operation, target, within, r);
                // The address may be the first inspection on a short budget.
                // Stop at a usable offer, but don't discard an independent
                // object method when the window can't reach this element.
                if (keyboard != null && Equals(operation.Intent["kind"], "replace"))
                {
                    directEdit = Wire.Object(keyboard.Inspect(operation, target, within, r));
                    if (target["node"] == null || Wire.Array(directEdit["primitives"]).Length != 0)
                        return directEdit;
                }
            }
            if (NativePointer.Intent(operation.Intent, target) && pointer != null)
            {
                var point = pointer.Inspect(operation, target, within, r);
                return scroll != null && target["surface"] != null && Equals(operation.Intent["kind"], "scroll")
                    ? scroll.InspectPoint(operation, target, within, point, r) : point;
            }
            if ((string)operation.Intent["kind"] == "scroll" && scroll != null)
                return InspectElementScroll(operation, target, within, r);
            if (KeyboardIntent(operation.Intent) && keyboard != null)
            {
                var keyboardFacts = Wire.Object(keyboard.Inspect(operation, target, within, r));
                if (r.MinimumInput && (target["node"] == null || Wire.Array(keyboardFacts["primitives"]).Length != 0))
                    return keyboardFacts;
                var inserts = provider as INativeSelectionInsertProvider;
                if ((string)operation.Intent["kind"] == "insert")
                {
                    // Reuse the exact local receiver already resolved for this call.
                    // The independent UIA offer remains available when it has no Edit HWND.
                    var localEdit = operation.Contracts.Values.Select(item => item.WindowKeyboard)
                        .OfType<INativeWindowSelectionInsert>().FirstOrDefault();
                    var offer = localEdit == null ? null : NativePointerProperty.Optional(
                        () => localEdit.SelectionInsert(operation.AppInsertPin, r), r);
                    bool inheritedWindow = false;
                    if (offer == null && target["node"] != null && inserts != null)
                        offer = NativePointerProperty.Optional(
                            () => inserts.OfferSelectionInsert(target, within, r, out inheritedWindow), r);
                    r.Check();
                    // Both selection providers ran. An element whose HWND
                    // comes from an ancestor has no standalone Edit address.
                    // This evidence never alters the offered keyboard routes.
                    if (offer == null && inheritedWindow)
                        keyboardFacts["selectionIssue"] = "ancestorWindow";
                    if (offer != null)
                    {
                        var contract = new NativeInputContract { Id = "primitive:" + Guid.NewGuid().ToString("N"),
                                                                 Unit = "native_text_edit",
                                                                 Target = new Dictionary<string, object>(target),
                                                                 Within = (string[])within.Clone(),
                                                                 Role = offer.Initial.Role,
                                                                 Supported = true,
                                                                 Text = true,
                                                                 SelectionInsert = offer,
                                                                 AppInsertPin = operation.AppInsertPin };
                        operation.Contracts.Add(contract.Id, contract);
                        var primitive =
                            Wire.Obj("id", contract.Id, "unit", contract.Unit, "channel", "object", "globalInput", "no", "supported", "yes",
                                     "readiness", "yes", "pending", new string[0], "backgroundPreparation", "no",
                                     "preparationOptions", new string[0]);
                        keyboardFacts["primitives"] =
                            Wire.Array(keyboardFacts["primitives"]).Concat(new[] { primitive }).ToArray();
                    }
                }
                return keyboardFacts;
            }
            string explicitAction = (string)operation.Intent["kind"] == "action"
                                        ? (string)Wire.Object(operation.Intent["parameters"])["action"] : null;
            var exactProvider = explicitAction == null ? null : provider as INativeExactActionObjectProvider;
            if (target["node"] == null && (exactProvider == null || explicitAction != "Window.Close"))
                throw new Failure("invalid_request", "object input needs an observed native element");
            var valueProvider = (string)operation.Intent["kind"] == "replace"
                                    ? provider as INativeValueReplacementObjectProvider : null;
            var clickProvider = operation.ClickV1 ? provider as INativeClickObjectProvider : null;
            Dictionary<string, object> pointerFacts = null;
            string pointerUnavailable = null;
            var parameters = Wire.Object(operation.Intent["parameters"]);
            bool ordinary = (!parameters.ContainsKey("button") || (string)parameters["button"] == "left") &&
                            (!parameters.ContainsKey("count") || Convert.ToInt32(parameters["count"]) == 1) &&
                            (!parameters.ContainsKey("pointerOnly") || !(bool)parameters["pointerOnly"]);
            if (pointer != null && pointer.ElementIntent(operation.Intent, target))
            {
                try
                {
                    pointerFacts = Wire.Object(pointer.Inspect(operation, target, within, r));
                    if (r.MinimumInput && (!ordinary || Wire.Array(pointerFacts["primitives"]).Length != 0))
                        return pointerFacts;
                }
                catch (Exception error)
                {
                    if (!ordinary || operation.InputTerminated || !NativePointerProperty.ProbeFailure(error))
                        throw;
                    r.Check();
                    pointerUnavailable = error.Message;
                    // Geometry absence may leave an independent object action.
                    // No pointer input or focus preparation has been sent.
                }
            }
            Func<NativeObjectState> readObject = () =>
                valueProvider != null ? valueProvider.ReadValueReplacement(target, within, r)
                : exactProvider != null ? exactProvider.ReadAction(target, within, explicitAction, r)
                : clickProvider == null ? provider.Read(target, within, r) : clickProvider.ReadClick(target, within, r);
            bool canType = valueProvider != null && keyboard != null && keyboard.SupportsText;
            var state = pointerFacts != null || canType
                ? NativePointerProperty.Optional(readObject, r) : readObject();
            r.Check();
            if (state == null)
            {
                if (pointerFacts != null) return pointerFacts;
                if (directEdit != null) return directEdit;
                if (canType) return keyboard.Inspect(operation, target, within, r);
                throw new Failure("input_unavailable", "the addressed object did not expose its requested action");
            }
            if (state.DispatchMenu != null && (!operation.DirectedInput || !operation.ActionIntentOffers))
                state.Actions = new string[0];
            bool plainClick = operation.ClickV1 && target["node"] != null && target["capture"] == null && ordinary;
            string primaryAction = null;
            bool secondary = false;
            if (plainClick)
            {
                var expansion = provider as INativeExpansionObjectProvider;
                if (NativeClickAction.ExpansionTarget(state) && expansion != null)
                {
                    var updated = NativePointerProperty.Optional(() => expansion.ReadExpansion(target, within, r), r);
                    r.Check();
                    if (updated != null)
                    {
                        if (updated.Role == null) updated.Role = state.Role;
                        state = updated;
                    }
                }
                primaryAction = NativeClickAction.Ordinary(state, operation.ActionIntentOffers, out secondary);
            }
            string alternate = operation.ActionIntentOffers && primaryAction == NativeClickAction.LegacyDefault
                ? NativeClickAction.ButtonPattern(state) : null;
            var primitives = new List<object>();
            string kind = (string)operation.Intent["kind"];
            Action<string, string, bool?> declare = (unit, action, supported) =>
            {
                if (operation.ClickV1 && unit == "native_action" && !plainClick)
                    return;
                var contract = new NativeInputContract { Id = "primitive:" + Guid.NewGuid().ToString("N"),
                                                         Target = new Dictionary<string, object>(target),
                                                         Within = (string[])within.Clone(),
                                                         Unit = unit,
                                                         Action = action,
                                                         ActionIntent = operation.ActionIntentOffers && action != null ? kind : null,
                                                         Role = state.Role,
                                                         SelectionInsert = kind == "replace" ? state.SelectionReplacement : null,
                                                         ExplicitAction = kind == "action" };
                bool qualifiedAction = operation.ClickV1 && primaryAction != null &&
                                       (action == primaryAction || action == alternate);
                contract.FixedClickChoice = qualifiedAction;
                operation.Contracts.Add(contract.Id, contract);
                var item = Wire.Obj("id", contract.Id, "unit", unit, "channel", "object", "globalInput", "no", "supported",
                                    supported == true    ? "yes"
                                    : supported == false ? "no"
                                                         : "unknown",
                                    "readiness", supported == true ? "yes" : "no", "pending", new string[0],
                                    "backgroundPreparation", "no");
                if (action != null)
                    item["action"] = Wire.Obj("name", action, "description", action);
                if (operation.ActionIntentOffers && kind == "openMenu" &&
                    (action == "ExpandCollapse.Expand" || action == NativeClickAction.OpenSubmenu ||
                     action == NativeClickAction.ShowMenu))
                    item["satisfiesIntent"] = "openMenu";
                if (operation.ClickV1)
                {
                    contract.Click = new NativeClickOffer((state.DispatchMenu != null ? "windows." : "windows.uia.") + action, "semantic", "object_action",
                                                          supported == true ? "ready" : "unavailable",
                                                          supported == true ? null : "The selected UIA method is unavailable.",
                                                          new string[0]);
                    var click = contract.Click.WireValue();
                    if (operation.ClickEquivalence)
                        click["equivalence"] = qualifiedAction && !secondary && state.Enabled == true ? "elementClick" : "fallbackOnly";
                    item["click"] = click;
                }
                else item["preparationOptions"] = new string[0];

                primitives.Add(item);
            };
            bool? replacementSupported = state.SelectionReplacement != null ? (bool?)true : state.Replaceable;
            if (kind == "replace")
                declare(state.SelectionReplacement == null ? "native_value_replace" : "native_text_edit", null, replacementSupported);
            else if (exactProvider != null)
            {
                if (state.ExactAction == null || state.ExactAction.Name != explicitAction)
                    throw new Failure("input_unavailable", "the requested exact UIA action evidence was not returned");
                declare("native_action", explicitAction, state.ExactAction.Available);
            }
            else if (operation.ActionIntentOffers && kind == "openMenu")
            {
                var actions = NativeClickAction.MenuActions(state);
                if (actions.Length == 0 &&
                    state.Role == "ControlType.MenuItem" && state.Expanded == true)
                    declare("native_action", NativeClickAction.OpenSubmenu, true);
                foreach (var action in actions) declare("native_action", action, true);
            }
            else if (operation.ActionIntentOffers)
            {
                if (primaryAction != null)
                {
                    declare("native_action", primaryAction, true);
                    if (alternate != null) declare("native_action", alternate, true);
                }
            }
            else
                foreach (string action in state.Actions.Distinct())
                    declare("native_action", action, true);
            var result =
                Wire.Obj("kind", "inputContext", "binding", new Dictionary<string, object>(target), "observed",
                         "observation:" + Guid.NewGuid().ToString("N"), "targetLabel",
                         String.IsNullOrWhiteSpace(state.Label) ? "Native control" : state.Label, "identity", "yes",
                         "withinScope", "yes", "enabled",
                         state.Enabled == true    ? "yes"
                         : state.Enabled == false ? "no"
                                                  : "unknown",
                         "blockedBy", new string[0], "primitives", primitives, "nativeRole", state.Role,
                         "actionsComplete", state.ActionsComplete, "within", within, "input",
                         Wire.Obj("foregroundSurface", null, "keyboardSurface", null, "focusedNode", null,
                                  "focusAncestors", new string[0], "editor", null, "editorOwner", null,
                                  "selectionKnown", "unknown", "geometryCurrent", "unknown", "windowRoute", "unknown"));
            if (kind == "replace" && keyboard != null && keyboard.SupportsText)
            {
                try
                {
                    var keyboardFacts = directEdit ?? Wire.Object(keyboard.Inspect(operation, target, within, r));
                    result["primitives"] = primitives.Concat(Wire.Array(keyboardFacts["primitives"])).ToArray();
                    result["input"] = keyboardFacts["input"];
                    if (keyboardFacts.ContainsKey("addressIssue")) result["addressIssue"] = keyboardFacts["addressIssue"];
                    if (keyboardFacts.ContainsKey("unavailableReason")) result["unavailableReason"] = keyboardFacts["unavailableReason"];
                }
                catch (Failure error)
                {
                    r.Check();
                    // A QUERY failure in the optional keyboard route cannot
                    // erase an independently declared native object edit.
                    // Identity, modality and cancellation still propagate;
                    // object execution performs its usual final native guards.
                    if (replacementSupported != true || r.Effect || r.Dispatched ||
                        !(NativePointerProperty.ProbeFailure(error) || error.Code == "ambiguous_target"))
                        throw;
                    result["unavailableReason"] = "The optional keyboard route is unavailable: " + error.Message;
                }
                catch (COMException)
                {
                    r.Check();
                    if (replacementSupported != true || r.Effect || r.Dispatched)
                        throw;
                    result["unavailableReason"] =
                        "The optional keyboard provider query failed; the independent object replacement remains available.";
                }
            }

            if (pointerFacts != null)
            {
                if (r.MinimumInput && primitives.Count == 0) return pointerFacts;
                result["primitives"] = primitives.Concat(Wire.Array(pointerFacts["primitives"])).ToArray();
                result["input"] = pointerFacts["input"];
            }

            if (r.MinimumInput && kind == "click" &&
                state.NoMenuSurface && primitives.Count == 0 && pointerUnavailable != null)
            {
                result["addressIssue"] = "noMenuSurface";
                result["actionsComplete"] = true;
                state.ActionUnavailable = "The original submenu and its item no longer expose a menu surface.";
            }
            var unavailable =
                new[] { state.ActionUnavailable, pointerUnavailable }.Where(x => x != null).ToArray();
            if (unavailable.Length != 0)
                result["unavailableReason"] = String.Join(" ", unavailable);
            return result;
        }

        object InspectElementScroll(NativeWriteOperation operation, Dictionary<string, object> target, string[] within, Request r)
        {
            bool wheelAllowed = pointer != null && pointer.ElementIntent(operation.Intent, target);
            if (!wheelAllowed) return scroll.Inspect(operation, target, within, r);
            if (r.MinimumInput)
            {
                var point = NativePointerProperty.Optional(() => pointer.Inspect(operation, target, within, r), r);
                if (point == null) return scroll.Inspect(operation, target, within, r);
                if (Wire.Array(Wire.Object(point)["primitives"]).Length != 0) return point;
                return NativePointerProperty.Optional(() => scroll.Inspect(operation, target, within, r), r) ?? point;
            }
            // A provider can omit or fail its ScrollPattern query while the original point remains usable.
            var sampled = NativePointerProperty.Optional(() => scroll.Inspect(operation, target, within, r), r);
            if (sampled == null)
            {
                return pointer.Inspect(operation, target, within, r);
            }
            var pattern = Wire.Object(sampled);
            var declared = Wire.Object(Wire.Array(pattern["primitives"])[0]);

            // This candidate uses the same retained node, scope and window. No input is sent while locating it.
            try
            {
                var wheel = Wire.Object(pointer.Inspect(operation, target, within, r));
                var scrollContract = operation.Contracts[(string)declared["id"]];
                if (scrollContract.ContainingViewport != null)
                {
                    var offered = Wire.Object(Wire.Array(wheel["primitives"])[0]);
                    var wheelPlan = operation.Contracts[(string)offered["id"]];
                    string direction = Wire.Str(Wire.Object(operation.Intent["parameters"]), "direction");
                    wheelPlan.CheckScrollViewport = request => scroll.RequireWheelViewport(scrollContract, direction, request);
                }
                pattern["primitives"] = Wire.Array(pattern["primitives"]).Concat(Wire.Array(wheel["primitives"])).ToArray();
                pattern["input"] = wheel["input"];
            }
            catch (Exception e)
            {
                r.Check();
                if (operation.InputTerminated || !NativePointerProperty.ProbeFailure(e)) throw;
                pattern["unavailableReason"] = e.Message;
            }
            return pattern;
        }

        internal object Execute(NativeWriteOperation operation, Dictionary<string, object> command, Request r,
                                string operationId = null, long? step = null)
        {
            // Even preparation and a zero-dispatch refusal invalidate the previous observation.
            operation.ReservedAddressResult = null;
            var target = Wire.Object(command["target"]);
            string kind = (string)command["kind"];
            if (NativeBinding.IsGlobal(operation.Original) || NativeBinding.IsGlobal(target) || kind == "global_input")
            {
                if (!NativeBinding.IsGlobal(target) || !NativeWriteOperation.Same(operation.Original, target))
                    throw new Failure("stale_target", "global input cannot change the original session scope");
                if (kind != "global_input" || !Equals(command["primitiveId"], "global") || (bool)command["foreground"])
                    throw new Failure("invalid_request", "global input has no object contract or foreground preparation");
                string intent = (string)operation.Intent["kind"];
                if (NativeForegroundInput.Handles(operation.Intent))
                {
                    var input = new NativeForegroundInput(operation.Intent, target, desktopKeyboard, heldDrag != null);
                    return input.Execute(operation, pointer, provider, r,
                                         inner => Execute(inner, command, r));
                }
                if (heldDrag != null && NativeDragRequest.IsHeld(intent))
                {
                    var receipt = Wire.Object(heldDrag.Execute(intent, Wire.Object(operation.Intent["parameters"]), operation.Original, r));
                    operation.Dispatched = !Equals(receipt["dispatch"], "notDispatched");
                    operation.Cleanup = (string)receipt["cleanup"];
                    r.Dispatched |= operation.Dispatched;
                    r.Effect |= operation.Dispatched;
                    if (!operation.DispatchEvidence && receipt.ContainsKey("impact") && receipt["impact"] != null)
                        Wire.Object(receipt["impact"]).Remove("systemInput");
                    return receipt;
                }
                var global = Wire.Object(SupportsGlobalPointer && intent == "click" &&
                    Wire.Object(operation.Intent["parameters"]).ContainsKey("windowPoint")
                        ? NativeGlobalWindowClick.Execute(operation, pointer, clicks, r)
                        : SupportsGlobalPointer && new[] { "click", "scroll", "drag" }.Contains(intent)
                            ? pointer.ExecuteGlobal(operation, r) : desktopKeyboard.Execute(operation, command, r));
                if (operation.DispatchEvidence) r.SystemInput.Include(global);
                return global;
            }
            NativeInputContract selected;
            bool singleDrag = Equals(operation.Intent["kind"], "drag") && target["surface"] != null;
            if (kind == "app_drag" || singleDrag)
            {
                string intent = (string)operation.Intent["kind"];
                if (appDrag == null || !(singleDrag || NativeDragRequest.IsHeld(intent)))
                    throw new Failure("unsupported_operation", "window-directed held input is unavailable");
                if ((bool)command["foreground"] ||
                    !NativeWriteOperation.Same(operation.Original, target))
                    throw new Failure("invalid_request", "application drag cannot change its original target or request activation");
                Dictionary<string, object> parameters, endpoint;
                if (singleDrag)
                {
                    if (kind != "pointer_sequence" || !operation.Contracts.TryGetValue((string)command["primitiveId"], out selected)
                        || selected.WindowDrag == null || !NativeWriteOperation.Same(target, selected.Target))
                        throw new Failure("stale_target", "the directed drag contract expired");
                    try { endpoint = selected.WindowDrag.Resolve(appDrag, r, out parameters); }
                    catch (InputAddressUnavailable conflict)
                    {
                        // A drag resolves the press point immediately before
                        // acquiring the input owner. A different control at
                        // that point is a zero on this route, not a lost reply.
                        if (!operation.RouteUnavailable(conflict, conflict.Code)) throw;
                        r.Check();
                        operation.CheckOwnership();
                        return Wire.Obj("target", target, "dispatch", "notDispatched", "detail", conflict.Message,
                                        "confirmation", "unavailable", "preparation", new string[0],
                                        "cleanup", "complete", "errorCode", conflict.Code,
                                        "retryReason", "routeUnavailable", "context", null);
                    }
                }
                else
                {
                    if (!Equals(command["primitiveId"], "app_drag"))
                        throw new Failure("invalid_request", "invalid held input contract");
                    parameters = new Dictionary<string, object>(Wire.Object(operation.Intent["parameters"]));
                    endpoint = intent == "drag_end" ? null : appDrag.Resolve(target, parameters, intent == "drag_begin", r);
                    if (endpoint != null) { parameters["x"] = endpoint["x"]; parameters["y"] = endpoint["y"]; }
                }
                if (intent != "drag_end") operation.CheckOwnership();
                var receipt = Wire.Object(((INativeAppHeldDrag)heldDrag).ExecuteApp(intent, parameters, target, endpoint, r));
                operation.Dispatched = !Equals(receipt["dispatch"], "notDispatched");
                operation.Cleanup = (string)receipt["cleanup"];
                r.Dispatched |= operation.Dispatched;
                r.Effect |= operation.Dispatched;
                return receipt;
            }
            if (operation.ClickV1)
                return clicks.Execute(operation, command, r, operationId, step);
            if (pointer != null && operation.Contracts.TryGetValue((string)command["primitiveId"], out selected) &&
                selected.Unit == "pointer_sequence")
                return pointer.Execute(operation, command, r);
            if (scroll != null && (string)command["kind"] == "native_scroll")
                return scroll.Execute(operation, command, r);
            if (keyboard != null && target["surface"] != null &&
                new[] { "key_sequence", "prepare_receiver", "clipboard_paste" }.Contains(kind))
                return keyboard.Execute(operation, command, r);
            return objects.Execute(operation, command, r);
        }
    }
    // NativeDispatchPipeline for addressed UIA objects. NativeRuntime owns the
    // cross-request resource scope and step journal. These local passes never
    // choose another route or replay after a provider callback.
}
