# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Concrete NativePort over the same supervised JSONL connection as observation.

No UI policy lives here: this module converts typed engine objects and strict
wire DTOs. Native errors keep their effect classification; input is never resent.
"""

from __future__ import annotations

import asyncio
import json
from typing import TYPE_CHECKING

from computer_use.diagnostics import local_failure, pipeline_diagnostic
from computer_use.errors import ComputerUseError
from computer_use.frames.ring import new_ring_name
from computer_use.frames.window import use_window_frames
from computer_use.interaction.read.accessibility._native import require_read_engine
from computer_use.interaction.read.accessibility.frame import NativeReadCapture, NativeReadFrame
from computer_use.native.contracts import (
    ApplicationBinding,
    Binding,
    Channel,
    Cleanup,
    ClickContinuation,
    ClickOffer,
    ClickPreparationEvidence,
    ClickReceipt,
    ClickTransportEvidence,
    Confirmation,
    CurrentReceiverEvidence,
    DesktopImpact,
    Dispatch,
    Facts,
    GlobalTarget,
    HostPolicy,
    InputContext,
    InputEffect,
    InputProgress,
    Knowledge,
    NativeImpact,
    OpenedOperation,
    PreparationImpact,
    Primitive,
    StepResult,
)
from computer_use.native.foreground_return import ForegroundReturnReceipt, current_return
from computer_use.native.legacy_intents import legacy_macos_observation_intent, legacy_text_route
from computer_use.native.lifecycle import CallLifecycle
from computer_use.native.observation_frames import ObservationFrames
from computer_use.native.preview import follow_input_preview
from computer_use.native.queries import (
    NativeNodeQuery,
    reading_foreground_tree,
    reading_write_result,
    remaining_observation_budget_ms,
)
from computer_use.protocol.captures import capture_metadata
from computer_use.protocol.primitives import utf16_length
from computer_use.protocol.records import relation_end, relation_slots
from computer_use.session.capture_options import visual_text_requested
from computer_use.session.operations import application_activity_scope, current_operation_budget

if TYPE_CHECKING:
    from computer_use.protocol.records import Record


_BINDING = dict(
    session="session", instance="instance", root_window="rootWindow", surface="surface", node="node", capture="capture"
)
_CONTEXT = dict(
    foreground_surface="foregroundSurface",
    keyboard_surface="keyboardSurface",
    focused_node="focusedNode",
    focus_ancestors="focusAncestors",
    editor="editor",
    editor_owner="editorOwner",
    selection_known="selectionKnown",
    geometry_current="geometryCurrent",
    window_route="windowRoute",
    pointer_route="pointerRoute",
)


def intent_key(intent):
    return json.dumps(intent, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def encode_fields(value, mapping):
    result = {}
    for name, wire in mapping.items():
        content = getattr(value, name)
        result[wire] = list(content) if isinstance(content, tuple) else content
    return result


def decode_binding(value):
    if value.get("global") is True:
        return GlobalTarget(value["session"])
    if "application" in value:
        return ApplicationBinding(value["session"], value["application"])
    return Binding(**{name: value[wire] for name, wire in _BINDING.items()})


def encode_target(target):
    if isinstance(target, GlobalTarget):
        return {"session": target.session, "global": True}
    return (
        dict(session=target.session, application=target.application)
        if isinstance(target, ApplicationBinding)
        else encode_fields(target, _BINDING)
    )


def decode_context(value):
    values = {
        name: value.get(wire, "unknown") if name == "pointer_route" else value[wire] for name, wire in _CONTEXT.items()
    }
    values["focus_ancestors"] = tuple(values["focus_ancestors"])
    values["pointer_hit"] = value.get("pointerHit")
    current = value.get("currentReceiver")
    if current is not None:
        values["current_receiver"] = CurrentReceiverEvidence(
            current["state"], current["node"], tuple(current["ancestors"]),
            current.get("detail", ""), current.get("source"),
        )
    for name in ("selection_known", "geometry_current", "window_route", "pointer_route"):
        values[name] = Knowledge(values[name])
    return InputContext(**values)


def decode_click_offer(value, version=None, platform=None, *, action_offers=False):
    if value is None:
        return None
    equivalence = value.get("equivalence")
    if version != "v3":
        if equivalence is not None:
            raise ValueError("A native click offered equivalence outside its negotiated version")
        # These two legacy native contracts qualified the exact click before
        # publication. Ordinary AXPress never made either guarantee.
        if platform == "macos":
            equivalence = {
                "macos.coordinateMenuPress.v1": "capturedPointClick",
                "macos.displayFieldPress.v1": "elementClick",
            }.get(value["routeFamily"])
        elif platform == "windows" and value["interaction"] == "semantic":
            equivalence = "fallbackOnly"
    elif not action_offers and platform == "windows":
        if value["interaction"] == "semantic" and equivalence is None:
            equivalence = "fallbackOnly"
    return ClickOffer(
        value["routeFamily"], value["interaction"], value["delivery"], value["admission"], value["reason"],
        tuple(value["preparationOptions"]), value["preferenceProfile"], equivalence,
    )


def decode_click_receipt(value):
    if value is None:
        return None
    transport, continuation = value["transportEvidence"], value["continuation"]
    return ClickReceipt(
        tuple(
            ClickPreparationEvidence(
                p["kind"],
                decode_binding(p["scope"]),
                Dispatch(p["dispatch"]),
                p["effect"],
                p["continuation"],
                tuple(p["observations"]),
                p["wait"],
            )
            for p in value["preparationEvidence"]
        ),
        ClickTransportEvidence(
            transport["kind"],
            transport["callEntered"],
            transport["callReturned"],
            transport["submitted"],
            transport["expected"],
        ),
        ClickContinuation(continuation["kind"], decode_binding(continuation["target"]), continuation["routeFamily"]),
    )


def decode_native_impact(value):
    if value is None:
        return None
    desktop = value.get("desktopChanges")
    detail = {}
    if any(field in value for field in ("observations", "revocationReason", "clipboardProgress", "systemInput")):
        detail["observations"] = tuple(
            {
                "stage": item["stage"],
                "time_ms": item["timeMs"],
                "source": item["source"],
                "foreground": item["foreground"],
                "activations": item["activations"],
                "focus_known": item["focusKnown"],
                "activity_known": item["activityKnown"],
            }
            for item in value.get("observations", ())
        )
        detail["revocation_reason"] = value.get("revocationReason")
        detail["clipboard_progress"] = tuple(
            {"phase": item["phase"], "status": item["status"], "time_ms": item["timeMs"], "sequence": item["sequence"]}
            for item in value.get("clipboardProgress", ())
        )
        counts = {}
        for batch in value.get("systemInput", ()):
            stage, entered, returned = batch["stage"], batch["entered"], batch["returned"]
            if stage in counts or not returned <= entered <= batch["offered"]:
                raise ValueError("protocol: inconsistent SendInput event counts")
            outstanding = entered - returned
            if batch["accepted"] > batch["offered"] - outstanding or (outstanding and not batch["uncertain"]):
                raise ValueError("protocol: inconsistent SendInput event counts")
            counts[stage] = {
                "stage": stage,
                "entered": entered,
                "returned": returned,
                "offered": batch["offered"],
                "accepted": batch["accepted"],
                "uncertain": batch["uncertain"],
                "last_error": batch["lastError"],
            }
        detail["system_input"] = tuple(counts.values())
    impact_type = DesktopImpact if detail else NativeImpact
    return impact_type(
        value["coverage"],
        tuple(InputEffect(**item) for item in value["effects"]),
        Knowledge(value["foregroundChanged"]),
        value["clipboardRestoration"],
        value.get("omittedEffects", 0),
        value.get("foregroundRestoration", "unavailable"),
        None if desktop is None else {
            "keyboard_focus": desktop["keyboardFocus"], "cursor": desktop["cursor"],
            "target_order": desktop["targetOrder"], "clipboard": desktop["clipboard"],
            "input_activity": desktop["inputActivity"], "global_input": desktop["globalInput"],
            **({"capture": desktop["capture"]} if "capture" in desktop else {}),
            **({"cursor_clip": desktop["cursorClip"]} if "cursorClip" in desktop else {}),
        },
        **detail,
    )


def decode_step_result(value, *, platform=None):
    impact = decode_native_impact(value.get("impact"))
    # macOS marks a denied transport eligible for reselection only after its
    # optional object-write notification returned. A window key-focus notification
    # shares the device and transport but has a different preparation effect.
    local_activity_only = (
        platform == "macos" and value["retryReason"] == "routeUnavailable"
        and value["errorCode"] == "permission_required" and value["dispatch"] == "notDispatched"
        and value["cleanup"] == "complete" and impact is not None and impact.coverage == "complete"
        and not impact.omitted_effects and impact.foreground_changed == Knowledge.NO
        and impact.foreground_restoration in ("notUsed", "notNeeded", "restored")
        and impact.clipboard_restoration == "notUsed"
        and tuple(e for e in impact.effects if e.state != "notInvoked") == (
            InputEffect("preparation", "focus", "process", "processApplicationActivationNotification", "invoked"),
        )
    )
    progress = value.get("inputProgress")
    return StepResult(
        decode_binding(value["target"]), Dispatch(value["dispatch"]), value["detail"],
        tuple(value["preparation"]), Confirmation(value["confirmation"]), Cleanup(value["cleanup"]),
        value["errorCode"], value["retryReason"], value["context"], value.get("application"),
        decode_click_receipt(value.get("click")), impact,
        value.get("appChangeInputBaseline"), value.get("satisfiedIntent"), value.get("observeWindowLayout", False),
        value.get("observationIntent"), local_activity_only,
        input_progress=None if progress is None else InputProgress(
            progress["unit"], progress["planned"], progress["acceptedAtLeast"], progress["confirmedAtLeast"],
            progress["moreMayHaveRun"], progress["stopReason"], tuple(progress["held"]),
        ),
    )


def _interrupted_admission(request, reply):
    """The driver acknowledged admission, but it cannot own another request."""
    detail = "The native operation was admitted, but its connection ended."
    possible = False
    if request["mode"] == "write":
        detail += " The requested input was not dispatched."
    elif request["intent"]["parameters"].get("windowVisibility"):
        prepared = reply.get("windowVisibilityPrepared")
        possible = prepared is not False
        if prepared is None:
            detail += " Window visibility preparation is unconfirmed."
        else:
            detail += " Window visibility was prepared." if prepared else " Window visibility was not prepared."
    error = ComputerUseError(
        {
            "code": "execution_unknown" if possible else "execution_failed",
            "effect": "possible" if possible else "none",
            "target": "native operation",
            "detail": detail,
        },
        method="begin",
    )
    error.scope_cleanup = "unknown"
    return error


class ConnectionPort:
    def __init__(self, connection, policy: HostPolicy):
        if connection.protocol_version != 6:
            raise ValueError("Native execution requires a protocol v6 connection")
        self.connection, self.policy = connection, policy
        self._operations = {}
        self._continuations = {}
        self._observation_frames = ObservationFrames()
        self._activity_scopes = {}
        self._handed_off = {}
        self._handoff_failures = {}
        self.capture_references: frozenset[str] = frozenset()
        self.calls = CallLifecycle(self)

    @staticmethod
    def pipeline_diagnostic(event):
        pipeline_diagnostic(event)

    @property
    def platform(self):
        return self.connection.platform

    @property
    def capabilities(self):
        return self.connection.capabilities

    @property
    def supports_address_inspection(self):
        """The peer accepts a narrower inputContext query for the original binding."""
        return "nativeDirectedFallbackV1" in self.capabilities

    @property
    def activity_scopes(self):
        return self._activity_scopes.keys()

    def _check(self, operation, *, observation_reply=False):
        expected = self._operations.get(operation)
        if expected is None or self.connection.session_identity != expected[0]:
            detail = "The native operation's connection ended; it cannot be resumed on another driver"
            if observation_reply:
                # The lease owner attaches its cleanup status to public failures.
                raise local_failure(detail, "execution_failed", "native observation")
            raise RuntimeError(detail)
        return expected[1]

    def _observation_options(self):
        if "nativeOptionalObservationBudgetV1" not in self.capabilities:
            return {}
        budget = remaining_observation_budget_ms()
        return {"observationBudgetMs": budget} if budget is not None else {}

    async def connect(self, timeout_ms):
        hello = await self.connection.connect(timeout_ms)
        return Binding(hello["session"], None, None, None)

    async def directory(self, operation, target, query, timeout_ms):
        if "nativeDirectory" not in self.capabilities:
            raise RuntimeError("This driver does not provide the native discovery contract")
        if "launchSelector" in query and (
            self.platform != "windows" or "nativeWindowsApplicationLookup" not in self.capabilities
        ):
            raise local_failure(
                "Windows launch lookup requires a supporting Windows driver", "unsupported_operation"
            )
        if "windowTitle" in query and (
            self.platform != "windows"
            or not {"nativeWindowTitleSelection", "nativeStrictWindowRead"} <= set(self.capabilities)
        ):
            raise local_failure(
                "exact window title selection requires a supporting Windows driver", "unsupported_operation"
            )
        if "rootWindow" in query and (
            self.platform != "windows" or "nativeStrictWindowRead" not in self.capabilities
        ):
            raise local_failure(
                "strict window collection requires a supporting Windows driver", "unsupported_operation"
            )
        self._check(operation)
        default_surfaces = query["kind"] == "surfaces" and "profile" not in query and self.platform == "macos"
        if default_surfaces and reading_foreground_tree.get() and "nativeForegroundTreeV1" in self.capabilities:
            query = dict(query, profile="foreground")
        windows_surfaces = query["kind"] == "surfaces" and self.platform == "windows"
        prime = windows_surfaces and reading_foreground_tree.get() and "nativeReadChangePollV1" in self.capabilities
        if prime and "profile" not in query and "includeAccessibility" not in query:
            query = {**query, "profile": "foreground"}
        if windows_surfaces and reading_write_result.get() and "nativeVisualResponseV1" in self.capabilities:
            # Discover newly owned windows after the existing pixel grace.
            # Ordinary discovery and input preparation do not request it.
            query = dict(query, settleVisualInput=True)
        result = await self.connection.request(
            "inspect",
            {"operation": operation, "target": encode_fields(target, _BINDING), "query": query,
             **(self._observation_options() if query["kind"] == "surfaces" else {})},
            dict(timeoutMs=timeout_ms),
        )
        self._check(operation, observation_reply=True)
        invalid_result = (
            True
            if (
                result["kind"] != query["kind"]
                or result["session"] != target.session
                or query["kind"] == "windowCatalogue" and result["appName"] != query["appName"]
                or query["kind"] in ("surfaces", "roots")
                and result["application"] != query["application"]
                or result["platform"] != self.platform
                or query["kind"] == "applications" and (
                    any(result.get(key) != query.get(key)
                        for key in ("path", "installation", "launchSelector", "runningHint", "runningOnly"))
                    or ("endedApplications" in result) != (query.get("includeEnded") is True)
                )
            )
            else False
        )
        if invalid_result:
            raise ValueError("Native discovery changed the requested session or application")
        if "windowTitle" in query and result.get("windowTitle", {}).get("title") != query["windowTitle"]:
            raise ValueError("Native discovery changed the requested window caption")
        if (
            query["kind"] == "surfaceBatch"
            and [entry["application"] for entry in result["entries"]] != query["applications"]
        ):
            raise ValueError("Native discovery changed the requested application order or coverage")
        viewer = getattr(self.connection, "preview_targets", None)
        if viewer is not None:
            viewer.remember(self.connection, result)
        return result

    async def begin(self, intent, target, timeout_ms):
        return await self._begin(self._intent_payload(intent, target), "write", target, timeout_ms)

    def _intent_payload(self, intent, target=None):
        value = dict(kind=intent.kind, parameters=dict(intent.parameters))
        if self.platform == "macos" or isinstance(target, GlobalTarget):
            value["globalInput"] = intent.global_input
        activate = intent.kind == "launch" and intent.activate_on_launch
        if activate and self.platform == "macos" and "nativeForegroundLaunchV1" in self.capabilities:
            value["activateOnLaunch"] = True
            if "nativeSpotlightLaunchV1" in self.capabilities and self.policy.allow_global_input:
                value["preferSpotlight"] = True
        return value

    async def begin_read(self, target, timeout_ms, *, window_visibility=False, window_capture_catalogue=False):
        parameters = {"windowVisibility": True} if window_visibility else {}
        if window_capture_catalogue:
            parameters["windowCaptureCatalogue"] = True
        return await self._begin(dict(kind="read", parameters=parameters), "read", target, timeout_ms)

    async def _begin(self, intent, mode, target, timeout_ms):
        self.calls.check_begin(intent["kind"], mode, target)
        original = intent_key(intent)
        version = None
        if mode == "write" and intent["kind"] == "click" and not isinstance(target, GlobalTarget):
            for candidate, capability in (
                ("v3", "nativeClickPipelineV3"),
                ("v2", "nativeClickPipelineV2"),
                ("v1", "nativeClickPipelineV1"),
            ):
                if capability in self.capabilities:
                    version = candidate
                    break
        request = dict(intent=json.loads(original), mode=mode, target=encode_target(target))
        scope = application_activity_scope.get()
        if scope and mode == "write" and (intent["kind"] != "reopen"):
            if (
                self.platform == "macos"
                and (not isinstance(target, GlobalTarget))
                and ("nativeAppActivityScopesV1" in self.capabilities)
            ):
                request["activityScope"] = scope
                self._activity_scopes.setdefault(scope, set()).add(self.connection.session_identity)
        if version is not None:
            request["clickContract"] = version
        action_offers = (
            mode == "write" and isinstance(target, Binding) and (version == "v3" or intent["kind"] == "openMenu")
            and "nativeActionIntentOffersV1" in self.capabilities
        )
        if action_offers:
            request["actionIntentOffers"] = "v1"
        intent_evidence = (
            mode == "write"
            and isinstance(target, Binding)
            and target.node is not None
            and (
                intent["kind"] in ("insert", "replace", "paste", "openMenu")
                and "nativeIntentEvidenceV1" in self.capabilities
                or (
                    self.platform == "macos"
                    and intent["kind"] == "action"
                    and "nativeWindowRaiseEvidenceV1" in self.capabilities
                )
            )
        )
        if intent_evidence:
            request["intentEvidence"] = "v1"
        if mode == "write" and "nativeDispatchEvidenceV1" in self.capabilities:
            request["dispatchEvidence"] = "v1"
        generation = self.connection.session_identity
        value = await self.connection.request("begin", request, dict(timeoutMs=timeout_ms))
        # A buffered EOF can retire this operation before its waiter resumes.
        admitted = self.connection.session_identity
        if admitted is None or generation is not None and generation != admitted:
            raise _interrupted_admission(request, value)
        if value.get("dispatchEvidence") != request.get("dispatchEvidence"):
            self.calls.retired = True
            raise ValueError("Native begin did not preserve dispatch evidence negotiation")
        if value.get("actionIntentOffers") != request.get("actionIntentOffers"):
            self.calls.retired = True
            raise ValueError("Native begin did not acknowledge the requested action intent offers")
        if value.get("intentEvidence") != request.get("intentEvidence"):
            self.calls.retired = True
            raise ValueError("Native begin did not acknowledge the requested intent evidence")
        if value.get("clickContract") != version:
            self.calls.retired = True
            raise ValueError("Native begin did not acknowledge the requested click contract")
        bound = decode_binding(value["target"])
        if mode == "write":
            follow_input_preview(self.connection, target, bound, intent)
        # Only an addressed write may retain desktop observations across the
        # public read suffix. Nested read leases and Computer keep ordinary cleanup.
        addressed = mode == "write" and isinstance(target, Binding) and target.root_window is not None
        self._operations[value["operation"]] = (
            admitted, original, version, action_offers, addressed,
            "dispatchEvidence" in request,
        )
        return OpenedOperation(
            value["operation"], bound, version, value.get("appChangeBaseline"),
            value.get("windowVisibilityPrepared"),
        )

    async def compact_activity_scope(self, scope, covered_by):
        session = self.connection.session_identity
        key = (scope, session)
        if ("nativeClosedActivityHandoffV1" not in self.capabilities
                or session not in self._activity_scopes.get(scope, ()) or key in self._handoff_failures):
            return (), False
        try:
            with self.connection.retain_session(session):
                receipt = await self.connection.request(
                    "compactActivityScope",
                    {"activityScope": scope, "coveredBy": list(covered_by)},
                    {"timeoutMs": 1000},
                )
        except (Exception, asyncio.CancelledError) as error:
            if covered_by:
                self._handoff_failures[key] = str(error) or type(error).__name__
            if isinstance(error, asyncio.CancelledError):
                raise
            return (), False
        peers = receipt["heldByOtherDrivers"]
        if peers:
            self._handed_off[key] = self._handed_off.get(key, 0) + peers
        return receipt["groups"], receipt["complete"]

    async def end_activity_scope(self, scope):
        # Consume the registrations before dispatch. A missing acknowledgement
        # cannot authorize a retry, including after the connection is replaced.
        reports = []
        for session in sorted(self._activity_scopes.pop(scope, ())):
            generation, identifier = session
            report = {"driverGeneration": generation, "driverSession": identifier}
            key = (scope, session)
            if key in self._handoff_failures:
                reports.append({**report, "cleanup": "unconfirmed", "reason": "activityHandoffUnconfirmed",
                                "detail": self._handoff_failures.pop(key)})
            if session != self.connection.session_identity:
                report.update(cleanup="unconfirmed", reason="driverSessionEnded")
            else:
                try:
                    with self.connection.retain_session(session):
                        receipt = await self.connection.request(
                            "endActivityScope", {"activityScope": scope}, {"timeoutMs": 2000}
                        )
                        report.update(receipt)
                except (Exception, asyncio.CancelledError) as error:  # noqa: BLE001 - keep cleanup evidence
                    report.update(
                        cleanup="unconfirmed", reason="cleanupRequestFailed", detail=str(error) or type(error).__name__
                    )
            peers = self._handed_off.pop(key, 0)
            if peers:
                report["heldByOtherDrivers"] = report.get("heldByOtherDrivers", 0) + peers
                report["releasedApplications"] = report.get("releasedApplications", 0) + peers
                reasons = report.setdefault("cleanupSkipped", [])
                if "anotherDriver" not in reasons:
                    reasons.append("anotherDriver")
            reports.append(report)
        return reports

    async def drag_state(self, gesture_id, timeout_ms=2000):
        """Sample the original connection; the owning handle retains its generation."""
        value = await self.connection.request(
            "dragState", {"gestureId": gesture_id}, {"timeoutMs": timeout_ms},
        )
        if value["gestureId"] != gesture_id:
            raise ValueError("Native drag state belongs to a different gesture")
        return value

    async def locate_point(self, target, point, timeout_ms):
        value = await self.connection.request(
            "locatePoint",
            {
                "target": encode_fields(target, _BINDING),
                "point": None if point is None else {"x": point[0], "y": point[1]},
            },
            {"timeoutMs": timeout_ms},
        )
        return value["point"]["x"], value["point"]["y"]

    async def execute_global(self, operation, target, intent, timeout_ms):
        if self._check(operation) != intent_key(self._intent_payload(intent, target)):
            raise local_failure("The global input intent is already bound", "invalid_request", "execute")
        value = await self.connection.request(
            "execute",
            {
                "operation": operation,
                "step": 1,
                "command": {
                    "kind": "global_input", "primitiveId": "global",
                    "target": encode_target(target), "foreground": False,
                },
            },
            {"timeoutMs": timeout_ms},
        )
        if decode_binding(value["target"]) != target or "click" in value:
            self.calls.retired = True
            raise ValueError("Native global input changed its session or added an object click contract")
        return decode_step_result(value)

    async def execute_app_drag(self, operation, target, intent, timeout_ms):
        if self._check(operation) != intent_key(self._intent_payload(intent, target)):
            raise local_failure("The App drag intent is already bound", "invalid_request", "execute")
        value = await self.connection.request(
            "execute",
            {"operation": operation, "step": 1,
             "command": {"kind": "app_drag", "primitiveId": "app_drag",
                         "target": encode_target(target), "foreground": False}},
            {"timeoutMs": timeout_ms},
        )
        if decode_binding(value["target"]) != target or "click" in value:
            self.calls.retired = True
            raise ValueError("Native App drag changed its window or added an object click contract")
        return decode_step_result(value)

    async def inspect(
        self,
        operation,
        target,
        timeout_ms,
        *,
        within=(),
        actuator=None,
        receiver=None,
        basis=(),
        current_receiver=False,
        minimum=False,
    ):
        self._check(operation)
        launch = isinstance(target, ApplicationBinding)
        invalid_launch = (
            True
            if launch and (within or actuator is not None or receiver is not None or basis or current_receiver)
            else False
        )
        if invalid_launch:
            raise ValueError("Application launch cannot select an element or editor")
        query = dict(kind="launch") if launch else dict(kind="inputContext", within=list(within))
        if minimum:
            original_window = not launch and target.surface is not None
            selected = any((actuator, receiver, basis, current_receiver))
            if not self.supports_address_inspection or not original_window or selected:
                raise ValueError("Address-only inspection requires an original input binding")
            query["minimum"] = True
        if current_receiver:
            invalid_basis = (
                True
                if (
                    target.node is None
                    or target.capture is not None
                    or actuator is not None
                    or receiver is not None
                    or basis
                )
                else False
            )
            if invalid_basis:
                raise ValueError("Current receiver discovery requires an unselected element scope")
            if "nativeCurrentReceiver" not in self.capabilities:
                raise local_failure(
                    "backend does not provide nativeCurrentReceiver",
                    "unsupported_operation",
                    "inspect",
                )
            query["currentReceiver"] = True
        if actuator is not None:
            invalid_target = (
                True
                if (
                    target.node is None
                    or target.capture is not None
                    or (actuator.relation in ("containedEditor", "controlPart") and target.node == actuator.node)
                )
                else False
            )
            if invalid_target:
                raise ValueError("The actuator requires a compatible element owner")
            if actuator.relation == "controlPart" and "nativeControlParts" not in self.capabilities:
                raise local_failure(
                    "backend does not provide nativeControlParts",
                    "unsupported_operation",
                    "inspect",
                )
            if actuator.relation == "scrollPointer":
                if "nativeElementScroll" not in self.capabilities:
                    raise local_failure(
                        "backend does not provide nativeElementScroll",
                        "unsupported_operation",
                        "inspect",
                    )
                if not basis:
                    raise ValueError("An element wheel route requires semantic selection dependencies")
                if actuator.content_path and "nativeScrollContentPath" not in self.capabilities:
                    raise local_failure(
                        "backend does not provide nativeScrollContentPath",
                        "unsupported_operation",
                        "inspect",
                    )
                if actuator.anchor is not None and "nativeScrollAnchor" not in self.capabilities:
                    raise local_failure(
                        "backend does not provide nativeScrollAnchor",
                        "unsupported_operation",
                        "inspect",
                    )
                if (
                    actuator.anchor is not None
                    and actuator.anchor != target.node
                    and "nativeScrollAncestorAnchor" not in self.capabilities
                ):
                    raise local_failure(
                        "backend does not provide nativeScrollAncestorAnchor",
                        "unsupported_operation",
                        "inspect",
                    )
            query["actuator"] = actuator.wire()
        if receiver is not None:
            if target.node is None or target.capture is not None or not basis:
                raise ValueError("A receiver relation requires an element and semantic selection dependencies")
            capability = {
                "virtualFocus": "nativeVirtualFocus",
                "containedFocus": "nativeFocusMembers",
                "ancestorFocus": "nativeFocusScopes",
            }[receiver.relation]
            if capability not in self.capabilities:
                raise local_failure(
                    "backend does not provide " + capability,
                    "unsupported_operation",
                    "inspect",
                )
            query["receiver"] = receiver.wire()
        if basis:
            if "nativeSelectionBasis" not in self.capabilities:
                raise local_failure(
                    "backend does not provide nativeSelectionBasis",
                    "unsupported_operation",
                    "inspect",
                )
            query["basis"] = [entry.wire() for entry in basis]
        value = await self.connection.request(
            "inspect", dict(operation=operation, target=encode_target(target), query=query), dict(timeoutMs=timeout_ms)
        )
        if value["kind"] != query["kind"]:
            raise ValueError("Native inspection returned a different query kind")
        if tuple(value.get("within", ())) != tuple(within):
            raise ValueError("Native inspection changed the logical target constraints")
        if value.get("basis") != query.get("basis"):
            raise ValueError("Native inspection changed the semantic selection dependencies")
        if value.get("actuator") != query.get("actuator"):
            raise ValueError("Native inspection changed the selected editor")
        if value.get("receiver") != query.get("receiver"):
            raise ValueError("Native inspection changed the selected receiver relationship")
        if not launch and (value["input"].get("currentReceiver") is not None) != current_receiver:
            raise ValueError("Native inspection changed the requested current receiver observation")
        version = self._operations[operation][2]
        if any(("click" in p) != (version in ("v1", "v2", "v3")) for p in value["primitives"]):
            raise ValueError("Native primitive does not match the negotiated click contract")
        if version not in ("v2", "v3") and any(p["unit"] == "native_selection" for p in value["primitives"]):
            raise ValueError("Native selection requires the negotiated v2 click contract")
        native_intent_evidence = "nativeIntentEvidenceV1" in self.capabilities
        original_intent = json.loads(self._operations[operation][1])
        action_offers = self._operations[operation][3]
        if any("mechanismFamily" in p for p in value["primitives"]) and not self._operations[operation][4]:
            raise ValueError("An independent mechanism requires a bound window")
        if any("satisfiesIntent" in p for p in value["primitives"]) and (
            not action_offers or original_intent["kind"] != "openMenu"
        ):
            raise ValueError("Unexpected native action intent evidence")
        if any("textRoute" in p for p in value["primitives"]) and not (
            native_intent_evidence and isinstance(target, Binding) and target.node is not None
            and original_intent["kind"] in ("insert", "paste", "replace")
        ):
            raise ValueError("Native text evidence does not belong to this operation")
        # The older macOS driver physically performs AXRaise even for a covered window.
        legacy_window = (
            self.platform == "macos" and "nativeWindowRaiseEvidenceV1" not in self.capabilities
            and original_intent["kind"] == "action" and value.get("nativeRole") in (None, "", "AXUnknown", "AXWindow")
        )
        primitives = tuple(
            Primitive(
                p["id"],
                p["unit"],
                Channel(p["channel"]),
                (Knowledge.NO if legacy_window and p.get("action", {}).get("name") == "AXRaise"
                 else Knowledge(p["supported"])),
                readiness=Knowledge(p["readiness"]),
                pending=tuple(p["pending"]),
                background_preparation=Knowledge(p["backgroundPreparation"]),
                preparation_options=tuple(p["preparationOptions"]) if "preparationOptions" in p else None,
                action=p.get("action", {}).get("name"),
                action_description=p.get("action", {}).get("description"),
                click=decode_click_offer(p.get("click"), version, self.platform, action_offers=action_offers),
                global_input=Knowledge(p.get("globalInput", "unknown")),
                keyboard_editing=p.get("keyboardEditing"),
                mechanism_family=p.get("mechanismFamily"),
                satisfies_intent=p.get("satisfiesIntent"),
                text_route=(p.get("textRoute") if native_intent_evidence
                            else legacy_text_route(self.platform, original_intent, value, p)),
                preparation_impact=(
                    PreparationImpact(**{key: Knowledge(item) for key, item in p["preparationImpact"].items()})
                    if "preparationImpact" in p
                    else None
                ),
            )
            for p in value["primitives"]
        )
        if launch:
            return Facts(
                decode_binding(value["binding"]),
                value["observed"],
                value["targetLabel"],
                Knowledge.YES,
                Knowledge.YES,
                Knowledge.YES,
                (),
                primitives,
                platform=self.platform,
            )
        return Facts(
            decode_binding(value["binding"]),
            value["observed"],
            value["targetLabel"],
            Knowledge(value["identity"]),
            Knowledge(value["withinScope"]),
            Knowledge(value["enabled"]),
            tuple(value["blockedBy"]),
            primitives,
            decode_context(value["input"]),
            platform=self.connection.platform,
            native_role=value.get("nativeRole"),
            actions_complete=value.get("actionsComplete", False),
            actuator=actuator,
            receiver=receiver,
            application_menu=value.get("applicationMenu"),
            unavailable_reason=value.get("unavailableReason"),
            address_issue=value.get("addressIssue"),
            selection_issue=value.get("selectionIssue"),
            action_intent_offers=action_offers,
        )

    # Match NativePort.nodes; the adapter collects these fields into NativeNodeQuery.
    # pylint: disable-next=too-many-arguments
    async def nodes(
        self,
        operation,
        target,
        fields,
        max_nodes,
        max_depth,
        timeout_ms,
        *,
        scope_kind=None,
        children_page=None,
        relation_page=None,
        advertised_fields=None,
        follow_relations=None,
        focused_fields=None,
        primary_fields=None,
        text_content=None,
        action_detail=None,
        focused_element=None,
        visible_only=False,
        viewport_lookup=False,
        strict_window=False,
        settle_result_rows_ms=None,
    ):
        """Collect unified observation facts with their separate query scope."""

        request = NativeNodeQuery(
            fields,
            max_nodes,
            max_depth,
            children_page=children_page,
            relation_page=relation_page,
            advertised_fields=advertised_fields,
            follow_relations=follow_relations,
            focused_fields=focused_fields,
            primary_fields=primary_fields,
            text_content=text_content,
            action_detail=action_detail,
            focused_element=focused_element,
            visible_only=visible_only,
            viewport_lookup=viewport_lookup,
            strict_window=strict_window,
            settle_result_rows_ms=settle_result_rows_ms,
        )
        payload, _ = await self._nodes_payload(
            operation, target, request, timeout_ms, decode_response=require_read_engine().open_read_envelope,
            whole_window=scope_kind == "window",
        )
        return NativeReadCapture(payload.capture(scope_kind, tuple(sorted(self.capabilities))))

    async def query_nodes(self, operation, target, fields, max_nodes, max_depth, timeout_ms, **options):
        """Read exact native selection evidence for one input-resolution operation."""
        request = NativeNodeQuery(fields, max_nodes, max_depth, **options)
        _, facts = await self._nodes_payload(operation, target, request, timeout_ms)
        return facts

    async def _nodes_payload(
        self, operation: str, target: Binding, request: NativeNodeQuery, timeout_ms: int, *,
        decode_response=None, whole_window=False,
    ) -> tuple[Record | NativeReadFrame, Record | None]:
        self._check(operation)
        query = dict(kind="nodes", fields=list(request.fields), maxNodes=request.max_nodes, maxDepth=request.max_depth)
        if self.platform == "windows":
            for capability, option in (
                ("nativeReadMetadataPoolV1", "poolReadMetadata"),
                ("nativePropertyPoolV1", "poolProperties"),
            ):
                if capability in self.capabilities:
                    query[option] = True
        focused_element = request.focused_element
        if focused_element is not None:
            if self.platform != "macos" or "nativeFocusedReadV1" not in self.connection.capabilities:
                raise ValueError("This driver cannot collect a supplementary focused element")
            if focused_element is not True and focused_element is not False:
                raise ValueError("focused_element must be a boolean")
            query["focusedElement"] = focused_element
            if (
                focused_element
                and reading_write_result.get()
                and "nativePreservedWindowReadRefresh" in self.capabilities
            ):
                query["preserveWindowReadRefresh"] = True
        if request.visible_only:
            capability = {"macos": "nativeForegroundTreeV1", "windows": "nativeForegroundUiaV1"}.get(self.platform)
            if capability not in self.capabilities:
                raise ValueError("Driver cannot collect a visible foreground tree")
            query["visibleOnly"] = True
            if request.viewport_lookup:
                if "nativeViewportLookupV1" not in self.capabilities:
                    raise ValueError("Driver cannot expand a visible tree for lookup")
                query["viewportLookup"] = True
            elif reading_write_result.get() and "nativeViewportFeedbackV1" in self.capabilities:
                query["viewportFeedback"] = True
        if request.strict_window:
            if self.platform != "windows" or "nativeStrictWindowRead" not in self.capabilities:
                raise local_failure(
                    "strict window collection requires a supporting Windows driver", "unsupported_operation"
                )
            query["strictWindow"] = True
        if (
            request.settle_result_rows_ms is not None and self.platform == "macos"
            and "nativeResultRowSettling" in self.capabilities
        ):
            query["settleResultRowsMs"] = request.settle_result_rows_ms
        if request.action_detail is not None:
            if self.platform != "macos" or "nativeQueryActionProfile" not in self.connection.capabilities:
                raise ValueError("This driver cannot select an action evidence profile")
            if request.action_detail not in ("none", "names", "full"):
                raise ValueError("Invalid action evidence profile")
            query["actionDetail"] = request.action_detail
        text_content = request.text_content
        if text_content is not None:
            if self.platform != "macos" or "nativeParameterizedText" not in self.connection.capabilities:
                raise ValueError("This driver cannot capture parameterized native text")
            if text_content is not True and text_content is not False:
                raise ValueError("text_content must be a boolean")
            query["textContent"] = text_content
        if request.primary_fields is not None:
            if "nativeUiaTextLines" not in self.connection.capabilities:
                raise ValueError("This driver cannot limit line probing to primary text objects")
            query["primaryFields"] = list(request.primary_fields)
        if request.focused_fields is not None:
            if "nativeUiaTextContext" not in self.connection.capabilities:
                raise ValueError("This driver cannot limit caret probing to focused objects")
            query["focusedFields"] = list(request.focused_fields)
        if request.follow_relations is not None:
            if "nativeFollowRelations" not in self.connection.capabilities:
                raise ValueError("This driver cannot collect additional native relationships")
            query["followRelations"] = list(request.follow_relations)
        if request.advertised_fields is not None:
            if "nativeAdvertisedFields" not in self.connection.capabilities:
                raise ValueError("This driver cannot query advertised native fields")
            query["advertisedFields"] = list(request.advertised_fields)
        shares_attribute_catalogues = (
            self.platform == "macos" and "nativeAttributeCataloguePool" in self.connection.capabilities
            and (request.advertised_fields or request.follow_relations or request.text_content)
        )
        if shares_attribute_catalogues:
            query["shareAttributeCatalogues"] = True
        if request.children_page is not None and request.relation_page is not None:
            raise ValueError("Exactly one root relation page is required")
        page = request.relation_page if request.relation_page is not None else request.children_page
        property_name = (
            request.relation_page["property"] if request.relation_page is not None else self._children_property()
        )
        if request.relation_page is not None and "nativeRelationPages" not in self.connection.capabilities:
            raise ValueError("This driver cannot collect native relationship pages")
        expected = None
        if page is not None:
            query["relationPage" if request.relation_page is not None else "childrenPage"] = page
            cursor = page["cursor"]
            expected = self._continuations.get(cursor) if cursor is not None else None
            if cursor is not None and (
                expected is None or expected[:4] != (target.session, target.surface, target.node, property_name)
            ):
                raise ComputerUseError(
                    dict(
                        code="snapshot_expired",
                        effect="none",
                        target="element content",
                        detail="The continuation is no longer retained for this element and relationship.",
                    )
                )
        delta_scope = (self.platform == "macos" and focused_element) or (self.platform == "windows" and whole_window)
        full_read = decode_response is not None and delta_scope and page is None
        large_read = full_read and request.max_nodes >= 128 and request.max_depth >= 4
        if large_read and "nativeObservationDeltaV1" in self.connection.capabilities:
            decode_response = self._observation_frames.decoder(self.platform, target, query, decode_response)
        result = await self.connection.request(
            "inspect",
            {"operation": operation, "target": encode_fields(target, _BINDING), "query": query,
             **self._observation_options()},
            dict(timeoutMs=timeout_ms),
            **({"decode_response": decode_response} if decode_response is not None else {}),
        )
        self._check(operation, observation_reply=True)
        payload = result
        if decode_response is not None:
            if not isinstance(payload, NativeReadFrame):
                raise ValueError("protocol: native read did not return an observation frame")
            native_page = (
                (property_name, int(page["limit"]), (page["cursor"], *expected[4:]) if expected else None)
                if page is not None
                else None
            )
            rows = payload.native.admit_nodes(
                target.session, target.instance, target.root_window, target.surface, target.node,
                self.platform, int(request.max_nodes), tuple(request.follow_relations or ()), native_page,
            )
            self._store_continuations(
                (cursor, (session, surface, node, prop, offset, total))
                for cursor, session, surface, node, prop, offset, total in rows
            )
            return payload, None
        from computer_use.protocol.observation.adapters import decode_query_facts

        result = decode_query_facts(payload)
        if request.follow_relations is not None and not set(request.follow_relations) <= set(
            result.get("requestedRelations", ())
        ):
            raise ValueError("Native collection omitted requested relationship coverage")
        invalid_result_condition = (
            True
            if (
                result["session"] != target.session
                or result["surface"] != target.surface
                or result["platform"] != self.connection.platform
                or result["roots"] != [target.node]
                or len(result["nodes"]) > request.max_nodes
            )
            else False
        )
        if invalid_result_condition:
            raise ValueError("Native fact batch changed its requested scope or budget")
        if page is not None:
            relation = next(
                (r for r in result["relations"] if r["source"] == target.node and r["property"] == property_name), None
            )
            if relation is None:
                raise ValueError("Native page omitted its requested relation")
            if relation["state"] in ("complete", "partial") and relation["certainty"] == "confirmed":
                invalid_expected = (
                    True
                    if (
                        relation.get("offset", 0) != (expected[4] if expected else 0)
                        or expected is not None
                        and relation.get("total") != expected[5]
                        or relation_slots(relation) > page["limit"]
                    )
                    else False
                )
                if invalid_expected:
                    raise ValueError("Native page changed its continuation range or budget")
        self._remember_continuations(result, result["relations"])
        return payload, result

    async def wait_for_change(self, operation, target, after, delay_ms, timeout_ms):
        self._check(operation)
        invalid_target_condition = (
            True
            if (
                "nativeReadEvents" not in self.capabilities
                or target.node is None
                or target.capture is not None
            )
            else False
        )
        if invalid_target_condition:
            raise ValueError("Event-assisted waiting requires a compatible observed window node")
        minimum = 0 if "nativeReadChangePollV1" in self.capabilities else 1
        # pylint: disable-next=unidiomatic-typecheck
        valid_delay = type(delay_ms) is int and minimum <= delay_ms <= 400
        if not isinstance(after, str) or not after or not valid_delay:
            raise ValueError("Invalid event-assisted wait token or delay")
        result = await self.connection.request(
            "inspect",
            dict(
                operation=operation,
                target=encode_fields(target, _BINDING),
                query=dict(kind="readChange", after=after, timeoutMs=delay_ms),
            ),
            dict(timeoutMs=timeout_ms),
        )
        invalid_after_condition = (
            True
            if (
                result["kind"] != "readChange"
                or result["session"] != target.session
                or result["surface"] != target.surface
                or result["after"] != after
            )
            else False
        )
        if invalid_after_condition:
            raise ValueError("Event-assisted wait changed its observed session, window or token")
        return result

    async def app_changes(self, operation, target, application, timeout_ms, *, after=None, delay_ms=None):
        """Observe one App's native generation through a session read lease.

        The old input Window may have closed. This query neither admits input
        nor relies on its node/geometry/lifetime to observe its owning App.
        """
        self._check(operation)
        if "nativeAppChangeEvents" not in self.capabilities:
            raise ValueError("Application change observation requires nativeAppChangeEvents")
        if any(
            getattr(target, field) is not None for field in ("instance", "root_window", "surface", "node", "capture")
        ):
            raise ValueError("Application changes require a session discovery scope")
        query = dict(kind="appChanges", application=application)
        if after is not None:
            valid_token = isinstance(after, str) and bool(after)
            integer_delay = isinstance(delay_ms, int) and not isinstance(delay_ms, bool)
            if not valid_token or not integer_delay or not 1 <= delay_ms <= 400:
                raise ValueError("Invalid application change token or event-wait limit")
            query = dict(kind="waitAppChange", application=application, after=after, timeoutMs=delay_ms)
        result = await self.connection.request(
            "inspect",
            dict(operation=operation, target=encode_fields(target, _BINDING), query=query),
            dict(timeoutMs=timeout_ms),
        )
        if (
            result["kind"] != query["kind"]
            or result["session"] != target.session
            or result["application"] != application
        ):
            raise ValueError("Application change observation changed its session or application")
        if self.platform == "macos" and result.get("reason") == "event":
            events = result.get("events", ())
            lifecycle_events = {"AXSheetCreated", "AXWindowCreated", "AXUIElementDestroyed"}
            return {**result, "windowLifecycleChanged": not lifecycle_events.isdisjoint(events)}
        return result

    def _children_property(self):
        from computer_use.native.semantics import RELATIONS

        return next(key for key, meaning in RELATIONS[self.platform].items() if meaning == "children")

    def _remember_continuations(self, result, relations):
        self._store_continuations(
            (
                relation["cursor"],
                (
                    result["session"],
                    result["surface"],
                    relation["source"],
                    relation["property"],
                    relation_end(relation),
                    relation["total"],
                ),
            )
            for relation in relations
            if "cursor" in relation
        )

    def _store_continuations(self, rows):
        self._continuations.update(rows)
        while len(self._continuations) > 512:
            self._continuations.pop(next(iter(self._continuations)))

    async def query_relation(self, operation, target, relation_property, cursor, limit, timeout_ms):
        """Read exact native relation evidence for an operation's target lookup."""
        _, result = await self._relation_payload(operation, target, relation_property, cursor, limit, timeout_ms)
        return result

    async def _relation_payload(self, operation, target, relation_property, cursor, limit, timeout_ms):
        self._check(operation)
        expected = self._continuations.get(cursor) if cursor is not None else None
        if cursor is not None and (
            expected is None or expected[:4] != (target.session, target.surface, target.node, relation_property)
        ):
            raise ValueError("Relation cursor was not observed for this source and scope")
        result = await self.connection.request(
            "inspect",
            dict(
                operation=operation,
                target=encode_fields(target, _BINDING),
                query=dict(kind="relation", property=relation_property, cursor=cursor, limit=limit),
            ),
            dict(timeoutMs=timeout_ms),
        )
        payload = result
        from computer_use.protocol.observation.adapters import decode_query_facts

        batch = decode_query_facts(payload)
        if len(batch["relations"]) != 1:
            raise ValueError("Native relation query requires one relationship result")
        result = {k: batch[k] for k in ("session", "platform", "surface", "observed")}
        result.update(kind="relation", relation=batch["relations"][0])
        if (
            result["session"] != target.session
            or result["surface"] != target.surface
            or result["platform"] != self.connection.platform
        ):
            raise ValueError("Native relation page changed its requested scope")
        relation = result["relation"]
        if (
            relation["source"] != target.node
            or relation["property"] != relation_property
            or relation_slots(relation) > limit
        ):
            raise ValueError("Native relation page changed its source, property or budget")
        if relation["state"] in ("complete", "partial"):
            if (
                relation.get("offset", 0) != (expected[4] if expected else 0)
                or expected is not None
                and relation.get("total") != expected[5]
            ):
                raise ValueError("Native relation continuation changed its observed range")
        self._remember_continuations(result, [relation])
        return payload, result

    async def captured_text(self, operation, target, text_ref, offset, length, timeout_ms):
        self._check(operation)
        value = await self.connection.request(
            "inspect",
            dict(
                operation=operation,
                target=encode_fields(target, _BINDING),
                query=dict(kind="capturedText", textRef=text_ref, offset=offset, length=length),
            ),
            dict(timeoutMs=timeout_ms),
        )
        if value["kind"] != "capturedText" or value["session"] != target.session or value["textRef"] != text_ref:
            raise ValueError("Native text page changed its requested capture")
        page = value["page"]
        if page["offset"] != offset or utf16_length(page["text"]) > length:
            raise ValueError("Native text page changed its requested range or budget")
        return page

    async def reopen_application(self, operation, target, timeout_ms):
        self._check(operation)
        result = await self.connection.request(
            "reopenApplication", {"operation": operation}, {"timeoutMs": timeout_ms},
        )
        if decode_binding(result["binding"]) != target:
            raise ValueError("Application reopen returned a different running instance")
        if "impact" in result:
            return {**result, "impact": decode_native_impact(result["impact"])}
        return result

    async def prepare_observation(self, operation, target, timeout_ms):
        self._check(operation)
        value = await self.connection.request(
            "prepareObservation",
            {"operation": operation, "target": encode_target(target)},
            dict(timeoutMs=timeout_ms),
        )
        if decode_binding(value["binding"]) != target:
            raise ValueError("Observation preparation changed its original target")
        return value

    async def capture(
        self, operation, target, max_dimension, timeout_ms, *, kind="window", confirm_retained_window=False
    ):
        self._check(operation)
        parameters = {
            "operation": operation,
            "target": encode_fields(target, _BINDING),
            "kind": kind,
            "maxDimension": max_dimension,
        }
        if kind == "window" and "nativePixelSourceV1" in self.capabilities:
            parameters["pixelSource"] = True
        if visual_text_requested() and "nativeVisualText" in self.capabilities:
            # OCR evidence is collected only for a read that asked for it. A
            # driver without this capability keeps its existing capture cost.
            parameters["visualText"] = True
            if "nativeVisualTextConfidence" in self.capabilities:
                parameters["visualTextConfidence"] = True
        elif kind == "window" and max_dimension <= 2048 and use_window_frames():
            parameters["windowFrame"] = new_ring_name()
        if "nativeCaptureRetention" in self.capabilities:
            parameters["retainedCaptures"] = sorted(self.capture_references)
        if confirm_retained_window:
            parameters["confirmRetainedWindow"] = True
        value = await self.connection.request(
            "capture",
            parameters,
            dict(timeoutMs=timeout_ms),
        )
        self._check(operation, observation_reply=True)
        if (
            value["kind"] != ("desktopCapture" if kind == "desktop" else "capture")
            or decode_binding(value["binding"]) != target
        ):
            raise ValueError("Native capture changed its requested kind or scope")
        if kind == "desktop":
            dimensions = value["observation"]["canvas"]
        else:
            dimensions = capture_metadata(value["image"])
        if max(dimensions["width"], dimensions["height"]) > max_dimension:
            raise ValueError("Native capture exceeded its requested image budget")
        return value

    def _addressed_evidence(self, operation):
        opened = self._operations[operation]
        return opened[4] and opened[5]

    def _check_capture(self, operation, value):
        desktop = (value.get("impact") or {}).get("desktopChanges") or {}
        if ("capture" in desktop or "cursorClip" in desktop) and not self._addressed_evidence(operation):
            self.calls.retired = True
            raise ValueError("Unnegotiated foreground capture or cursor confinement evidence")

    def _check_progress(self, operation, command, value):
        progress = value.get("inputProgress")
        if progress is None:
            return
        if (not self._addressed_evidence(operation) or command.prepare
                or command.primitive.unit not in ("key_sequence", "native_text_edit")):
            self.calls.retired = True
            raise ValueError("Unnegotiated or misplaced input progress")
        intent = command.intent
        if intent.kind == "key":
            valid = command.primitive.unit == "key_sequence" and progress["unit"] in ("keyEvent", "command")
        else:
            length = utf16_length(intent.parameters["text"])
            valid = progress["unit"] == "utf16" and progress["planned"] == length
            if intent.kind == "replace" and length == 0:
                # An empty replacement may use a command or a sequence of
                # key events. The native sender owns the event count.
                valid = progress["unit"] == "command" or (
                    command.primitive.unit == "key_sequence" and progress["unit"] == "keyEvent"
                )
            if command.primitive.unit == "native_text_edit":
                valid = valid and progress["acceptedAtLeast"] in (0, progress["planned"])
        if not valid:
            self.calls.retired = True
            raise ValueError("Input progress changed the requested input units")

    async def execute(self, operation, step, command, timeout_ms):
        original = self._check(operation)
        version = self._operations[operation][2]
        if command.primitive.mechanism_family is not None and not self._operations[operation][4]:
            raise ValueError("An independent mechanism requires a bound window")
        if command.primitive.unit == "native_selection" and version not in ("v2", "v3"):
            raise ValueError("Native selection requires the negotiated v2 click contract")
        if (
            (command.primitive.click is not None) != (version in ("v1", "v2", "v3"))
            or version in ("v1", "v2", "v3")
            and command.prepare
        ):
            raise ValueError("Click execution must use the negotiated integrated native contract")
        if original != intent_key(self._intent_payload(command.intent)):
            raise local_failure(
                "The operation intent is already bound; a step cannot change its parameters",
                "invalid_request",
                "execute",
            )
        # The bound primitive is the execution contract. Additional wire
        # features are needed only for relations carried in the request.
        if (
            command.actuator is not None
            and command.actuator.relation == "controlPart"
            and "nativeControlParts" not in self.capabilities
        ):
            raise local_failure(
                "backend does not provide nativeControlParts",
                "unsupported_operation",
                "execute",
            )
        if (
            command.actuator is not None
            and command.actuator.relation == "scrollPointer"
            and "nativeElementScroll" not in self.capabilities
        ):
            raise local_failure(
                "backend does not provide nativeElementScroll",
                "unsupported_operation",
                "execute",
            )
        invalid_command = (
            True
            if (
                command.actuator is not None
                and command.actuator.relation == "scrollPointer"
                and command.actuator.content_path
                and "nativeScrollContentPath" not in self.capabilities
            )
            else False
        )
        if invalid_command:
            raise local_failure(
                "backend does not provide nativeScrollContentPath",
                "unsupported_operation",
                "execute",
            )
        wire = dict(
            kind="prepare_receiver" if command.prepare else command.primitive.unit,
            primitiveId=command.primitive.id,
            target=encode_target(command.target),
            foreground=command.foreground,
        )
        options = dict(timeoutMs=timeout_ms)
        if self._operations[operation][4] and command.primitive.unit in ("key_sequence", "native_text_edit"):
            def cancelled_reply(raw):
                self._check(operation)
                receipt = self._decode_execute(operation, command, version, raw)
                if receipt.target != command.target:
                    raise ValueError("Cancelled input changed its target")
                return receipt

            options["onCancelledReply"] = cancelled_reply
        value = await self.connection.request("execute", dict(operation=operation, step=step, command=wire), options)
        return self._decode_execute(operation, command, version, value)

    def _decode_execute(self, operation, command, version, value):
        self._check_capture(operation, value)
        self._check_progress(operation, command, value)
        if ("click" in value) != (version in ("v1", "v2", "v3")):
            self.calls.retired = True
            raise ValueError("Native receipt does not match the negotiated click contract")
        if (
            version in ("v1", "v2", "v3")
            and value["click"]["continuation"]["routeFamily"] != command.primitive.click.route_family
        ):
            self.calls.retired = True
            raise ValueError("Native click changed its selected delivery family")
        if version in ("v1", "v2", "v3"):
            transport = value["click"]["transportEvidence"]["kind"]
            matches_transport = (
                True
                if (
                    (
                        transport == "nativeSelection"
                        and (version not in ("v2", "v3") or command.primitive.unit != "native_selection")
                    )
                    or command.primitive.unit == "native_selection"
                    and transport not in ("none", "nativeSelection")
                )
                else False
            )
            if matches_transport:
                self.calls.retired = True
                raise ValueError("Native selection receipt changed its negotiated transport")
        if value.get("satisfiedIntent") == "windowAlreadyFront" and not (
            self.platform == "macos" and "nativeWindowRaiseEvidenceV1" in self.capabilities
            and command.intent.kind == "action" and command.primitive.unit == "native_action"
            and command.primitive.action == "AXRaise" and not command.prepare
            and value["target"] == encode_target(command.target) and value["dispatch"] == "notDispatched"
            and value["confirmation"] == "confirmed" and value["errorCode"] is None
        ):
            self.calls.retired = True
            raise ValueError("Window-order evidence does not match the original native action")
        observation = value.get("observationIntent")
        if observation is not None:
            observed_menu = command.intent.kind == "openMenu" and observation == "openMenu"
            observed_close = observation == "closeWindow" and command.intent.kind == "click"
            matching_target = (
                self._operations[operation][3]
                and not command.prepare
                and value["target"] == encode_target(command.target)
            )
            matching_intent = observed_menu or observed_close
            if not matching_target or not matching_intent or value["dispatch"] == "notDispatched":
                self.calls.retired = True
                raise ValueError("Native observation evidence does not match the dispatched intent and target")
        elif (self.platform == "macos" and not self._operations[operation][3]
              and value["target"] == encode_target(command.target)):
            legacy_intent = legacy_macos_observation_intent(command, value)
            if legacy_intent is not None:
                value = {**value, "observationIntent": legacy_intent}
        # Earlier macOS drivers returned this zero-input confirmation exclusively
        # from the retained application-menu Press contract.
        legacy_menu = (
            self.platform == "macos"
            and "nativeIntentEvidenceV1" not in self.capabilities
            and command.intent.kind == "openMenu"
        )
        if legacy_menu:
            menu_press = (
                command.primitive.unit == "native_action"
                and command.primitive.action == "AXPress"
                and not command.prepare
            )
            if menu_press:
                match value:
                    case {"dispatch": "notDispatched", "confirmation": "confirmed", "context": None, "errorCode": None}:
                        value = {**value, "satisfiedIntent": "openMenu"}
        legacy_click = self.platform == "macos" and version in ("v1", "v2") and (value["dispatch"] == "dispatched")
        if legacy_click and any(
            (
                (effect["stage"], effect["transport"], effect["mechanism"], effect["state"])
                == ("input", "accessibility", "AXPress", "invoked")
                for effect in (value.get("impact") or {}).get("effects", ())
            )
        ):
            value = {**value, "observeWindowLayout": True}
        return decode_step_result(value, platform=self.platform)

    async def finish(self, operation):
        self._check(operation)
        owner = current_return.get()
        params = {"operation": operation}
        if owner is not None and owner.port is self and "nativePostwriteForegroundReturn" in self.capabilities:
            opened = self._operations[operation]
            if self.platform == "macos" and opened[2] is not None:
                params["afterObservation"] = True
            elif self.platform == "windows" and opened[4]:
                # A cancelled directed operation has no read suffix.
                # Close it with finish.
                # Deferring would leave the driver waiting for a new claim
                # that the cancelled operation budget cannot admit.
                budget = current_operation_budget()
                if budget is None or not budget.cancelled():
                    params["afterObservation"] = True
                    # This contract finishes the input pair now. The later
                    # desktop handoff has an independent cleanup result.
                    owner.separate_cleanup = True
        generation = self.connection.session_identity
        # A write can span arbitrarily many per-window reads. Keep its
        # negotiated evidence until the last phase, independent of read count.
        opened = self._operations.pop(operation)
        value = await self.connection.request("finish", params, {"timeoutMs": 1000})
        if "foregroundPending" in value:
            if (
                not params.get("afterObservation")
                or value["foregroundPending"] is not True
                or value["cleanup"] != "complete"
            ):
                raise ValueError("Unexpected native foreground return handoff")
            owner.operation, owner.session = operation, generation
            self._operations[operation] = opened
        return Cleanup(value["cleanup"])

    async def finish_foreground_return(self, operation, timeout_ms):
        self._check(operation)
        try:
            value = await self.connection.request(
                "finishForegroundReturn", {"operation": operation}, {"timeoutMs": timeout_ms}
            )
            self._check_capture(operation, value)
        finally:
            self._operations.pop(operation, None)
        return ForegroundReturnReceipt(
            decode_native_impact(value["impact"]), tuple(value["preparation"]), Cleanup(value["cleanup"])
        )
