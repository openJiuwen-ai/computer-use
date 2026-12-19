# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.interaction.write.model import (
    PlannedUnit,
    RecordedStep,
    ResolvedTarget,
    RoutePlan,
)
from computer_use.interaction.write.pipeline import WritePipeline
from computer_use.interaction.write.progress import WriteRunState
from computer_use.interaction.write.routes.policy import Attempts, route_key
from computer_use.interaction.write.routes.selection.admission import stage_admission
from computer_use.interaction.write.routes.selection.candidates import resolve_action_semantics
from computer_use.interaction.write.routes.selection.model import CandidateSet, SelectionRequest
from computer_use.interaction.write.routes.selection.unit_choice import eligible_unit_routes, select_unit_route
from computer_use.native.contracts import (
    Binding,
    Channel,
    Cleanup,
    ClickOffer,
    Confirmation,
    CurrentReceiverEvidence,
    Dispatch,
    Facts,
    FocusMember,
    HostPolicy,
    InputContext,
    InputEffect,
    Intent,
    Knowledge,
    NativeImpact,
    OpenedOperation,
    Primitive,
    StepResult,
)
from computer_use.native.lifecycle import CallLifecycle, OperationLease
from computer_use.pipeline import Control, Done
from unit_tests.test_write_execution_boundaries import chain, port, scenario


@pytest.mark.parametrize("kind", ["insert", "paste"])
@pytest.mark.parametrize("state", ["ready", "read-only", "focus-moved", "outside"])
def test_windows_container_text_uses_the_pinned_receivers_own_contract(kind, state):
    container = Binding("session", "instance", "root", "surface", "container")
    editor = replace(container, node="text-peer")
    intent = Intent(kind, {"text": "sample"})
    unit = "key_sequence" if kind == "insert" else "clipboard_paste"
    proof = CurrentReceiverEvidence("confirmed", editor.node, (container.node,))
    if state == "outside":
        proof = CurrentReceiverEvidence("conflict")
    original = Facts(container, "query", "Container", Knowledge.YES, Knowledge.YES, Knowledge.YES, (), (),
                     platform="windows", input=InputContext(current_receiver=proof))
    primitive = Primitive("text", unit, Channel.KEYBOARD, Knowledge.YES if state == "ready" else Knowledge.NO,
                          readiness=Knowledge.YES if state == "ready" else Knowledge.NO,
                          global_input=Knowledge.NO,
                          text_route="focusedWritableRange" if state == "ready" else None)
    recipient = replace(original, binding=editor, primitives=(primitive,), native_role="ControlType.Text",
                        input=InputContext(focused_node="other" if state == "focus-moved" else editor.node,
                                           keyboard_surface=editor.surface))

    async def inspect(_operation, target, _timeout, **scope):
        if scope.get("current_receiver"):
            assert target == container
            return original
        assert target == editor and scope["within"] == (container.node,)
        return recipient

    async def query_nodes(_operation, target, fields, _limit, _depth, _timeout, **options):
        assert target == editor
        values = {"ControlType": "ControlType.Text", "IsEnabled": True,
                  "SupportedPatterns": ["TextPatternIdentifiers.Pattern"], "Text.IsReadOnly": state == "read-only"}
        return {"session": editor.session, "surface": editor.surface, "platform": "windows", "roots": [editor.node],
                "observed": {"id": "read"}, "relations": [], "nodes": [{
                    "node": editor.node, "requestedFields": fields,
                    "values": {key: value for key, value in values.items() if key in fields},
                    "fieldStatus": {key: {"state": "unsupported"} for key in fields if key not in values},
                    "actions": {"state": "complete", "items": []},
                }]}

    native = SimpleNamespace(
        platform="windows", policy=HostPolicy(), capabilities={"nativeCurrentReceiver", "nativeTextInput"},
        begin=AsyncMock(return_value=OpenedOperation("operation", replace(container, node=None))),
        inspect=inspect, query_nodes=query_nodes, finish=AsyncMock(return_value=Cleanup.COMPLETE),
        execute=AsyncMock(return_value=StepResult(editor, Dispatch.DISPATCHED, "sent")),
    )
    native.calls = CallLifecycle(native)

    async def write():
        with native.calls.claim(2000) as remaining:
            return await WritePipeline(native).run_in_call(intent, container, remaining, forward_current=True)

    if state == "ready":
        assert asyncio.run(write())["status"] == "dispatched"
        native.execute.assert_awaited_once()
        command = native.execute.await_args.args[2]
        assert command.target == editor and command.primitive == primitive and command.intent == intent
    else:
        with pytest.raises(ComputerUseError) as refused:
            asyncio.run(write())
        assert refused.value.effect == "none"
        native.execute.assert_not_awaited()


