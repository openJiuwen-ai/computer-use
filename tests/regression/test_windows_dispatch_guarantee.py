# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An addressed Windows mechanism must survive unrelated gaps in evidence."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.errors import ComputerUseError
from computer_use.interaction.write.engine import Engine
from computer_use.interaction.write.routes.policy import Attempts, choose
from computer_use.native.contracts import (
    Channel,
    ClickContinuation,
    ClickOffer,
    ClickReceipt,
    ClickTransportEvidence,
    DesktopImpact,
    Dispatch,
    HostPolicy,
    InputProgress,
    Intent,
    Knowledge,
    StepResult,
)
from computer_use.session.results import action_result
from computer_use_mcp.receipts import failure_evidence, failure_text, receipt_evidence

from regression.test_text_input_routes import KEYS, TARGET, RecordingPort, observed


@pytest.mark.parametrize(("spelling", "wire"), [
    ("Enter", "Return"), ("CTRL+enter", "ctrl+Return"), ("Ctrl+Shift+N", "ctrl+shift+n"),
    (" Control + Page Down ", "ctrl+Page_Down"), ("Win+ArrowLeft", "super+Left"),
    ("Alt+Esc", "alt+Escape"), ("Ctrl+Del", "ctrl+Delete"), ("Ctrl++", "ctrl+shift+="),
    ("Ctrl+Shift+?", "ctrl+shift+/"), ("Shift+Ins", "shift+Insert"), ("Ctrl+F24", "ctrl+F24"),
    ("Spacebar", "space"), ("CTRL", "ctrl"), ("A", "a"),
])
def test_windows_key_spellings_reach_the_existing_wire_chord(spelling, wire):
    from computer_use.client.computer import _key

    controller = SimpleNamespace(transport=SimpleNamespace(platform="windows"))
    assert _key(spelling, controller) == wire


@pytest.mark.parametrize("spelling", ["ctrl+control+n", "Ctrl+", "F25", "cmd+win+a", "ctrl+ctrl"])
def test_windows_key_aliases_do_not_create_ambiguous_chords(spelling):
    from computer_use.client.computer import _key

    controller = SimpleNamespace(transport=SimpleNamespace(platform="windows"))
    with pytest.raises(ComputerUseError, match="unsupported key"):
        _key(spelling, controller)


@pytest.fixture
def anyio_backend():
    return "asyncio"


KEY = Intent("key", {"key": "ctrl+n"})
LOCAL = replace(KEYS, global_input=Knowledge.NO, preparation_options=())
APP = replace(TARGET, node=None)


@pytest.mark.parametrize("identity", [Knowledge.YES, Knowledge.UNKNOWN, Knowledge.NO])
def test_modal_status_does_not_invalidate_an_existing_directed_receiver(identity):
    facts = observed(LOCAL, platform="windows", identity=identity, blocked_by=("child-modal",))
    if identity == Knowledge.NO:
        with pytest.raises(ComputerUseError) as error:
            choose(facts, KEY, None, Attempts())
        assert error.value.code == "stale_target"
        return
    assert choose(facts, KEY, None, Attempts()).primitive == LOCAL


def test_unknown_readiness_with_no_required_preparation_keeps_addressed_key():
    offered = replace(LOCAL, readiness=Knowledge.UNKNOWN)
    facts = observed(offered, platform="windows")
    assert choose(facts, KEY, None, Attempts()).primitive == offered


@pytest.mark.parametrize("complete", [True, False])
@pytest.mark.parametrize("equivalence", [None, "elementClick"])
def test_legacy_same_action_implements_click_despite_duplicate_ids_or_incomplete_list(complete, equivalence):
    route = replace(
        LOCAL, unit="native_action", channel=Channel.OBJECT, action="Invoke.Invoke",
        click=ClickOffer("windows.invoke", "semantic", "object_action", "ready", equivalence=equivalence),
        preparation_options=None,
    )
    facts = observed(
        route, replace(route, id="alternate"), platform="windows", native_role="ControlType.Button",
        actions_complete=complete,
    )
    assert choose(facts, Intent("click", {}), None, Attempts()).primitive.action == "Invoke.Invoke"


def test_agent_instructions_offer_live_windows_catalogue_and_dont_preempt_dispatch():
    from computer_use_mcp.instructions import DESCRIPTION

    assert "On Windows, do not call computer.list_windows" not in DESCRIPTION
    assert "macOS and Windows" in DESCRIPTION.split("def list_windows")[0].split("def list_apps")[-1]
    assert "Windows accepts Enter" in DESCRIPTION
    assert "type_text accepts a single line" not in DESCRIPTION


def test_windows_line_break_is_one_typed_character_and_does_not_switch_to_paste():
    from computer_use.client.computer import _text

    controller = SimpleNamespace(transport=SimpleNamespace(platform="windows"))
    assert _text("甲\r\n乙\n😀", controller=controller) == "甲\r乙\r😀"
    for separator in ("\0", "\x1b", "\x7f", "\t"):
        with pytest.raises(ComputerUseError):
            _text("x" + separator + "y", controller=controller)
    for other in ("macos", "linux"):
        controller.transport.platform = other
        with pytest.raises(ComputerUseError):
            _text("a\nb", controller=controller)


