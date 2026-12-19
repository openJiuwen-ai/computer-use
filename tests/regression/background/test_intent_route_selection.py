# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.errors import ComputerUseError
from computer_use.interaction.write.model import AttemptView, ResolutionFrame, ResolutionInput, ResolutionMemory
from computer_use.interaction.write.resolution.passes.ensure_facts import create as ensure_facts
from computer_use.interaction.write.routes.policy import Attempts, choose, has_independent_text_route, route_key
from computer_use.native.contracts import Binding, Channel, ClickOffer, Facts, Intent, Knowledge, Primitive


def button():
    yes = Knowledge.YES
    press = Primitive(
        "press",
        "native_action",
        Channel.OBJECT,
        yes,
        yes,
        action="AXPress",
        click=ClickOffer("macos.axAction.AXPress", "semantic", "object_action", "ready"),
    )
    pointer = Primitive(
        "mouse",
        "pointer_sequence",
        Channel.POINTER,
        yes,
        yes,
        click=ClickOffer("macos.windowDirected.v1", "pointer", "surface_pointer", "ready"),
    )
    return Facts(
        Binding("s", "app", "root", "window", "button"),
        "snapshot",
        "button",
        yes,
        yes,
        yes,
        (),
        (press, replace(press, id="second-press"), pointer),
        platform="macos",
        native_role="AXButton",
        actions_complete=True,
    )


@pytest.mark.parametrize("needs_editing_evidence", [False, True])
@pytest.mark.parametrize("editor_ready", [False, True])
def test_macos_background_whole_value_yields_to_a_ready_editor(editor_ready, needs_editing_evidence):
    yes = Knowledge.YES
    value = Primitive("field.value", "native_value_replace", Channel.OBJECT, yes, yes, global_input=Knowledge.NO)
    edit = Primitive(
        "field.edit", "native_text_edit", Channel.EDITOR, yes, yes if editor_ready else Knowledge.NO,
        pending=() if editor_ready else ("receiver",), preparation_options=(), global_input=Knowledge.NO,
    )
    facts = replace(button(), native_role="AXTextField", primitives=(value, edit))
    selected = choose(
        facts, Intent("replace", {"text": "exact"}), None, Attempts(), needs_editing_evidence=needs_editing_evidence
    )
    assert selected.primitive == (edit if editor_ready else value)
    assert not selected.prepare


def test_ready_typing_on_the_same_macos_field_precedes_a_whole_value_setter():
    yes = Knowledge.YES
    value = Primitive("field.value", "native_value_replace", Channel.OBJECT, yes, yes, global_input=Knowledge.NO)
    keys = Primitive("field.keys", "key_sequence", Channel.KEYBOARD, yes, yes, global_input=Knowledge.NO)
    facts = replace(button(), native_role="AXTextField", primitives=(value, keys))
    assert choose(facts, Intent("replace", {"text": "exact"}), None, Attempts()).primitive == keys


def test_contextual_replacement_prepares_its_original_macos_editor_before_a_property_write():
    yes = Knowledge.YES
    value = Primitive("value", "native_value_replace", Channel.OBJECT, yes, yes, global_input=Knowledge.NO)
    keys = Primitive(
        "keys", "key_sequence", Channel.KEYBOARD, yes, Knowledge.UNKNOWN, pending=("receiver",),
        preparation_options=("background",), global_input=Knowledge.NO, keyboard_editing="replace",
        text_route="contextualReplacement",
    )
    facts = replace(button(), native_role="AXTextField", primitives=(value, keys))
    intent, attempts = Intent("replace", {"text": "whole field"}), Attempts()
    first = choose(facts, intent, None, attempts, needs_editing_evidence=True)
    assert first.primitive == keys
    assert first.prepare and not first.foreground

    attempts.prepared.add((route_key(first), False))
    next_route = choose(facts, intent, None, attempts, needs_editing_evidence=True)
    assert next_route.primitive == value
    assert not next_route.prepare