@pytest.mark.parametrize(("refreshed", "expected"), [
    ("editor", True), ("sibling", False), (None, False),
])
@pytest.mark.parametrize("platform", ["macos", "windows"])
def test_forwarded_key_rechecks_the_original_container_when_the_focus_hint_is_missing(refreshed, expected, platform):
    container = Binding("session", "instance", "root", "surface", "container")
    editor = replace(container, node="editor")
    intent = Intent("key", {"key": "Down"})
    unit = Primitive("key", "key_sequence", Channel.KEYBOARD, Knowledge.YES, readiness=Knowledge.YES,
                     global_input=Knowledge.NO, preparation_options=(),
                     mechanism_family="windowMessages" if platform == "windows" else None)
    confirmed = CurrentReceiverEvidence("confirmed", editor.node, (container.node,))
    original = Facts(container, "observation", "container", Knowledge.YES, Knowledge.YES, Knowledge.YES, (), (),
                     platform=platform, input=InputContext(current_receiver=confirmed))
    recipient = replace(original, binding=editor, primitives=(unit,), input=InputContext(keyboard_surface=editor.surface))
    confirmations = []

    async def inspect(_operation, target, _budget, **scope):
        if not scope.get("current_receiver"):
            assert target == editor
            if platform == "windows":
                assert scope["within"] == (container.node,)
                if not scope.get("minimum"):
                    raise local_failure("optional receiver probe failed", "observation_incomplete")
            return recipient
        assert target == container
        confirmations.append(target)
        if len(confirmations) == 1:
            return original
        current = (CurrentReceiverEvidence("confirmed", refreshed, (container.node,)) if refreshed
                   else CurrentReceiverEvidence("unavailable"))
        return replace(original, input=InputContext(current_receiver=current))

    native = SimpleNamespace(
        platform=platform, policy=HostPolicy(), capabilities={"nativeCurrentReceiver", "nativeActuators"},
        begin=AsyncMock(return_value=OpenedOperation("operation", replace(container, node=None))),
        inspect=inspect, finish=AsyncMock(return_value=Cleanup.COMPLETE),
        execute=AsyncMock(return_value=StepResult(editor, Dispatch.DISPATCHED, "sent once")),
    )
    if platform == "windows":
        native.capabilities.update({"nativeDirectedFallbackV1", "nativeDispatchEvidenceV1"})
    native.calls = CallLifecycle(native)

    async def write():
        with native.calls.claim(2000) as remaining:
            return await WritePipeline(native).run_in_call(intent, container, remaining, forward_current=True)

    if expected:
        assert asyncio.run(write())["status"] == "dispatched"
        native.execute.assert_awaited_once()
        assert native.execute.await_args.args[2].target == editor
    else:
        with pytest.raises(ComputerUseError) as refused:
            asyncio.run(write())
        assert refused.value.effect == "none"
        native.execute.assert_not_awaited()
    assert confirmations == [container, container]


@pytest.mark.parametrize(
    ("family", "params", "selected"),
    [
        ("macos.displayFieldPress.v1", {}, True),
        ("macos.axAction.AXPress", {}, False),
        ("macos.displayFieldPress.v1", {"count": 2}, False),
        ("macos.displayFieldPress.v1", {"button": "right"}, False),
    ],
)
def test_native_display_field_press_implements_only_an_addressed_single_click(family, params, selected):
    target = Binding("session", "instance", "root", "surface", "text-display")
    press = Primitive(
        "exact-press",
        "native_action",
        Channel.OBJECT,
        Knowledge.YES,
        readiness=Knowledge.YES,
        action="AXPress",
        click=ClickOffer(family, "semantic", "object_action", "ready",
                         equivalence="elementClick" if family == "macos.displayFieldPress.v1" else None),
    )
    facts = Facts(
        target, "fresh-observation", "Start", Knowledge.YES, Knowledge.YES, Knowledge.NO, (), (press,),
        platform="macos", native_role="AXTextField", actions_complete=True,
    )
    result = resolve_action_semantics(CandidateSet(SelectionRequest(facts, Intent("click", params)), ()))
    assert result.primitives == ((press,) if selected else ())