@pytest.mark.anyio
@pytest.mark.parametrize("status", [Dispatch.DISPATCHED, Dispatch.UNKNOWN])
async def test_explicit_windows_focus_is_requested_input_even_on_receiver_unit(status):
    route = replace(LOCAL, unit="prepare_receiver", readiness=Knowledge.NO,
                    pending=("receiver",), preparation_options=("background",))
    result = StepResult(
        TARGET, status, "directed focus", error_code="execution_unknown" if status == Dispatch.UNKNOWN else None
    )
    port = RecordingPort([observed(route, platform="windows")], [result])
    if status == Dispatch.UNKNOWN:
        with pytest.raises(ComputerUseError) as error:
            await Engine(port).execute(Intent("focus", {}), TARGET)
        impact = error.value.impact
    else:
        receipt = await Engine(port).execute(Intent("focus", {}), TARGET)
        assert receipt["status"] == "dispatched"
        impact = receipt["impact"]
    assert len(port.commands) == 1
    assert impact["attempts"][0]["dispatch"] == status.value
    assert not impact["attempts"][0]["preparation_only"]


@pytest.mark.anyio
async def test_explicit_focus_does_not_leave_its_attempted_background_receiver_outstanding():
    route = replace(LOCAL, unit="prepare_receiver", readiness=Knowledge.NO, mechanism_family="localFocus",
                    pending=("receiver",), preparation_options=("background",))
    facts = observed(route, platform="windows")
    result = StepResult(TARGET, Dispatch.NOT_DISPATCHED, "the shared host has a different receiver",
                        error_code="input_unavailable", retry_reason="preparationUnavailable")

    class FocusPort(RecordingPort):
        platform = "windows"
        supports_address_inspection = True

        async def inspect(self, operation, target, timeout_ms, *, minimum=False, within=()):
            return facts

    port = FocusPort([], [result])
    with pytest.raises(ComputerUseError) as error:
        await Engine(port).execute(Intent("focus", {}), TARGET)
    impact = error.value.impact
    assert len(port.commands) == 1 and not impact["attempts"][0]["preparation_only"]
    assert impact["decisions"][-1]["remaining"] == ()
    assert impact["decisions"][-1]["reason"] == "exhausted"


@pytest.mark.parametrize(
    "intent,unit,channel,parameters",
    [
        ("key", "key_sequence", Channel.KEYBOARD, {"key": "ctrl+n"}),
        ("insert", "key_sequence", Channel.KEYBOARD, {"text": "xyz"}),
        ("replace", "native_value_replace", Channel.OBJECT, {"text": "xyz"}),
        ("paste", "clipboard_paste", Channel.KEYBOARD, {"text": "xyz"}),
        ("scroll", "native_scroll", Channel.OBJECT, {"pages": 1}),
        ("scroll", "pointer_sequence", Channel.POINTER, {"pages": 1}),
        ("drag", "pointer_sequence", Channel.POINTER, {"fromX": 1, "fromY": 1, "toX": 7, "toY": 9}),
        ("action", "native_action", Channel.OBJECT, {"action": "Invoke"}),
    ],
)
@pytest.mark.parametrize("readiness", [Knowledge.UNKNOWN, Knowledge.YES])
def test_only_addressed_mechanism_with_unknown_provider_support(intent, unit, channel, parameters, readiness):
    route = replace(
        LOCAL, unit=unit, channel=channel, action=parameters.get("action"), supported=Knowledge.UNKNOWN,
        readiness=readiness,
    )
    facts = observed(route, platform="windows", enabled=Knowledge.UNKNOWN)
    command = choose(facts, Intent(intent, parameters), HostPolicy(), Attempts())
    assert command.primitive == route and not command.prepare and not command.foreground


@pytest.mark.parametrize("platform", ["windows", "linux", "macos"])
def test_addressed_offers_use_the_same_support_contract(platform):
    local = replace(LOCAL, supported=Knowledge.UNKNOWN)
    assert choose(observed(local, platform=platform), KEY, HostPolicy(), Attempts()).primitive == local
    for unavailable in (replace(local, supported=Knowledge.NO), replace(local, global_input=Knowledge.UNKNOWN)):
        with pytest.raises(ComputerUseError):
            choose(observed(unavailable, platform=platform), KEY, HostPolicy(), Attempts())


@pytest.mark.anyio
@pytest.mark.parametrize("field", ["identity", "within_scope"])
async def test_addressed_window_survives_missing_optional_proof(field):
    facts = observed(LOCAL, platform="windows", binding=APP, **{field: Knowledge.UNKNOWN})
    # A second provider read would replace the callable native contract
    # before the final address check. It must not be a dispatch prerequisite.
    port = RecordingPort([facts, observed(platform="windows", binding=APP)],
                         [StepResult(APP, Dispatch.DISPATCHED, "posted")])
    await Engine(port).execute(KEY, APP)
    assert [c.target for c in port.commands] == [APP] and port.inspections == 1

    for lost in (replace(facts, **{field: Knowledge.NO}), replace(facts, binding=replace(APP, surface="other"))):
        port = RecordingPort([lost], [])
        with pytest.raises(ComputerUseError) as failure:
            await Engine(port).execute(KEY, APP)
        assert failure.value.code == "stale_target" and not port.commands