def test_duplicate_action_contracts_leave_independent_click_available():
    facts = button()
    selected = choose(facts, Intent("click", {}), None, Attempts())
    assert selected.primitive == facts.primitives[-1]


def test_explicit_action_still_refuses_duplicate_contracts():
    with pytest.raises(ComputerUseError) as caught:
        choose(button(), Intent("action", {"action": "AXPress"}), None, Attempts())
    assert caught.value.code == "ambiguous_target"


@pytest.mark.parametrize(
    "ready,pending,expected",
    [
        (Knowledge.YES, (), True),
        (Knowledge.NO, ("enabled",), False),
        (Knowledge.UNKNOWN, ("selection",), False),
    ],
)
def test_independent_edit_only_skips_receiver_search_if_it_can_execute(ready, pending, expected):
    edit = Primitive("edit", "native_text_edit", Channel.OBJECT, Knowledge.YES, ready, pending=pending)
    facts = replace(button(), primitives=(edit,))
    assert has_independent_text_route(facts, Intent("replace", {"text": "value"})) is expected


@pytest.mark.parametrize(
    "initial,final,expected,reads",
    [
        (Knowledge.UNKNOWN, Knowledge.YES, None, 2),
        (Knowledge.UNKNOWN, Knowledge.UNKNOWN, "input_unavailable", 2),
        (Knowledge.UNKNOWN, Knowledge.NO, "stale_target", 2),
        (Knowledge.NO, Knowledge.YES, "stale_target", 1),
        (Knowledge.YES, Knowledge.YES, None, 1),
    ],
)
def test_scoped_observation_rechecks_missing_evidence_within_original_lease(initial, final, expected, reads):
    facts = button()
    native = SimpleNamespace(
        policy=None,
        inspect=AsyncMock(side_effect=[replace(facts, within_scope=initial), replace(facts, within_scope=final)]),
    )
    budget = iter([500, 330])
    spec = SimpleNamespace(intent=Intent("click", {}), target=facts.binding)
    bound = SimpleNamespace(spec=spec, operation="op", remaining=lambda: next(budget))
    request = ResolutionInput(bound, AttemptView(), ResolutionMemory())
    frame = ResolutionFrame(request, {"within": ("parent",)})
    if expected is None:
        result = asyncio.run(ensure_facts(native=native)(frame, None))
        assert result.facts.within_scope == Knowledge.YES
    else:
        with pytest.raises(ComputerUseError) as caught:
            asyncio.run(ensure_facts(native=native)(frame, None))
        assert caught.value.code == expected
    assert [call.args for call in native.inspect.await_args_list] == [
        ("op", facts.binding, remaining) for remaining in [500, 330][:reads]
    ]
    assert all(call.kwargs == {"within": ("parent",)} for call in native.inspect.await_args_list)


def test_windows_combo_click_keeps_its_uia_action_with_either_global_policy():
    from computer_use.native.contracts import HostPolicy

    facts = button()
    press, _, mouse = facts.primitives
    expand = replace(
        press,
        action="ExpandCollapse.Expand",
        click=ClickOffer("exact-expansion", "semantic", "object_action", "ready", equivalence="elementClick"),
    )
    pointer = replace(
        mouse,
        click=ClickOffer(
            "mouse", "pointer", "desktop_pointer", "preparationRequired", preparation_options=("foreground",)
        ),
    )
    facts = replace(facts, platform="windows", native_role="ControlType.ComboBox", primitives=(pointer, expand))
    policy = HostPolicy(allow_global_input=True)
    assert choose(facts, Intent("click", {}), policy, Attempts()).primitive == expand
    assert choose(facts, Intent("click", {}), HostPolicy(allow_global_input=False), Attempts()).primitive == expand
    fallback = replace(expand, click=replace(expand.click, equivalence="fallbackOnly"))
    for offers in ((fallback, pointer), (fallback,)):
        assert choose(replace(facts, primitives=offers), Intent("click", {}), policy, Attempts()).primitive == fallback