@pytest.mark.parametrize(
    "background,options",
    [
        (Knowledge.NO, ()),
        (Knowledge.UNKNOWN, ()),
        (Knowledge.YES, ("background",)),
        (Knowledge.NO, ("foreground",)),
    ],
)
def test_admission_uses_only_the_explicit_native_preparation_modes(background, options):
    unit = scenario(prepare=True)
    primitive = replace(unit.command.primitive, background_preparation=background, preparation_options=options)
    assert stage_admission(primitive).preparation == options


@pytest.mark.parametrize("offers_foreground", [False, True])
@pytest.mark.parametrize("background_failed", [False, True])
@pytest.mark.parametrize("platform", ["macos", "windows", "linux"])
def test_background_edit_preparation_cannot_acquire_foreground_on_macos_or_windows(platform, offers_foreground, background_failed):
    unit = scenario(prepare=True)
    options = ("background", "foreground") if offers_foreground else ("background",)
    primitive = replace(unit.command.primitive, preparation_options=options, global_input=Knowledge.NO)
    facts = replace(unit.plan.resolved.target.facts, platform=platform, primitives=(primitive,))
    prepared = replace(unit.command, primitive=primitive)
    key = route_key(prepared)
    attempts = Attempts(background_unavailable={key} if background_failed else set(), prepared={(key, False)})
    request = SelectionRequest(facts, unit.command.intent, HostPolicy(), attempts)
    eligible = eligible_unit_routes(CandidateSet(request, (primitive,)))
    selected = select_unit_route(eligible).selected
    expected_foreground = platform == "linux" and background_failed and offers_foreground
    assert selected == (replace(prepared, prepare=True, foreground=True) if expected_foreground else None)


@pytest.mark.parametrize("background_consumed", [False, True])
def test_available_macos_background_edit_is_selected_before_explicit_activation(background_consumed):
    unit = scenario(prepare=True)
    foreground = replace(
        unit.command.primitive,
        preparation_options=("background", "foreground") if background_consumed else ("foreground",),
        global_input=Knowledge.NO,
    )
    background = Primitive(
        "direct-edit",
        "native_value_replace",
        Channel.OBJECT,
        Knowledge.YES,
        readiness=Knowledge.YES,
        preparation_options=(),
    )
    primitives = foreground, background
    facts = replace(unit.plan.resolved.target.facts, platform="macos", primitives=primitives)
    intent = Intent("replace", {"text": "exact value"})
    foreground_key = route_key(replace(unit.command, primitive=foreground, intent=intent))
    attempts = Attempts(prepared={(foreground_key, False)} if background_consumed else set())
    request = SelectionRequest(facts, intent, HostPolicy(), attempts)
    offered = select_unit_route(eligible_unit_routes(CandidateSet(request, primitives))).selected
    assert offered.primitive == background and not offered.foreground and not offered.prepare