@pytest.mark.anyio
@pytest.mark.parametrize("code", [
    "observation_unavailable", "unsupported_operation", "input_unavailable", "cancelled", "stale_target",
])
async def test_optional_window_catalogue_claim_does_not_retire_a_known_address(monkeypatch, code):
    from computer_use.interaction.query.instances import scope

    directory = {"session": APP.session}
    controller = SimpleNamespace(port=SimpleNamespace(calls=SimpleNamespace(retired=False), platform="windows"))
    error = ComputerUseError({"code": code, "detail": "catalogue failure", "target": "test", "effect": "none"})
    monkeypatch.setattr(scope, "refresh", AsyncMock(side_effect=error))
    monkeypatch.setattr(scope, "instance_state", lambda ui: SimpleNamespace(directory=directory))
    monkeypatch.setattr(scope, "validate_session", lambda controller, ui: None)

    async def refresh(root, accepts=True):
        return await scope.refresh_input_scope(
            controller, object(), root=root, accessibility=False, accepts_directory=lambda facts: accepts,
        )

    for root, accepts in [(None, True), (APP, False)]:
        with pytest.raises(ComputerUseError):
            await refresh(root, accepts)
    if code in ("cancelled", "stale_target"):
        with pytest.raises(ComputerUseError):
            await refresh(APP)
        return
    assert await refresh(APP) is directory


@pytest.mark.anyio
@pytest.mark.parametrize("reason", [
    "unavailable", "transport", "observation", "recipientChanged", "userTakeover", "deadline", "cancelled",
])
async def test_known_zero_with_no_retry_hint_is_distinct_from_takeover(reason):
    other = replace(LOCAL, id="alternate", mechanism_family="virtualRuntime")
    failure = StepResult(
        TARGET, Dispatch.NOT_DISPATCHED, "no key entered", error_code="input_unavailable",
        input_progress=InputProgress("keyEvent", 2, 0, 0, False, reason),
    )
    port = RecordingPort(
        [observed(LOCAL, other, platform="windows")],
        [failure, StepResult(TARGET, Dispatch.DISPATCHED, "posted")],
    )
    if reason in ("userTakeover", "deadline", "cancelled"):
        with pytest.raises(ComputerUseError):
            await Engine(port).execute(KEY, TARGET)
        assert len(port.commands) == 1
        return
    result = action_result(await Engine(port).execute(KEY, TARGET))
    assert [c.primitive for c in port.commands] == [LOCAL, other]
    assert [a["dispatch"] for a in receipt_evidence(result)["impact"]["attempts"]] == [
        "notDispatched", "dispatched",
    ]


@pytest.mark.parametrize("reason", ["transport", "observation"])
def test_zero_receipt_can_express_local_failure_without_hiding_its_cause(reason):
    step = StepResult(
        TARGET, Dispatch.NOT_DISPATCHED, "provider did not accept the command", error_code="input_unavailable",
        retry_reason="routeUnavailable", input_progress=InputProgress("command", 1, 0, 0, False, reason),
    )
    with pytest.raises(ValueError):
        replace(step, input_progress=replace(step.input_progress, stop_reason="userTakeover"))
    with pytest.raises(ValueError):
        replace(step, dispatch=Dispatch.UNKNOWN, input_progress=replace(step.input_progress, more_may_have_run=True))


@pytest.mark.anyio
@pytest.mark.parametrize("code", [
    "permission_required", "blocked_by_modal", "observation_unavailable", "execution_failed", "execution_unknown",
])
@pytest.mark.parametrize("revoked", [False, True])
async def test_zero_transport_receipt_evaluates_remaining_local_channels_unless_ownership_ended(code, revoked):
    impact = DesktopImpact("partial", (), Knowledge.NO, "notUsed",
                           revocation_reason="directedOwner" if revoked else None)
    unsent = StepResult(
        TARGET, Dispatch.NOT_DISPATCHED, "did not submit any keys", error_code=code, impact=impact,
        input_progress=InputProgress("keyEvent", 2, 0, 0, False, "transport"),
    )
    other = replace(LOCAL, id="alternate", mechanism_family="windowMessages")
    port = RecordingPort([observed(LOCAL, other, platform="windows")],
                         [unsent, StepResult(TARGET, Dispatch.DISPATCHED, "posted")])
    if revoked:
        with pytest.raises(ComputerUseError):
            await Engine(port).execute(KEY, TARGET)
        assert len(port.commands) == 1
    else:
        await Engine(port).execute(KEY, TARGET)
        assert [c.primitive for c in port.commands] == [LOCAL, other]


@pytest.mark.anyio
async def test_lost_local_recipient_with_a_proven_empty_prefix_rechecks_the_original_window():
    original = replace(TARGET, node=None)
    changed = StepResult(
        original, Dispatch.NOT_DISPATCHED, "child was replaced before DOWN", error_code="stale_target",
        input_progress=InputProgress("keyEvent", 2, 0, 0, False, "recipientChanged"),
    )
    direct = replace(LOCAL, id="original", mechanism_family="windowMessages")
    port = RecordingPort(
        [observed(LOCAL, direct, platform="windows", binding=original)],
        [changed, StepResult(original, Dispatch.DISPATCHED, "posted")],
    )
    await Engine(port).execute(KEY, original)
    assert [(c.primitive, c.target) for c in port.commands] == [(LOCAL, original), (direct, original)]


@pytest.mark.anyio
@pytest.mark.parametrize("revoked", [True, False])
@pytest.mark.parametrize("code", ["input_unavailable", "execution_failed"])
async def test_clean_legacy_zero_is_a_receipt_even_with_no_replan_hint(revoked, code):
    impact = DesktopImpact("partial", (), Knowledge.NO, "notUsed",
                           revocation_reason="directedOwner" if revoked else None)
    unsent = StepResult(TARGET, Dispatch.NOT_DISPATCHED, "queue unavailable", error_code=code,
                        impact=impact)
    alternative = replace(LOCAL, id="alternate", mechanism_family="windowMessages")
    port = RecordingPort([observed(LOCAL, alternative, platform="windows")],
                         [unsent, StepResult(TARGET, Dispatch.DISPATCHED, "posted")])
    if revoked:
        with pytest.raises(ComputerUseError):
            await Engine(port).execute(KEY, TARGET)
        assert len(port.commands) == 1
    else:
        await Engine(port).execute(KEY, TARGET)
        assert [c.primitive for c in port.commands] == [LOCAL, alternative]