@pytest.mark.parametrize("identity,expected", [(Knowledge.UNKNOWN, "blocked_by_modal"), (Knowledge.NO, "stale_target")])
def test_confirmed_modal_or_conflicting_identity_produces_actionable_refusal(identity, expected):
    facts = replace(button(), identity=identity, blocked_by=("original sheet",))
    with pytest.raises(ComputerUseError) as caught:
        choose(facts, Intent("click", {}), None, Attempts())
    assert caught.value.code == expected


@pytest.mark.parametrize("evidence", [
    {"observeWindowLayout": True}, {"satisfiedIntent": "openMenu"}, {"satisfiedIntent": "windowAlreadyFront"}
])
def test_native_receipt_evidence_preserves_action_context_contract(evidence):
    from computer_use.native.transport import decode_step_result
    from computer_use.protocol.execution import decode_execution_result

    wire = {
        "target": {
            "session": "s",
            "instance": "app",
            "rootWindow": "root",
            "surface": "win",
            "node": "button",
            "capture": None,
        },
        "dispatch": "notDispatched" if "satisfiedIntent" in evidence else "dispatched",
        "detail": "original receiver",
        "preparation": [],
        "confirmation": "confirmed",
        "cleanup": "complete",
        "errorCode": None,
        "retryReason": None,
        "context": {"after": "ready", "scope": "original", "window": None},
        **evidence,
    }
    step = decode_step_result(decode_execution_result("execute", wire))
    assert step.context == wire["context"]
    assert step.observe_window_layout == evidence.get("observeWindowLayout", False)
    assert step.satisfied_intent == evidence.get("satisfiedIntent")


@pytest.mark.parametrize("options,selected", [({}, True), ({"pointerOnly": True}, False), ({"count": 2}, False),
                                                ({"button": "right"}, False)])
def test_captured_cell_selection_requires_an_ordinary_click(options, selected):
    from computer_use.protocol.execution import validate_click_offer

    facts = button()
    cell = Primitive(
        "cell", "native_selection", Channel.OBJECT, Knowledge.YES, Knowledge.YES,
        click=ClickOffer("macos.axSelection.vclGridCell.v1", "semantic", "object_selection", "ready",
                         equivalence="capturedPointClick"),
    )
    validate_click_offer(cell.click.wire(), cell.unit)
    captured = replace(facts, binding=replace(facts.binding, node=None, capture="original-image"), primitives=(cell,))
    intent = Intent("click", {"x": 45, "y": 68, **options})
    if selected:
        first = choose(captured, intent, None, Attempts())
        assert first.primitive == cell
        pointer = facts.primitives[-1]
        with_pointer = replace(captured, primitives=(cell, pointer))
        attempts = Attempts()
        attempts.unavailable.add(route_key(first))
        assert choose(with_pointer, intent, None, attempts).primitive == pointer
    else:
        with pytest.raises(ComputerUseError):
            choose(captured, intent, None, Attempts())


def test_macos_object_never_selects_foreground_only_preparation():
    facts = button()
    pointer = facts.primitives[-1]
    blocked = replace(pointer, click=replace(pointer.click, admission="preparationRequired", preparation_options=("foreground",)))
    with pytest.raises(ComputerUseError) as caught:
        choose(replace(facts, primitives=(blocked,)), Intent("click", {}), None, Attempts())
    assert caught.value.code == "input_unavailable"


@pytest.mark.parametrize("platform", ["macos", "windows", "linux"])
def test_native_action_intent_offers_do_not_infer_an_uncertified_action(platform):
    facts = button()
    action, _, pointer = facts.primitives
    modern = replace(facts, platform=platform, action_intent_offers=True, primitives=(action, pointer))
    assert choose(modern, Intent("click", {}), None, Attempts()).primitive == pointer
    qualified = replace(action, click=replace(action.click, equivalence="elementClick"))
    assert choose(replace(modern, primitives=(qualified,)), Intent("click", {}), None, Attempts()).primitive == qualified