@pytest.mark.parametrize(
    ("kind", "application_menu", "action", "prior_dispatch", "possible_prior_input", "dispatch", "verified"),
    [
        ("openMenu", True, "AXPress", Dispatch.NOT_DISPATCHED, False, Dispatch.NOT_DISPATCHED, True),
        ("openMenu", True, "AXPress", Dispatch.NOT_DISPATCHED, False, Dispatch.DISPATCHED, True),
        ("openMenu", True, "AXPress", Dispatch.UNKNOWN, False, Dispatch.NOT_DISPATCHED, False),
        ("openMenu", True, "AXPress", Dispatch.NOT_DISPATCHED, True, Dispatch.NOT_DISPATCHED, False),
        ("openMenu", False, "AXPress", Dispatch.NOT_DISPATCHED, False, Dispatch.NOT_DISPATCHED, False),
        ("openMenu", True, "AXShowMenu", Dispatch.NOT_DISPATCHED, False, Dispatch.NOT_DISPATCHED, False),
        ("click", True, "AXPress", Dispatch.NOT_DISPATCHED, False, Dispatch.NOT_DISPATCHED, False),
        ("action", True, "AXPress", Dispatch.NOT_DISPATCHED, False, Dispatch.NOT_DISPATCHED, False),
    ],
)
def test_only_desired_native_menu_open_can_complete_as_confirmed_without_dispatch(
    kind, application_menu, action, prior_dispatch, possible_prior_input, dispatch, verified,
):
    previous = scenario().plan.resolved
    target = previous.target.facts.binding
    intent = Intent(kind, {"action": action} if kind == "action" else {})
    primitive = Primitive("original-menu-action", "native_action", Channel.OBJECT, Knowledge.YES,
                          readiness=Knowledge.YES, action=action)
    spec = replace(previous.bound.spec, intent=intent)
    facts = replace(
        previous.target.facts, primitives=(primitive,), platform="macos",
        native_role="AXMenuItem", has_submenu=True, application_menu=application_menu,
    )
    resolved = replace(
        previous, bound=replace(previous.bound, spec=spec), target=ResolvedTarget(spec, facts, (), False),
    )
    plan = RoutePlan(resolved, primitive, False, False)
    unit = PlannedUnit(plan, plan.command())
    state = WriteRunState(dispatched=prior_dispatch)
    if possible_prior_input:
        impact = NativeImpact(
            "complete", (InputEffect("input", "element", "accessibility", "AXPress", "possible"),),
            Knowledge.UNKNOWN, "notUsed",
        )
        previous_step = StepResult(target, Dispatch.NOT_DISPATCHED, "uncertain earlier input", impact=impact)
        state.steps.append(RecordedStep(unit.command, previous_step))
    proof = "openMenu" if application_menu and action == "AXPress" else None
    step = StepResult(target, dispatch, "The original menu is already open.",
                      confirmation=Confirmation.CONFIRMED, satisfied_intent=proof)
    native = port(return_value=step)
    transition = asyncio.run(chain(native, state).arun(unit))
    assert isinstance(transition, Done)
    if verified:
        assert transition.value["status"] == "verified"
        assert state.dispatched == dispatch
    else:
        assert transition.reason.kind == "stop"
        assert state.dispatched == prior_dispatch
    native.execute.assert_awaited_once()


@pytest.mark.parametrize(("platform", "action", "role", "verified"), [
    ("macos", "AXRaise", "AXWindow", True),
    ("macos", "AXPress", "AXWindow", False),
    ("macos", "AXRaise", "AXButton", False),
    ("windows", "AXRaise", "AXWindow", False),
])
def test_only_confirmed_original_macos_window_raise_can_complete_without_input(platform, action, role, verified):
    previous = scenario().plan.resolved
    intent = Intent("action", {"action": "localized alias"})
    primitive = Primitive("action", "native_action", Channel.OBJECT, Knowledge.YES, readiness=Knowledge.YES, action=action)
    spec = replace(previous.bound.spec, intent=intent)
    facts = replace(previous.target.facts, platform=platform, primitives=(primitive,), native_role=role)
    resolved = replace(previous, bound=replace(previous.bound, spec=spec), target=ResolvedTarget(spec, facts, (), False))
    plan = RoutePlan(resolved, primitive, False, False)
    unit = PlannedUnit(plan, plan.command())
    proof = StepResult(unit.command.target, Dispatch.NOT_DISPATCHED, "Original window already frontmost",
                       confirmation=Confirmation.CONFIRMED, satisfied_intent="windowAlreadyFront")
    result = asyncio.run(chain(port(return_value=proof), WriteRunState()).arun(unit))
    assert isinstance(result, Done)
    if verified:
        assert result.value["status"] == "verified"
    else:
        assert result.reason.kind == "stop"