@pytest.mark.anyio
@pytest.mark.parametrize("continuation", ["stop", "reselectWithinScope"])
async def test_clean_zero_insertion_reaches_the_independent_click_route_without_a_retry_hint(continuation):
    action = replace(
        LOCAL, unit="native_action", channel=Channel.OBJECT, action="Invoke.Invoke",
        click=ClickOffer("windows.invoke", "semantic", "object_action", "ready", equivalence="elementClick"),
        preparation_options=None,
    )
    pointer = replace(
        LOCAL, id="point", unit="pointer_sequence", channel=Channel.POINTER,
        click=ClickOffer("windows.windowMessage", "pointer", "surface_pointer", "ready"), preparation_options=None,
    )
    facts = observed(action, pointer, platform="windows", native_role="ControlType.Button")
    intent = Intent("click", {})
    first = choose(facts, intent, HostPolicy(), Attempts()).primitive
    other = pointer if first == action else action
    rejected = ClickReceipt((), ClickTransportEvidence("inserted", True, True, 0, 1),
                            ClickContinuation(continuation, TARGET, first.click.route_family))
    sent = ClickReceipt((), ClickTransportEvidence("inserted", True, True, 1, 1),
                        ClickContinuation("stop", TARGET, other.click.route_family))
    port = RecordingPort([facts], [
        StepResult(TARGET, Dispatch.NOT_DISPATCHED, "no insertion", error_code="input_unavailable", click=rejected),
        StepResult(TARGET, Dispatch.DISPATCHED, "issued", click=sent),
    ])
    if continuation == "stop":
        with pytest.raises(ComputerUseError):
            await Engine(port).execute(intent, TARGET)
        assert len(port.commands) == 1
    else:
        await Engine(port).execute(intent, TARGET)
        assert [c.primitive for c in port.commands] == [first, other]


@pytest.mark.anyio
async def test_legacy_zero_reinspects_the_original_address_before_declaring_it_exhausted():
    unsent = StepResult(APP, Dispatch.NOT_DISPATCHED, "legacy failure", error_code="input_unavailable")
    port = RecordingPort([observed(LOCAL, platform="windows", binding=APP)], [unsent])
    port.platform = "windows"
    with pytest.raises(ComputerUseError) as failed:
        await Engine(port).execute(KEY, APP)
    last = failure_evidence(failed.value)["impact"]["decisions"][-1]
    assert port.inspections == 2 and len(port.commands) == 1
    assert last["dispatch"] == "notDispatched" and last["reason"] == "exhausted"
    assert last["unresolved"] == last["remaining"] == []


@pytest.mark.anyio
async def test_empty_offer_records_an_unimplemented_route_without_an_input_attempt():
    port = RecordingPort([observed(platform="windows", binding=APP)], [])
    with pytest.raises(ComputerUseError) as failure:
        await Engine(port).execute(KEY, APP)
    assert not port.commands
    impact = failure_evidence(failure.value)["impact"]
    assert not impact["attempts"]
    assert impact["decisions"][-1]["reason"] == "missingMechanism"
    assert impact["decisions"][-1]["remaining"] == ["key_sequence"]
    assert "ctrl+n" not in str(impact)


class AddressPort(RecordingPort):
    platform = "windows"
    supports_address_inspection = True

    def __init__(self, first, *, available=True):
        super().__init__([], [StepResult(APP, Dispatch.DISPATCHED, "posted")])
        self.first, self.available, self.queries = first, available, []

    async def inspect(self, operation, target, timeout_ms, *, minimum=False, within=()):
        assert target == APP
        self.queries.append((operation, minimum, within))
        if not minimum and self.first:
            raise ComputerUseError({"code": self.first, "detail": "local probe", "target": "test", "effect": "none"})
        routes = [LOCAL] if minimum and self.available else []
        return observed(*routes, platform="windows", binding=APP)


@pytest.mark.anyio
async def test_failed_captured_action_reaches_the_point_without_repeating_the_provider_probe():
    point = replace(APP, capture="frame")
    action = replace(
        LOCAL, unit="native_action", channel=Channel.OBJECT, action="Invoke.Invoke",
        click=ClickOffer("windows.invoke", "semantic", "object_action", "ready", equivalence="capturedPointClick"),
        preparation_options=None,
    )
    pointer = replace(
        LOCAL, id="point", unit="pointer_sequence", channel=Channel.POINTER,
        click=ClickOffer("windows.directed", "pointer", "surface_pointer", "ready"), preparation_options=None,
    )

    class Capture(AddressPort):
        async def inspect(self, operation, target, timeout_ms, *, minimum=False, within=()):
            assert target == point
            self.queries.append(minimum)
            if len(self.queries) > 1 and not minimum:
                raise TimeoutError("a second provider probe consumed the point dispatch budget")
            offers = (pointer,) if minimum else (action, pointer)
            return observed(*offers, platform="windows", binding=point)

    port = Capture(None)
    port.results = [
        StepResult(point, Dispatch.NOT_DISPATCHED, "editor changed", preparation=("localDocumentFocus",),
                   error_code="input_unavailable", retry_reason="routeUnavailable",
                   click=ClickReceipt((), ClickTransportEvidence("none", False, False),
                                      ClickContinuation("reselectWithinScope", point, action.click.route_family))),
        StepResult(point, Dispatch.DISPATCHED, "posted",
                   click=ClickReceipt((), ClickTransportEvidence("posted", True, True, 2, 2),
                                      ClickContinuation("stop", point, pointer.click.route_family))),
    ]
    intent = Intent("click", {"button": "left", "count": 1, "x": 10, "y": 9})
    result = action_result(await Engine(port).execute(intent, point))
    assert port.queries == [False, True]
    assert [c.primitive for c in port.commands] == [action, pointer]
    assert result.impact.attempts[-1].transport["kind"] == "posted"
    assert result.impact.attempts[-1].transport["submitted"] == 2
    assert result.impact.decisions[-1]["dispatch"] == "dispatched"