def test_modern_open_menu_only_uses_the_qualified_native_action():
    facts = button()
    action = replace(facts.primitives[0], id="open", action="provider.open", click=None, satisfies_intent="openMenu")
    misleading = replace(action, id="show", action="AXShowMenu", satisfies_intent=None)
    facts = replace(facts, action_intent_offers=True, primitives=(action, misleading))
    assert choose(facts, Intent("openMenu", {}), None, Attempts()).primitive == action
    assert choose(facts, Intent("action", {"action": "AXShowMenu"}), None, Attempts()).primitive == misleading


@pytest.mark.parametrize("modern_driver", [False, True])
@pytest.mark.parametrize("kind", ["click", "openMenu"])
def test_native_action_evidence_is_negotiated_per_operation(kind, modern_driver):
    from computer_use.native.contracts import HostPolicy
    from computer_use.native.transport import ConnectionPort
    from computer_use.protocol.execution import decode_begin, decode_execution_result

    async def request(_method, params, _metadata):
        received = decode_begin(params)
        assert received.get("actionIntentOffers") == ("v1" if modern_driver else None)
        echo = {k: received[k] for k in ("clickContract", "actionIntentOffers") if k in received}
        return decode_execution_result("begin", {"operation": "op", "target": received["target"], "remainingMs": 900, **echo})

    capabilities = {"nativeClickPipelineV3"}
    if modern_driver:
        capabilities.add("nativeActionIntentOffersV1")
    port = ConnectionPort(SimpleNamespace(protocol_version=6, platform="macos", session_identity="s",
                                          capabilities=capabilities, request=request), HostPolicy())
    result = asyncio.run(port.begin(Intent(kind, {}), button().binding, 1000))
    assert result.token == "op"


@pytest.mark.parametrize(("modern", "role", "canonical", "front", "status"), [
    (True, "AXWindow", "AXRaise", True, "verified"), (True, "AXWindow", "AXRaise", False, None),
    (False, "AXWindow", "AXRaise", True, None), (False, "AXButton", "AXRaise", False, "dispatched"),
    (False, "AXWindow", "provider.localAction", False, "dispatched"),
])
def test_public_action_alias_preserves_window_order_across_driver_versions(monkeypatch, modern, role, canonical, front, status):
    from computer_use.protocol.execution import decode_begin, decode_execution_result

    from regression.background.test_macos_fixed_image_scope import _replay_element_click

    controller, resolve, _methods, _deliveries = _replay_element_click(monkeypatch, "press-only")
    if modern:
        controller.transport._hello["capabilities"].append("nativeWindowRaiseEvidenceV1")
    original = controller.transport.request
    executions = []

    async def request(method, params, budget):
        if method == "begin":
            begin = decode_begin(params)
            assert begin["intent"]["parameters"] == {"action": "窗口动作"}
            assert begin.get("intentEvidence") == ("v1" if modern else None)
            evidence = {"intentEvidence": "v1"} if modern else {}
            return {"operation": "one-click", "target": begin["target"], **evidence}
        if method == "inspect":
            result = await original(method, params, budget)
            primitive, = result["primitives"]
            primitive.pop("click")
            primitive["action"] = {"name": canonical, "description": "窗口动作"}
            return {**result, "nativeRole": role, "primitives": [primitive]}
        if method == "finish":
            return {"cleanup": "complete"}
        assert method == "execute"
        executions.append(params["command"])
        assert executions[-1]["primitiveId"] == "press"
        restricted = modern and role == "AXWindow" and canonical == "AXRaise"
        detail = "the original application's process is not frontmost" if restricted and not front else "Window order observed"
        return decode_execution_result("execute", {
            "target": params["command"]["target"], "dispatch": "notDispatched" if restricted else "dispatched",
            "detail": detail if restricted else "Native action returned",
            "preparation": [], "confirmation": ("confirmed" if front else "notRequested") if restricted else "unavailable",
            "cleanup": "complete", "errorCode": "input_unavailable" if restricted and not front else None,
            "retryReason": None, "context": None, **({"satisfiedIntent": "windowAlreadyFront"} if restricted and front else {}),
        })

    monkeypatch.setattr(controller.transport, "request", request)
    if status:
        assert resolve().perform_action("窗口动作").status == status
    else:
        with pytest.raises(ComputerUseError) as refusal:
            resolve().perform_action("窗口动作")
        if modern:
            assert refusal.value.detail == "the original application's process is not frontmost"
    assert len(executions) == int(modern or status is not None)