@pytest.mark.parametrize("scope_cleanup", [Cleanup.COMPLETE, Cleanup.UNKNOWN])
@pytest.mark.parametrize(
    ("dispatch", "unit_cleanup"),
    [
        (Dispatch.NOT_DISPATCHED, Cleanup.COMPLETE),
        (Dispatch.PARTIAL, Cleanup.COMPLETE),
        (Dispatch.PARTIAL, Cleanup.UNKNOWN),
    ],
)
def test_drag_failure_retains_separate_operation_cleanup(dispatch, unit_cleanup, scope_cleanup):
    target = Binding("session", "instance", "root", "surface", capture="original-canvas-image")
    intent = Intent("drag", {"fromX": 48.0, "fromY": 35.0, "toX": 92.0, "toY": 35.0})
    primitive = Primitive(
        "directed-drag", "pointer_sequence", Channel.POINTER, Knowledge.YES, readiness=Knowledge.YES,
        global_input=Knowledge.NO,
    )
    facts = Facts(
        target, "same-window", "Original Canvas", Knowledge.YES, Knowledge.YES, Knowledge.YES, (), (primitive,),
        platform="macos",
    )
    code = "input_unavailable" if dispatch == Dispatch.NOT_DISPATCHED else "execution_unknown"
    native_code = "execution_failed" if unit_cleanup == Cleanup.UNKNOWN else code
    detail = (
        "release of an earlier input event could not be confirmed"
        if unit_cleanup == Cleanup.UNKNOWN
        else "Original Canvas drag stopped"
    )
    native = SimpleNamespace(
        platform="macos", policy=HostPolicy(allow_global_input=False),
        begin=AsyncMock(return_value=OpenedOperation("one-operation", target)),
        inspect=AsyncMock(return_value=facts),
        execute=AsyncMock(
            return_value=StepResult(target, dispatch, detail, error_code=native_code, cleanup=unit_cleanup),
        ),
        finish=AsyncMock(return_value=scope_cleanup),
    )
    native.calls = CallLifecycle(native)

    async def write():
        with native.calls.claim(2000) as remaining:
            return await WritePipeline(native).run_in_call(intent, target, remaining)

    with pytest.raises(ComputerUseError) as caught:
        asyncio.run(write())
    error = caught.value
    assert error.effect == ("none" if dispatch == Dispatch.NOT_DISPATCHED else "partial")
    assert error.code == code and error.detail == detail
    attempt, = error.impact.attempts
    assert (attempt.dispatch, attempt.cleanup) == (dispatch.value, unit_cleanup.value)
    assert error.scope_cleanup == ("unknown" if scope_cleanup == Cleanup.UNKNOWN else None)
    assert ("Scope cleanup: unknown." in str(error)) == (scope_cleanup == Cleanup.UNKNOWN)
    assert native.calls.retired == (unit_cleanup != Cleanup.COMPLETE or scope_cleanup != Cleanup.COMPLETE)
    native.execute.assert_awaited_once()
    native.finish.assert_awaited_once_with("one-operation")