@pytest.mark.anyio
@pytest.mark.parametrize("code", ["execution_unknown", "execution_failed"])
async def test_zero_text_after_local_activation_preserves_original_address_fallback(code):
    direct = replace(LOCAL, id="original", mechanism_family="windowMessages")

    class Editor(AddressPort):
        async def inspect(self, operation, target, timeout_ms, *, minimum=False, within=()):
            assert target == APP
            self.queries.append(minimum)
            return observed(direct if minimum else LOCAL, platform="windows", binding=APP)

    port = Editor(None)
    port.results = [
        StepResult(APP, Dispatch.NOT_DISPATCHED, "local activation timed out", preparation=("local keyboard receiver",),
                   error_code=code, retry_reason="routeUnavailable",
                   input_progress=InputProgress("utf16", 2, 0, 0, False, "transport")),
        StepResult(APP, Dispatch.DISPATCHED, "posted"),
    ]
    result = await Engine(port).execute(Intent("insert", {"text": "xy"}), APP)
    assert result["status"] == "dispatched" and port.queries[-1]
    assert [(c.target, c.primitive) for c in port.commands] == [(APP, LOCAL), (APP, direct)]


@pytest.mark.anyio
@pytest.mark.parametrize(("intent", "direct", "alternative"), [
    (Intent("scroll", {"pages": 1, "direction": "down"}), "pointer_sequence", "native_scroll"),
    (Intent("insert", {"text": "x"}), "key_sequence", "native_text_edit"),
    (Intent("replace", {"text": "x"}), "key_sequence", "native_value_replace"),
])
async def test_failed_minimum_submission_reopens_independent_object_on_same_lease(intent, direct, alternative):
    class Recovering(AddressPort):
        async def inspect(self, operation, target, timeout_ms, *, minimum=False, within=()):
            assert target == TARGET
            self.queries.append((operation, minimum))
            if len(self.queries) == 1:
                raise ComputerUseError({
                    "code": "observation_incomplete", "detail": "optional probe", "target": "test", "effect": "none",
                })
            if minimum:
                unit = replace(LOCAL, unit=direct, channel=Channel.POINTER if direct == "pointer_sequence"
                               else Channel.KEYBOARD, mechanism_family=None if direct == "pointer_sequence"
                               else "windowMessages")
            else:
                unit = replace(LOCAL, id="object", unit=alternative, channel=Channel.OBJECT)
            return observed(unit, platform="windows", binding=target)

    port = Recovering(None)
    port.results = [
        StepResult(TARGET, Dispatch.NOT_DISPATCHED, "withdrawn", error_code="input_unavailable",
                   retry_reason="routeUnavailable"),
        StepResult(TARGET, Dispatch.DISPATCHED, "object accepted"),
    ]
    result = await Engine(port).execute(intent, TARGET)
    assert result["status"] == "dispatched"
    assert [c.primitive.unit for c in port.commands] == [direct, alternative]
    assert [flag for _, flag in port.queries] == [False, True, False]
    assert all(lease is port.queries[0][0] for lease, _ in port.queries)


@pytest.mark.anyio
@pytest.mark.parametrize("independent", [False, True])
async def test_shared_editor_explains_only_absent_selection_address_and_never_hides_an_offer(independent):
    class Host(AddressPort):
        async def inspect(self, operation, target, timeout_ms, *, minimum=False, within=()):
            routes = [replace(LOCAL, unit="native_text_edit", channel=Channel.OBJECT)] if independent else []
            facts = observed(*routes, platform="windows", binding=target)
            return replace(facts, address_issue="sharedReceiver", selection_issue="ancestorWindow")

    port = Host(None)
    port.results = [StepResult(TARGET, Dispatch.DISPATCHED, "object accepted")]
    intent = Intent("insert", {"text": "a"})
    if independent:
        assert (await Engine(port).execute(intent, TARGET))["status"] == "dispatched"
        assert [c.primitive.unit for c in port.commands] == ["native_text_edit"]
        return
    with pytest.raises(ComputerUseError) as failure:
        await Engine(port).execute(intent, TARGET)
    end = failure.value.impact["decisions"][-1]
    assert end["reason"] == "addressUnavailable"
    assert end["blocked"] == ("native_text_edit", "key_sequence") and not end["remaining"]
    assert not port.commands and end["selection_issue"] == "ancestorWindow"