@pytest.mark.parametrize("typed_route,expected", [(None, "value"), ("legacyContextualReplacement", "value"),
                                                ("contextualReplacement", "keyboard")])
def test_replace_with_a_ready_value_requires_local_evidence_to_prefer_keyboard(typed_route, expected):
    from computer_use.interaction.write.resolution.passes.resolve_replacement import create
    from computer_use.native.contracts import HostPolicy

    facts = button()
    yes = Knowledge.YES
    value = Primitive("value", "native_value_replace", Channel.OBJECT, yes, yes, global_input=Knowledge.NO)
    keyboard = Primitive("keyboard", "key_sequence", Channel.KEYBOARD, yes, yes, text_route=typed_route,
                         global_input=Knowledge.NO)
    facts = replace(facts, platform="windows", primitives=(keyboard, value))
    intent, attempts, policy = Intent("replace", {"text": "whole field"}), Attempts(), HostPolicy()
    native = SimpleNamespace(inspect=AsyncMock(return_value=facts), policy=policy)
    spec = SimpleNamespace(intent=intent, target=facts.binding)
    bound = SimpleNamespace(spec=spec, operation="op", remaining=lambda: 500)
    request = ResolutionInput(bound, AttemptView(), ResolutionMemory())
    frame = asyncio.run(create(native=native)(ResolutionFrame(request, {}), None))
    native.inspect.assert_awaited_once()
    choice = choose(frame.facts, intent, policy, attempts, needs_editing_evidence=frame.needs_editing_evidence)
    assert choice.primitive.id == expected


@pytest.mark.parametrize("equivalence", ["elementClick", "fallbackOnly"])
def test_windows_button_keeps_equivalent_patterns_in_provider_order(equivalence):
    from computer_use.native.contracts import HostPolicy

    facts = button()
    actions = tuple(
        replace(facts.primitives[0], id=method, action=method,
                click=ClickOffer("windows.uia." + method, "semantic", "object_action", "ready",
                                 equivalence=equivalence))
        for method in ("LegacyIAccessible.DoDefaultAction", "Invoke.Invoke")
    )
    facts = replace(facts, platform="windows", native_role="ControlType.Button", action_intent_offers=True,
                    primitives=actions)
    history, policy, intent = Attempts(), HostPolicy(), Intent("click", {})
    choice = choose(facts, intent, policy, history)
    assert choice.primitive == actions[0]
    history.unavailable.add(route_key(choice))
    assert choose(facts, intent, policy, history).primitive == actions[1]


@pytest.mark.parametrize("modern", [False, True])
@pytest.mark.parametrize("equivalence", ["elementClick", "fallbackOnly"])
def test_windows_click_keeps_legacy_physical_requirements_local_to_the_offer(modern, equivalence):
    from computer_use.native.contracts import HostPolicy

    facts = button()
    action, _, pointer = facts.primitives
    action = replace(
        action, action="Invoke.Invoke",
        click=ClickOffer("windows.uia.Invoke.Invoke", "semantic", "object_action", "ready", equivalence=equivalence),
    )
    pointer = replace(
        pointer, click=ClickOffer("windows.pointer", "pointer", "desktop_pointer", "ready",
                                  preference_profile="physicalRequired"),
    )
    facts = replace(facts, platform="windows", native_role="ControlType.Button",
                    action_intent_offers=modern, primitives=(action, pointer))
    intent = Intent("click", {})
    for allowed in (False, True):
        policy = HostPolicy(allow_global_input=allowed)
        # Even a legacy desktop offer cannot veto an independent Win32
        # object action on the exact same binding.
        assert choose(facts, intent, policy, Attempts()).primitive == action