@pytest.mark.parametrize(
    "scenario", ["recover", "unrelated", "already-ready", "possible-input", "unsupported-member"]
)
def test_ordinary_key_recovery_checks_only_untried_routes_and_exact_focus(scenario):
    target = Binding("session", "instance", "root", "surface", "list")
    intent = Intent("key", {"key": "Down"})
    member = FocusMember("row")
    direct = Primitive("direct", "key_sequence", Channel.KEYBOARD, Knowledge.YES, readiness=Knowledge.YES)
    addressed = replace(direct, id="contained-focus")
    if scenario == "unsupported-member":
        # A legacy route has no explicit background preparation contract for
        # the original list. The resolver first probes its already focused member.
        direct = replace(direct, readiness=Knowledge.UNKNOWN, pending=("receiver",), preparation_options=None)
        addressed = replace(addressed, supported=Knowledge.NO)
    native_focus = InputContext(keyboard_surface=target.surface, focused_node=member.node)
    original = Facts(
        target, "native-inspection", "Rows", Knowledge.YES, Knowledge.YES, Knowledge.YES, (), (direct,),
        input=native_focus, platform="macos", native_role="AXList",
    )
    steps, reads, inspected = [], [], []
    primitive_id = None
    budget = 1200

    def remaining():
        return budget

    @asynccontextmanager
    async def operation(binding, budget_callback, *, intent):
        assert binding == target and budget_callback is remaining and intent.kind == "key"
        yield OperationLease("one-operation", binding, budget_callback)

    async def inspect(token, binding, timeout, **scope):
        assert token == "one-operation" and binding == target and timeout == budget
        nonlocal primitive_id
        inspected.append(scope.get("receiver"))
        if scenario == "unsupported-member" and scope.get("receiver") is None:
            # A successful inspect replaces the old native primitive registry.
            primitive_id = f"direct-{len(inspected)}"
            current = replace(direct, id=primitive_id)
            if steps:
                current = replace(current, readiness=Knowledge.YES, pending=())
            return replace(original, primitives=(current,))
        if scope.get("receiver") == member:
            primitive_id = addressed.id
            assert scope["basis"]
            return replace(original, primitives=(addressed,), receiver=member)
        if scenario == "already-ready" and steps:
            # A driver may already have qualified a different exact route.
            return replace(original, primitives=(addressed,), receiver=member)
        return original

    async def query_nodes(token, binding, fields, _limit, _depth, timeout):
        assert token == "one-operation" and replace(binding, node=target.node) == target and timeout == budget
        node = binding.node
        reads.append(node)
        role = {"list": "AXList", "row": "AXRow", "sibling": "AXTextField"}[node]
        return {
            "session": binding.session, "surface": binding.surface, "platform": "macos", "roots": [node],
            "observed": {"id": f"query-{node}"},
            "nodes": [{
                "node": node, "requestedFields": fields,
                "values": {"AXRole": role, "AXEnabled": True},
                "fieldStatus": {
                    field: {"state": "unsupported"} for field in fields if field not in ("AXRole", "AXEnabled")
                },
                "actions": {"state": "complete", "items": []},
            }],
            "relations": [{
                "source": node, "property": "AXParent", "state": "complete", "certainty": "confirmed",
                "targets": ["sibling" if scenario == "unrelated" else target.node] if node == member.node else [],
            }],
        }

    async def execute(token, step, command, timeout):
        nonlocal budget
        assert token == "one-operation" and timeout == budget and command.target == target
        if scenario == "unsupported-member":
            assert command.primitive.id == primitive_id
            assert command.receiver is None and not command.foreground
            assert command.prepare == (step == 1)
            steps.append((step, command.receiver))
            if command.prepare:
                return StepResult(target, Dispatch.NOT_DISPATCHED, "Original list prepared",
                                  preparation=("receiver prepared",))
            return StepResult(target, Dispatch.DISPATCHED, "Original list received the key")
        assert not command.prepare and not command.foreground
        steps.append((step, command.receiver))
        if step == 1:
            budget = 600
            if scenario == "possible-input":
                return StepResult(target, Dispatch.UNKNOWN, "Input might have started", error_code="execution_unknown")
            return StepResult(
                target, Dispatch.NOT_DISPATCHED, "Direct route became unavailable before input",
                error_code="input_unavailable", retry_reason="routeUnavailable",
            )
        assert command.receiver == member
        return StepResult(target, Dispatch.DISPATCHED, "Original list's focus member received the key")

    native = SimpleNamespace(
        platform="macos", capabilities=("nativeFocusMembers",), policy=HostPolicy(allow_global_input=False),
        inspect=inspect, query_nodes=query_nodes, execute=execute,
        calls=SimpleNamespace(
            operation=operation, retired=False, validate_claim=lambda callback: callback(),
            control=lambda callback: Control(remaining=callback),
        ),
    )

    def write():
        return asyncio.run(WritePipeline(native).run_in_call(intent, target, remaining))

    if scenario == "unsupported-member":
        assert write()["status"] == "dispatched"
        assert inspected == [None, member, None, None]
        assert steps == [(1, None), (2, None)]
    elif scenario in ("recover", "already-ready"):
        assert write()["status"] == "dispatched"
        assert steps == [(1, None), (2, member)]
    else:
        with pytest.raises(ComputerUseError) as caught:
            write()
        assert caught.value.effect == ("possible" if scenario == "possible-input" else "none")
        assert steps == [(1, None)]
    if scenario in ("recover", "unrelated", "unsupported-member"):
        assert reads[:2] == [target.node, member.node]
    else:
        assert reads == []