@pytest.mark.anyio
@pytest.mark.parametrize(("issue", "intent"), [
    ("otherControl", Intent("click", {"pointerOnly": True})),
    ("noMenuSurface", Intent("click", {})),
    ("sharedReceiver", KEY),
])
async def test_original_address_has_a_specific_failure_only_after_the_independent_check(issue, intent):
    class ConflictPort(AddressPort):
        async def inspect(self, operation, target, timeout_ms, *, minimum=False, within=()):
            self.queries.append(minimum)
            facts = observed(platform="windows", binding=target, unavailable_reason="Original address unavailable")
            return replace(facts, address_issue=issue, actions_complete=issue == "noMenuSurface") if minimum else facts

    port = ConflictPort(None)
    with pytest.raises(ComputerUseError) as failure:
        await Engine(port).execute(intent, TARGET)
    assert not port.commands and port.queries == [False, True]
    end = failure.value.impact["decisions"][-1]
    assert end["reason"] == "addressUnavailable" and end["address_issue"] == issue
    assert end["dispatch"] == "notDispatched" and end["blocked"] == end["expected"]
    assert not end["remaining"] and not end["unresolved"]


@pytest.mark.parametrize(("kind", "options", "target", "expected"), [
    ("click", {}, TARGET, ("native_action", "pointer_sequence")),
    ("click", {"pointerOnly": True}, TARGET, ("pointer_sequence",)),
    ("click", {"button": "right"}, TARGET, ("pointer_sequence",)),
    ("click", {"count": 2}, TARGET, ("pointer_sequence",)),
    ("click", {"x": 3, "y": 9}, replace(APP, capture="view"), ("native_action", "pointer_sequence")),
    ("scroll", {"direction": "left", "pages": .3}, TARGET, ("native_scroll", "pointer_sequence")),
    ("drag", {}, replace(APP, capture="view"), ("pointer_sequence",)),
    ("insert", {"text": "x"}, APP, ("native_text_edit", "key_sequence")),
    ("insert", {"text": "x"}, TARGET, ("native_text_edit", "key_sequence")),
    ("replace", {"text": "x"}, TARGET, ("native_value_replace", "native_text_edit", "key_sequence")),
    ("key", {"key": "ctrl+s"}, APP, ("key_sequence",)),
    ("focus", {}, TARGET, ("prepare_receiver",)),
    ("action", {"action": "Invoke.Invoke"}, TARGET, ("native_action",)),
    ("openMenu", {}, TARGET, ("native_action",)),
    ("paste", {"text": "x"}, APP, ("clipboard_paste",)),
])
def test_original_delivery_obligations_exist_even_without_provider_declarations(kind, options, target, expected):
    from computer_use.interaction.write.delivery import deliveries

    assert deliveries(Intent(kind, options), target) == expected
    assert not deliveries(Intent(kind, options, global_input=True), target)


@pytest.mark.anyio
@pytest.mark.parametrize("blocked", ["windowMessages", "pasteKey", "independentPaste"])
async def test_exhausted_driver_does_not_report_an_undeclared_mechanism(blocked):
    class Single(AddressPort):
        async def inspect(self, operation, target, timeout_ms, *, minimum=False, within=()):
            self.queries.append(minimum)
            route = replace(LOCAL, id=str(len(self.queries)), unit="clipboard_paste", mechanism_family=blocked)
            return observed(route, platform="windows", binding=APP)

    port = Single(None)
    port.results = [StepResult(APP, Dispatch.NOT_DISPATCHED, "channel closed", error_code="input_unavailable",
                               retry_reason="routeUnavailable")]
    with pytest.raises(ComputerUseError) as failed:
        await Engine(port).execute(Intent("paste", {"text": "privateclipboard"}), APP)
    assert port.queries == [False, False, True] and len(port.commands) == 1
    evidence = failure_evidence(failed.value)["impact"]
    assert "privateclipboard" not in str(evidence)
    decisions = evidence["decisions"]
    first = next(d for d in decisions if d["stage"] == "execution")
    assert first["attempt"] == 1 and first["mechanism"] == blocked and first["cleanup"] == "complete"
    assert decisions[-1]["reason"] == "exhausted"
    assert decisions[-1]["unresolved"] == decisions[-1]["remaining"] == []
    assert decisions[-1]["minimum"]


@pytest.mark.anyio
@pytest.mark.parametrize("origin", ["resolution", "execution"])
async def test_local_permission_denial_keeps_an_independent_authorized_route(origin):
    class Restricted(AddressPort):
        async def inspect(self, operation, target, timeout_ms, *, minimum=False, within=()):
            self.queries.append(minimum)
            if origin == "resolution" and not minimum:
                raise ComputerUseError(
                    {
                        "code": "permission_required",
                        "detail": "provider denied",
                        "target": "local only",
                        "effect": "none",
                    }
                )
            route = replace(LOCAL, mechanism_family="windowMessages") if minimum else LOCAL
            return observed(route, platform="windows", binding=APP)

    port = Restricted(None)
    if origin == "execution":
        port.results.insert(0, StepResult(
            APP, Dispatch.NOT_DISPATCHED, "denied before input", error_code="permission_required",
            retry_reason="routeUnavailable",
        ))
    result = action_result(await Engine(port).execute(KEY, APP))
    assert port.queries[-1] and port.commands[-1].primitive.mechanism_family == "windowMessages"
    assert sum(c.primitive.mechanism_family == "windowMessages" for c in port.commands) == 1
    assert result.status == "dispatched"


@pytest.mark.anyio
@pytest.mark.parametrize("reason", ["routeUnavailable", None])
@pytest.mark.parametrize("preparation", [(), ("localActivation",)])
async def test_exhausted_editor_route_still_leaves_a_direct_address(reason, preparation):
    class OnlyWindow(AddressPort):
        async def inspect(self, operation, target, timeout_ms, *, minimum=False, within=()):
            self.queries.append(minimum)
            unit = replace(LOCAL, mechanism_family="windowMessages") if minimum else LOCAL
            return observed(unit, platform="windows", binding=APP)

    port = OnlyWindow(None)
    port.results.insert(0, StepResult(
        APP, Dispatch.NOT_DISPATCHED, "no editor", preparation,
        error_code="input_unavailable", retry_reason=reason,
        input_progress=InputProgress("keyEvent", 2, 0, 0, False, "unavailable"),
    ))
    await Engine(port).execute(KEY, APP)
    assert [c.primitive.mechanism_family for c in port.commands] == [None, "windowMessages"]
    assert port.queries.count(True) == 1


@pytest.mark.anyio
@pytest.mark.parametrize("first", [None, "documentCommand"])
async def test_zero_dispatch_precondition_refresh_is_local_to_a_real_mechanism(first):
    def offers(serial):
        return observed(
            *(replace(LOCAL, id=f"{serial}-{family}", mechanism_family=family)
              for family in (first, "virtualRuntime", "windowMessages")),
            platform="windows", binding=APP,
        )

    unstable = StepResult(
        APP,
        Dispatch.NOT_DISPATCHED,
        "recipient changed",
        error_code="input_unavailable",
        retry_reason="preconditionChanged",
        input_progress=InputProgress("keyEvent", 2, 0, 0, False, "recipientChanged"),
    )
    port = RecordingPort([offers(i) for i in range(5)], [unstable] * 4 + [StepResult(APP, Dispatch.DISPATCHED, "sent")])
    await Engine(port).execute(KEY, APP)
    assert [c.primitive.mechanism_family for c in port.commands] == [
        first, first, "virtualRuntime", "virtualRuntime", "windowMessages",
    ]
    assert all(c.target == APP for c in port.commands)


@pytest.mark.anyio
@pytest.mark.parametrize("families", [
    ("pasteKey", "windowMessages"), ("windowMessages", "pasteKey"), ("zeta", "alpha"),
])
async def test_paste_keeps_the_addressed_receivers_preference_and_independent_fallback(families):
    units = [replace(LOCAL, id=family, unit="clipboard_paste", mechanism_family=family) for family in families]
    facts = observed(*units, platform="windows", binding=APP)
    port = RecordingPort(
        [facts, facts],
        [
            StepResult(APP, Dispatch.NOT_DISPATCHED, "receiver unavailable", error_code="input_unavailable",
                       retry_reason="routeUnavailable"),
            StepResult(APP, Dispatch.DISPATCHED, "sent"),
        ],
    )
    result = action_result(await Engine(port).execute(Intent("paste", {"text": "sample"}), APP))
    assert tuple(c.primitive.mechanism_family for c in port.commands) == families
    first = next(d for d in result.impact.decisions if d["stage"] == "execution")
    assert first["unresolved"] == (families[1],)


def test_explicit_paste_chord_is_not_an_arbitrary_keyboard_action():
    paste = replace(LOCAL, unit="clipboard_paste", mechanism_family="pasteKey", keyboard_editing="paste")
    assert paste.global_input == Knowledge.NO
    with pytest.raises(ValueError):
        replace(paste, unit="key_sequence")


@pytest.mark.anyio
async def test_windows_menu_expansion_implementations_do_not_consume_one_another():
    def action(name):
        return replace(LOCAL, unit="native_action", channel=Channel.OBJECT, id=name, action=name,
                       satisfies_intent="openMenu")

    expand = action("ExpandCollapse.Expand")
    submenu = action("LegacyIAccessible.OpenSubmenu")
    changes = {"platform": "windows", "action_intent_offers": True}
    port = RecordingPort(
        [observed(expand, submenu, **changes), observed(replace(expand, id="refreshed"), submenu, **changes)],
        [
            StepResult(TARGET, Dispatch.NOT_DISPATCHED, "method absent", error_code="input_unavailable",
                       retry_reason="routeUnavailable"),
            StepResult(TARGET, Dispatch.DISPATCHED, "opened"),
        ],
    )
    result = action_result(await Engine(port).execute(Intent("openMenu", {}), TARGET))
    assert [c.primitive.action for c in port.commands] == [expand.action, submenu.action]
    first = next(d for d in result.impact.decisions if d["stage"] == "execution")
    assert first["remaining"] == ("native_action",)


@pytest.mark.anyio
async def test_modal_blocks_provider_but_retains_the_requested_app_address():
    port = AddressPort("blocked_by_modal")
    await Engine(port).execute(KEY, APP)
    assert [c.target for c in port.commands] == [APP]


@pytest.mark.anyio
async def test_independent_address_probe_follows_driver_capability_without_platform_name():
    port = AddressPort("observation_incomplete")
    port.platform = None
    await Engine(port).execute(KEY, APP)
    assert [minimum for _, minimum, _ in port.queries] == [False, True]
    assert [c.target for c in port.commands] == [APP]


@pytest.mark.anyio
@pytest.mark.parametrize("first", [None, "observation_unavailable", "input_unavailable"])
async def test_missing_offer_or_failed_read_requests_original_address_only_once(first):
    port = AddressPort(first)
    raw = await Engine(port).execute(KEY, APP)
    assert port.queries == [("operation", False, ()), ("operation", True, ())]
    assert [c.target for c in port.commands] == [APP]
    evidence = receipt_evidence(action_result(raw))["impact"]
    assert len(evidence["attempts"]) == 1
    assert any(d["reason"] == "inspectAddress" for d in evidence["decisions"])
    assert evidence["decisions"][-1]["stage"] == "execution"
    assert evidence["decisions"][-1]["dispatch"] == "dispatched"