@pytest.mark.parametrize(
    "coverage,device,omitted,allowed",
    [
        ("complete", "focus", 0, True),
        ("partial", "focus", 0, False),
        ("complete", "keyboard", 0, False),
        ("complete", "focus", 1, False),
    ],
)
@pytest.mark.parametrize("denial_coverage", [None, "partial", "complete"])
def test_late_route_permission_after_proven_focus_only_text_preparation(
    coverage, device, omitted, allowed, denial_coverage
):
    base = scenario().plan.resolved
    intent = Intent("insert", {"text": "x"})
    spec = replace(base.bound.spec, intent=intent)
    resolved = replace(base, bound=replace(base.bound, spec=spec), target=replace(base.target, operation=spec))
    plan = RoutePlan(resolved, resolved.target.facts.primitives[0], False, False)
    unit = PlannedUnit(plan, plan.command())
    prepared = StepResult(
        unit.command.target,
        Dispatch.NOT_DISPATCHED,
        "focused",
        preparation=("set focus",),
        impact=NativeImpact(
            coverage,
            (InputEffect("preparation", device, "activation", "activate", "invoked"),),
            Knowledge.YES,
            "notUsed",
            omitted,
        ),
    )
    state = WriteRunState(
        steps=[RecordedStep(replace(unit.command, prepare=True), prepared)], preparation=list(prepared.preparation)
    )
    denial = StepResult(
        unit.command.target,
        Dispatch.NOT_DISPATCHED,
        "this transport lacks permission",
        error_code="permission_required",
        retry_reason="routeUnavailable",
    )
    if denial_coverage:
        denial = replace(denial, impact=NativeImpact(denial_coverage, (), Knowledge.NO, "notUsed"))
    transition = asyncio.run(chain(port(return_value=denial), state).arun(unit))
    assert transition.reason.kind == ("next_route" if allowed and denial_coverage == "complete" else "stop")
    assert state.preparation == ["set focus"]


@pytest.mark.parametrize(
    "mechanism,state,foreground,restoration,coverage,expected",
    [
        ("processApplicationActivationNotification", "invoked", "no", "notUsed", "complete", "next_route"),
        ("processApplicationActivationNotification", "invoked", "no", "restored", "complete", "next_route"),
        ("processKeyFocusNotification", "invoked", "no", "notUsed", "complete", "stop"),
        ("processApplicationActivationNotification", "possible", "no", "notUsed", "complete", "stop"),
        ("processApplicationActivationNotification", "invoked", "unknown", "notUsed", "complete", "stop"),
        ("processApplicationActivationNotification", "invoked", "yes", "restored", "complete", "stop"),
        ("processApplicationActivationNotification", "invoked", "no", "ownershipLost", "complete", "stop"),
        ("processApplicationActivationNotification", "invoked", "no", "notUsed", "partial", "stop"),
    ],
)
def test_permission_refusal_after_returned_local_activity_preserves_the_preparation(
    mechanism, state, foreground, restoration, coverage, expected
):
    from computer_use.native.transport import decode_step_result, encode_target

    unit = scenario()
    value = {
        "target": encode_target(unit.command.target), "dispatch": "notDispatched", "detail": "direct transport unavailable",
        "preparation": ["notified application"], "confirmation": "notRequested", "cleanup": "complete",
        "errorCode": "permission_required", "retryReason": "routeUnavailable", "context": None,
        "impact": {"coverage": coverage, "effects": [{"stage": "preparation", "device": "focus", "transport": "process",
                                                       "mechanism": mechanism, "state": state}],
                   "foregroundChanged": foreground, "foregroundRestoration": restoration,
                   "clipboardRestoration": "notUsed", "omittedEffects": 0},
    }
    step = decode_step_result(value, platform="macos")
    progress = WriteRunState()
    transition = asyncio.run(chain(port(return_value=step), progress).arun(unit))
    assert transition.reason.kind == expected
    assert progress.preparation == ["notified application"]
    assert progress.dispatched == Dispatch.NOT_DISPATCHED