@pytest.mark.anyio
@pytest.mark.parametrize("platform", ["windows", "macos"])
async def test_binding_gap_reaches_sdk_and_mcp_without_a_fake_attempt(monkeypatch, platform):
    from computer_use.interaction.agent.pipeline import AgentDispatch
    from computer_use.interaction.agent.requests import UIKeyboard

    controller = SimpleNamespace(
        transport=SimpleNamespace(platform=platform), port=SimpleNamespace(policy=HostPolicy()),
    )
    api = SimpleNamespace(controller=controller, write=None, lookup=None)
    failure = ComputerUseError(
        {"code": "stale_target", "detail": "window closed", "target": "window", "effect": "none"}
    )
    monkeypatch.setattr("computer_use.interaction.agent.scope.request_scope", AsyncMock(side_effect=failure))
    with pytest.raises(ComputerUseError) as exc:
        await AgentDispatch(api)._arun(UIKeyboard(object(), "press_key", {"key": "ctrl+n"}, 7), None)
    if platform == "macos":
        assert exc.value.impact is None
        return
    evidence = failure_evidence(exc.value)["impact"]
    assert evidence["attempts"] == []
    assert evidence["decisions"][0]["stage"] == "binding"
    assert evidence["decisions"][0]["address"] == "window"
    message = failure_text(exc.value)
    assert "binding" in message and "not dispatched" in message and "ctrl+n" not in message


@pytest.mark.anyio
@pytest.mark.parametrize("first", [None, "stale_target", "blocked_by_modal", "deadline_exceeded"])
async def test_no_unbounded_fallback_or_crossing_terminal_obstacle(first):
    port = AddressPort(first, available=False)
    with pytest.raises(ComputerUseError):
        await Engine(port).execute(KEY, APP)
    assert not port.commands and len(port.queries) == (1 if first in ("stale_target", "deadline_exceeded") else 2)


@pytest.mark.anyio
@pytest.mark.parametrize("platform", ["windows", "macos", "linux"])
async def test_addressed_candidates_keep_driver_order_and_recover_clean_zero_without_optional_extensions(platform):
    first, second = (replace(LOCAL, id=name, mechanism_family=name) for name in ("zeta", "alpha"))
    initial = observed(first, second, platform=platform, binding=APP)
    refreshed = replace(initial, primitives=(replace(first, id="changed"), second))
    port = RecordingPort([initial, refreshed], [
        StepResult(APP, Dispatch.NOT_DISPATCHED, "no receiver", error_code="input_unavailable"),
        StepResult(APP, Dispatch.DISPATCHED, "sent"),
    ])
    await Engine(port).execute(KEY, APP)
    assert [c.primitive for c in port.commands] == [first, second]
    assert port.finished == ["operation"]


@pytest.mark.anyio
async def test_original_address_check_is_independent_of_detailed_receipts():
    port = AddressPort("blocked_by_modal")
    await Engine(port).execute(KEY, APP)
    assert [c.target for c in port.commands] == [APP]
    assert port.queries == [("operation", False, ()), ("operation", True, ())]


@pytest.mark.parametrize("boundary", [{"blocked_by": ("modal",)}, {"identity": Knowledge.UNKNOWN}])
def test_one_addressed_contract_does_not_unblock_an_unrelated_offer(boundary):
    legacy = replace(KEYS, id="a", global_input=Knowledge.NO)
    directed = replace(LOCAL, id="z")
    assert choose(observed(legacy, directed, **boundary), KEY, None, Attempts()).primitive == directed


@pytest.mark.anyio
@pytest.mark.parametrize("selected", [False, True])
async def test_ordinary_port_queries_original_binding_only_after_a_selected_scope_fails(monkeypatch, selected):
    from computer_use.interaction.write.resolution.passes import resolve_scroll
    from computer_use.native.contracts import ScrollActuator

    actuator = ScrollActuator("page", "viewport", "bar") if selected else None
    query = SimpleNamespace(resolve=AsyncMock(return_value=actuator), basis=())
    monkeypatch.setattr(resolve_scroll, "ScrollQuery", lambda *_: query)
    wheel = replace(LOCAL, unit="pointer_sequence", channel=Channel.POINTER)
    scopes = []

    class OrdinaryPort(RecordingPort):
        capabilities = ("nativeScroll",)

        async def inspect(self, operation, target, timeout_ms, *, actuator=None, basis=(), within=()):
            assert target == TARGET and operation == "operation" and not within
            scopes.append(actuator)
            if len(scopes) == 1:
                raise ComputerUseError({
                    "code": "observation_incomplete", "effect": "none", "target": "page", "detail": "Provider unavailable."
                })
            return observed(wheel)

    port = OrdinaryPort([], [StepResult(TARGET, Dispatch.DISPATCHED, "wheel")])
    scroll = Intent("scroll", {"direction": "down", "pages": 1})
    if not selected:
        with pytest.raises(ComputerUseError, match="Provider unavailable"):
            await Engine(port).execute(scroll, TARGET)
        assert scopes == [None] and not port.commands
        return
    assert (await Engine(port).execute(scroll, TARGET))["status"] == "dispatched"
    assert scopes == [actuator, None] and len(port.commands) == 1
    assert port.commands[0].target == TARGET and port.commands[0].actuator is None
