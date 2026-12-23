# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A Windows object operation negotiates input evidence independently of Computer."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.errors import ComputerUseError
from computer_use.interaction.write.engine import Engine
from computer_use.native.contracts import Binding, Dispatch, GlobalTarget, HostPolicy, Intent, Knowledge, StepResult
from computer_use.native.semantics import control_capabilities, input_container
from computer_use.native.transport import ConnectionPort, decode_context, decode_step_result, encode_target
from computer_use.protocol.execution import decode_begin, decode_execution_result
from computer_use.session.results import action_result
from computer_use_mcp.receipts import failure_evidence, failure_text, receipt_evidence

from regression.test_main_read_transport_compat import input_context
from regression.test_text_input_routes import KEYS, TARGET, RecordingPort, observed


@pytest.fixture
def anyio_backend():
    return "asyncio"


APP = Binding("session", "app", "window", "surface")
ELEMENT = Binding("session", "app", "window", "surface", "control")
GLOBAL = GlobalTarget("session")


@pytest.mark.parametrize(
    "extra, direct",
    [
        ({}, True),
        ({"ControlType": "ControlType.Pane"}, False),
        ({"SupportedPatterns": []}, False),
        ({"Text.IsReadOnly": "mixed"}, False),
        ({"Value.IsReadOnly": True}, False),
        ({"IsKeyboardFocusable": False}, False),
    ],
)
def test_writable_document_group_keeps_its_keyboard_binding(extra, direct):
    node = {
        "values": {
            "ControlType": "ControlType.Group",
            "IsKeyboardFocusable": True,
            "SupportedPatterns": ["TextPatternIdentifiers.Pattern"],
            "Text.IsReadOnly": False,
            "Text.SupportedTextSelection": "Single",
            **extra,
        },
        "fieldStatus": {},
        "actions": {"state": "complete", "items": []},
    }
    assert input_container("windows", node) is not direct
    caps = control_capabilities("windows", node, ("nativeTextInput",))
    assert (caps["typeText"] == "available") is direct
    assert caps["replaceText"] != "available"
    features = ("nativeTextInput", "nativeTextReplacement")
    caps = control_capabilities("windows", node, features)
    assert (caps["replaceText"] == "available") is direct
    node["values"]["Text.SupportedTextSelection"] = "None"
    caps = control_capabilities("windows", node, features)
    assert (caps["typeText"] == "available") is direct
    assert caps["replaceText"] != "available"


def test_disabled_hint_leaves_directed_input_unknown_and_keeps_the_native_fact():
    node = {
        "values": {"ControlType": "ControlType.Button", "IsEnabled": False},
        "fieldStatus": {},
        "actions": {"state": "partial", "items": [{"name": "Invoke.Invoke"}] * 2},
    }
    features = ("nativeActionIntents",)
    assert set(control_capabilities("windows", node, features).values()) == {"unknown"}
    assert node["values"]["IsEnabled"] is False
    assert control_capabilities("windows", node, features, scope_kind="applicationContent")["click"] == "unavailable"
    node["values"]["IsEnabled"] = True
    assert control_capabilities("windows", node, features)["click"] == "available"


@pytest.mark.parametrize("field", ["Value.IsReadOnly", "Text.IsReadOnly"])
def test_readonly_hint_limits_native_editing_but_does_not_hide_directed_typing(field):
    node = {
        "values": {"ControlType": "ControlType.Edit", field: True},
        "fieldStatus": {},
        "actions": {"state": "complete", "items": []},
    }
    assert control_capabilities("windows", node, ())["typeText"] == "unavailable"
    caps = control_capabilities("windows", node, ("nativeTextInput",))
    assert caps["typeText"] == caps["replaceText"] == "unknown"
    assert node["values"][field] is True


def port_for(*, platform="windows", capability=True, dispatch_echo=True):
    async def request(method, parameters, options):
        assert method == "begin"
        decode_begin(parameters)
        reply = {"operation": "op", "target": parameters["target"], "remainingMs": 1000}
        if "dispatchEvidence" in parameters and dispatch_echo:
            reply["dispatchEvidence"] = parameters["dispatchEvidence"]
        return decode_execution_result(method, reply)

    return ConnectionPort(
        SimpleNamespace(
            protocol_version=6,
            platform=platform,
            capabilities={"nativeDispatchEvidenceV1"} if capability else set(),
            session_identity=(1, "session"),
            request=AsyncMock(side_effect=request),
        ),
        HostPolicy(),
    )


@pytest.mark.anyio
@pytest.mark.parametrize("platform,advertise,echo", [
    ("windows", True, True), ("windows", True, False), ("windows", False, True), ("macos", True, True),
])
async def test_dispatch_evidence_depends_only_on_its_advertisement(platform, advertise, echo):
    port = port_for(platform=platform, capability=advertise, dispatch_echo=echo)
    if not echo:
        with pytest.raises(ValueError, match="dispatch evidence"):
            await port.begin(Intent("key", {"key": "Tab"}), APP, 1000)
        assert port.calls.retired
        return
    await port.begin(Intent("key", {"key": "Tab"}), APP, 1000)
    request = port.connection.request.await_args.args[1]
    assert request.get("dispatchEvidence") == ("v1" if advertise else None)


def test_global_system_input_keeps_failed_prefix_and_cleanup_separate():
    from computer_use.interaction.global_input import primitive_impact

    wire = reply()
    del wire["inputProgress"]
    wire["target"] = {"session": "test", "global": True}
    wire["impact"] = {
        "coverage": "partial",
        "effects": [],
        "foregroundChanged": "unknown",
        "clipboardRestoration": "notUsed",
        "systemInput": [
            {
                "stage": "input",
                "entered": 2,
                "returned": 1,
                "offered": 8,
                "accepted": 4,
                "uncertain": True,
                "lastError": None,
            },
            {
                "stage": "cleanup",
                "entered": 1,
                "returned": 1,
                "offered": 1,
                "accepted": 0,
                "uncertain": False,
                "lastError": 5,
            },
        ],
    }
    result = decode_step_result(decode_execution_result("execute", wire), platform="windows")
    port = SimpleNamespace(policy=HostPolicy(), platform="windows")
    evidence = primitive_impact(port, Intent("key", global_input=True), result, entered=True)
    decision, = evidence["decisions"]
    assert decision["address"] == "desktop" and decision["route"] == "global_input"
    assert decision["dispatch"] == result.dispatch.value and decision["cleanup"] == result.cleanup.value
    main, release = evidence["attempts"][0]["actual"]["system_input"]
    assert main["accepted"] == 4 and main["uncertain"] and not main["last_error"]
    assert release["accepted"] == 0 and release["last_error"] == 5
    error = ComputerUseError(
        {"code": "execution_unknown", "target": "desktop", "detail": "lost response", "effect": "partial"}
    )
    error.impact = evidence
    for text in (str(error), failure_text(error)):
        assert "SendInput" in text and "4/8" in text and "0/1" in text and "Windows error 5" in text
        assert "unknown" in text.lower()
    wire["impact"]["systemInput"][0]["returned"] = 3
    with pytest.raises(ValueError):
        decode_step_result(decode_execution_result("execute", wire), platform="windows")


@pytest.mark.parametrize("entered", [True, False])
def test_held_drag_decisions_preserve_authority_and_zero_submission(entered):
    from computer_use.interaction.global_input import primitive_impact

    port = SimpleNamespace(platform="windows", policy=HostPolicy())
    error = ComputerUseError({"code": "input_unavailable", "target": "window", "detail": "no point", "effect": "none"})
    step = StepResult(APP, Dispatch.NOT_DISPATCHED, "no point", error_code=error.code) if entered else None
    impact = primitive_impact(port, Intent("drag_begin"), step, error, entered=entered)
    assert len(impact["attempts"]) == int(entered)
    decision, = impact["decisions"]
    assert decision["stage"] == ("execution" if entered else "binding")
    assert decision["route"] == "app_drag" and decision["address"] == "window"
    assert decision["dispatch"] == "notDispatched" and decision["error"] == error.code


def test_clipboard_progress_is_independent_of_consumption_and_never_contains_payload():
    from computer_use.interaction.write.impact import actual_impact

    wire = reply()
    wire["impact"] = {
        "coverage": "partial", "effects": [], "foregroundChanged": "no", "clipboardRestoration": "ownershipLost",
        "clipboardProgress": [
            {"phase": "publish", "status": "published", "timeMs": 6.5, "sequence": 241},
            {"phase": "reader", "status": "unknown", "timeMs": 156, "sequence": 241},
            {"phase": "consumer", "status": "unknown", "timeMs": 186, "sequence": None},
            {"phase": "restore", "status": "ownershipLost", "timeMs": 211, "sequence": 245},
        ],
    }
    result = decode_step_result(decode_execution_result("execute", wire), platform="windows")
    impact = actual_impact(result.impact)
    phases = impact["clipboard_progress"]
    assert [p["phase"] for p in phases] == ["publish", "reader", "consumer", "restore"]
    assert phases[0]["time_ms"] == 6.5 and phases[2]["sequence"] is None
    assert phases[-1]["status"] == impact["clipboard_restoration"] == "ownershipLost"
    wire["impact"]["clipboardProgress"][0]["text"] = "payload"
    with pytest.raises(ValueError):
        decode_execution_result("execute", wire)


def test_revocation_evidence_preserves_order_and_skips_unavailable_values():
    from computer_use.interaction.write.impact import actual_impact

    wire = reply()
    sample = {
        "stage": "start", "timeMs": 0.125, "foreground": "unknown", "activations": None, "focusKnown": False,
        "source": "desktop", "activityKnown": False,
    }
    wire["impact"] = {
        "coverage": "partial", "effects": [], "foregroundChanged": "yes", "clipboardRestoration": "notUsed",
        "observations": [sample, {**sample, "stage": "after", "timeMs": 1, "foreground": "target", "activations": 3}],
        "revocationReason": "pointerDownOnTarget",
    }
    step = decode_step_result(decode_execution_result("execute", wire), platform="windows")
    actual = actual_impact(step.impact)
    assert actual["revocation_reason"] == "pointerDownOnTarget"
    first, last = actual["observations"]
    assert first["activations"] is None and first["focus_known"] is False
    assert first["time_ms"] < last["time_ms"] and last["foreground"] == "target"
    assert step.input_progress.accepted_at_least == 1


@pytest.mark.anyio
@pytest.mark.parametrize("target", [APP, ELEMENT, GLOBAL])
@pytest.mark.parametrize("platform,capability", [("windows", True), ("windows", False), ("macos", True)])
async def test_directed_input_needs_no_platform_switch(target, platform, capability):
    port = port_for(platform=platform, capability=capability)
    await port.begin(Intent("key", {"key": "shift+Left"}, global_input=target == GLOBAL), target, 1000)
    request = port.connection.request.await_args.args[1]
    assert "virtualInput" not in request
    assert request.get("dispatchEvidence") == ("v1" if capability else None)


@pytest.mark.anyio
@pytest.mark.parametrize("kind", ["click", "scroll", "drag", "drag_begin", "drag_end", "paste", "openMenu", "focus"])
@pytest.mark.parametrize("available", [True, False])
@pytest.mark.parametrize("target", [APP, ELEMENT])
async def test_window_input_observes_capture_only_after_desktop_contract_agreement(kind, available, target):
    port = port_for(capability=available)
    await port.begin(Intent(kind, {}), target, 1000)
    request = port.connection.request.await_args.args[1]
    assert "virtualInput" not in request
    evidence = {"impact": {"desktopChanges": {"capture": "no"}}}
    if available:
        port._check_capture("op", evidence)
    else:
        with pytest.raises(ValueError, match="capture"):
            port._check_capture("op", evidence)


@pytest.mark.anyio
async def test_popup_reads_keep_pending_click_until_foreground_return():
    from contextlib import nullcontext

    from computer_use.native.foreground_return import foreground_return_scope

    port = port_for()
    port.connection.capabilities.add("nativePostwriteForegroundReturn")
    port.connection.retain_session = lambda _: nullcontext()
    tokens = iter(["click", *(f"read{i}" for i in range(10))])

    async def request(method, params, options):
        if method == "begin":
            return {"operation": next(tokens), "target": params["target"],
                    "dispatchEvidence": params.get("dispatchEvidence")}
        if method == "finish":
            return {"cleanup": "complete", **({"foregroundPending": True} if params.get("afterObservation") else {})}
        assert method == "finishForegroundReturn" and params["operation"] == "click"
        changes = dict.fromkeys(("keyboardFocus", "cursor", "clipboard", "inputActivity", "globalInput", "capture"), "no")
        return {
            "impact": {
                "coverage": "complete", "effects": [], "foregroundChanged": "no", "clipboardRestoration": "notUsed",
                "desktopChanges": {**changes, "targetOrder": "yes"},
            },
            "cleanup": "complete", "preparation": [],
        }

    port.connection.request = request
    with foreground_return_scope(port) as owner:
        click = await port.begin(Intent("click", {"button": "right"}), APP, 2000)
        await port.finish(click.token)
        assert owner.separate_cleanup
        for _ in range(10):
            read = await port.begin_read(APP, 2000)
            await port.finish(read.token)
        assert (await owner.finish()).impact.desktop_changes["capture"] == "no"
    assert not port.calls.retired and not port._operations


@pytest.mark.anyio
@pytest.mark.parametrize("target", [GLOBAL, Binding("session", None, None, None, capture="desktop")])
async def test_desktop_click_keeps_global_semantics_with_directed_driver(target):
    port = port_for()
    await port.begin(Intent("click", {"x": 4, "y": 8}, global_input=True), target, 1000)
    assert "virtualInput" not in port.connection.request.await_args.args[1]


def test_never_attach_virtual_input_to_global_or_read():
    with pytest.raises(ValueError):
        decode_begin(
            {
                "mode": "read",
                "target": encode_target(APP),
                "intent": {"kind": "read", "parameters": {}},
                "virtualInput": "v1",
            }
        )
    with pytest.raises(ValueError):
        decode_begin(
            {
                "mode": "write",
                "target": encode_target(GLOBAL),
                "intent": {"kind": "key", "parameters": {"key": "a"}, "globalInput": True},
                "virtualInput": "v1",
            }
        )


@pytest.mark.parametrize("source", ["nativeEditor", "nativeWindow"])
def test_native_editor_proof_identifies_only_the_original_control(source):
    payload = input_context(encode_target(ELEMENT), 1)
    payload.update(nativeRole="Pane", primitives=[])
    proof = {"state": "confirmed", "ancestors": [], "source": source, "node": ELEMENT.node}
    payload["input"]["currentReceiver"] = proof
    result = decode_execution_result("inspect", payload)
    current = decode_context(result["input"]).current_receiver
    assert current.source == source and current.node == ELEMENT.node
    assert result["nativeRole"] == "Pane" and not result["primitives"]
    for invalid in (
        {"state": "absent", "node": None},
        {"node": "another"},
        {"node": "descendant", "ancestors": [ELEMENT.node]},
    ):
        payload["input"]["currentReceiver"] = {**proof, **invalid}
        with pytest.raises(ValueError, match="original receiver scope"):
            decode_execution_result("inspect", payload)


def reply(dispatch="partial", **progress):
    return {
        "target": encode_target(TARGET),
        "dispatch": dispatch,
        "detail": "original editor",
        "preparation": [],
        "confirmation": "unavailable",
        "cleanup": "complete",
        "errorCode": None if dispatch == "dispatched" else "input_unavailable",
        "retryReason": None,
        "context": None,
        "inputProgress": {
            "unit": "utf16",
            "planned": 3,
            "acceptedAtLeast": 1,
            "confirmedAtLeast": 0,
            "moreMayHaveRun": False,
            "held": [],
            "stopReason": "userTakeover",
            **progress,
        },
    }


@pytest.mark.anyio
@pytest.mark.parametrize("first", [None, "virtualRuntime"])
async def test_different_mechanisms_do_not_share_pre_dispatch_failure_or_reset_on_refresh(first):
    legacy = replace(KEYS, global_input=Knowledge.NO, preparation_options=())
    independent = replace(legacy, id="a", mechanism_family="virtualRuntime")
    one, two = (independent, legacy) if first else (legacy, independent)
    port = RecordingPort(
        [observed(one, platform="windows"), observed(replace(one, id="renewed"), two, platform="windows")],
        [
            StepResult(
                TARGET,
                Dispatch.NOT_DISPATCHED,
                "control refused",
                error_code="input_unavailable",
                retry_reason="routeUnavailable",
            ),
            StepResult(TARGET, Dispatch.DISPATCHED, "command sent"),
        ],
    )
    result = action_result(await Engine(port).execute(Intent("key", {"key": "ctrl+a"}), TARGET))
    assert [c.primitive for c in port.commands] == [one, two]
    assert [a.get("mechanism_family") for a in result.impact["attempts"]] == [
        one.mechanism_family,
        two.mechanism_family,
    ]


@pytest.mark.anyio
@pytest.mark.parametrize(
    "dispatch,reason", [("partial", "userTakeover"), ("partial", "observation"), ("unknown", "transport")]
)
async def test_accepted_prefix_survives_unknown_tail_and_cannot_replay(dispatch, reason):
    more = dispatch == "unknown"
    wire = reply(dispatch, moreMayHaveRun=more, stopReason=reason)
    if reason == "observation":
        wire["errorCode"] = "execution_unknown"
    response = decode_execution_result("execute", wire)
    step = decode_step_result(response, platform="windows")
    port = RecordingPort([observed(replace(KEYS, global_input=Knowledge.NO), platform="windows")], [step])
    with pytest.raises(ComputerUseError) as exc:
        await Engine(port).execute(Intent("insert", {"text": "A😀"}), TARGET)
    assert len(port.commands) == 1 and exc.value.effect == "partial"
    evidence = exc.value.impact["attempts"][0]["input_progress"]
    assert evidence["stop_reason"] == reason
    assert evidence["more_may_have_run"] is more
    assert evidence["accepted_at_least"] == 1 and evidence["confirmed_at_least"] == 0
    assert "1/3" in str(exc.value) and "A😀" not in str(exc.value)
    assert "1/3" in failure_text(exc.value) and "A😀" not in failure_text(exc.value)
    assert ("More input may have run" in failure_text(exc.value)) == more
    attempt = failure_evidence(exc.value)["impact"]["attempts"][0]
    assert attempt["input_progress"]["stop_reason"] == reason
    assert attempt["input_progress"]["accepted_at_least"] == 1 and attempt["input_progress"]["held"] == []


@pytest.mark.anyio
@pytest.mark.parametrize("platform", ["windows", "macos", "linux"])
async def test_public_key_receipt_has_transport_and_decisions_on_every_platform(platform):
    from computer_use.interaction.global_input import primitive_impact

    step = StepResult(TARGET, Dispatch.DISPATCHED, "Tab")
    port = RecordingPort([observed(replace(KEYS, global_input=Knowledge.NO), platform=platform)], [step])
    port.platform = platform
    receipt = await Engine(port).execute(Intent("key", {"key": "Tab"}), TARGET)
    direct = primitive_impact(port, Intent("key", {"key": "Tab"}, global_input=True), step, entered=True)
    for raw in (receipt, {**receipt, "impact": direct}):
        result = action_result(raw)
        assert dict(result.impact.attempts[0].transport) == {}
        if raw is receipt or platform == "windows":
            assert result.impact.decisions[-1].dispatch == "dispatched"
        else:
            assert result.impact.decisions == ()


@pytest.mark.anyio
@pytest.mark.parametrize("cleanup", ["complete", "unknown", "failed"])
async def test_lost_key_up_retains_cleanup_and_key_evidence_in_mcp(cleanup):
    held = [] if cleanup == "complete" else ["key"]
    raw = reply("unknown", unit="keyEvent", planned=2, moreMayHaveRun=True, stopReason="transport", held=held)
    raw.update(cleanup=cleanup, errorCode="execution_unknown")
    step = decode_step_result(decode_execution_result("execute", raw), platform="windows")
    port = RecordingPort([observed(replace(KEYS, global_input=Knowledge.NO), platform="windows")], [step])
    with pytest.raises(ComputerUseError) as exc:
        await Engine(port).execute(Intent("key", {"key": "Tab"}), TARGET)
    assert len(port.commands) == 1
    evidence = failure_evidence(exc.value)
    assert exc.value.effect == evidence["effect"] == "partial"
    attempt = evidence["impact"]["attempts"][0]
    assert attempt["cleanup"] == cleanup and attempt["dispatch"] == "unknown"
    assert attempt["input_progress"]["accepted_at_least"] == 1
    assert attempt["input_progress"]["more_may_have_run"]
    assert attempt["input_progress"]["held"] == held
    text = failure_text(exc.value)
    assert "1/2 keyEvent" in text and "More input may have run" in text
    if cleanup != "complete":
        assert f"Input cleanup: {cleanup}." in text


@pytest.mark.parametrize(
    "invalid",
    [
        {"acceptedAtLeast": 4},
        {"confirmedAtLeast": 2},
        {"acceptedAtLeast": 0},
        {"dispatch": "notDispatched"},
        {"dispatch": "dispatched"},
        {"moreMayHaveRun": True},
        {"stopReason": None},
        {"held": ["key"]},
        {"unit": "bogus"},
    ],
)
def test_inconsistent_progress_is_rejected(invalid):
    with pytest.raises(ValueError):
        decode_execution_result("execute", reply(**invalid))


@pytest.mark.anyio
async def test_local_restore_does_not_dispatch_tab_and_renews_exact_receiver_before_key():
    restore = replace(
        KEYS,
        readiness=Knowledge.NO,
        pending=("receiver",),
        global_input=Knowledge.NO,
        preparation_options=("background",),
        mechanism_family="virtualRuntime",
    )
    ready = replace(restore, id="ready", readiness=Knowledge.YES, pending=(), preparation_options=())
    port = RecordingPort(
        [observed(restore, platform="windows"), observed(ready, platform="windows")],
        [
            StepResult(TARGET, Dispatch.NOT_DISPATCHED, "restored", preparation=("local keyboard receiver",)),
            StepResult(TARGET, Dispatch.DISPATCHED, "Tab"),
        ],
    )
    result = action_result(await Engine(port).execute(Intent("key", {"key": "Tab"}), TARGET))
    assert [(c.prepare, c.foreground) for c in port.commands] == [(True, False), (False, False)]
    assert [a["dispatch"] for a in result.impact["attempts"]] == ["notDispatched", "dispatched"]


def test_virtual_input_never_offers_preparation_in_the_foreground():
    with pytest.raises(ValueError, match="addressed keyboard"):
        replace(KEYS, global_input=Knowledge.NO, preparation_options=("foreground",), mechanism_family="virtualRuntime")
    with pytest.raises(ValueError, match="addressed keyboard"):
        replace(KEYS, global_input=Knowledge.YES, preparation_options=(), mechanism_family="virtualRuntime")


@pytest.mark.anyio
async def test_success_progress_reaches_structured_receipts_without_claiming_verified_text():
    wire = reply("dispatched", acceptedAtLeast=3, stopReason=None)
    step = decode_step_result(decode_execution_result("execute", wire), platform="windows")
    port = RecordingPort([observed(replace(KEYS, global_input=Knowledge.NO), platform="windows")], [step])
    raw = await Engine(port).execute(Intent("insert", {"text": "A😀"}), TARGET)
    result = action_result(raw)
    assert result.status == "dispatched" and result.impact.attempts[0].input_progress.accepted_at_least == 3
    assert result.impact.attempts[0].input_progress.confirmed_at_least == 0
    with pytest.raises(AttributeError):
        result.impact.attempts[0].input_progress.planned = 0
    evidence = receipt_evidence(raw)
    assert evidence["impact"]["attempts"][0]["input_progress"]["accepted_at_least"] == 3
    assert "A😀" not in str(evidence)


@pytest.mark.anyio
@pytest.mark.parametrize(
    "kind,text,unit,events,valid",
    [
        ("replace", "", "key_sequence", 2, True),
        ("replace", "", "key_sequence", 1, True),
        ("replace", "", "native_text_edit", 2, False),
        ("replace", "xx", "key_sequence", 2, False),
        ("insert", "", "key_sequence", 2, False),
    ],
)
async def test_empty_replacement_leaves_the_key_event_count_to_the_driver(kind, text, unit, events, valid):
    from computer_use.native.contracts import Channel, UnitCommand

    port = port_for()
    intent = Intent(kind, {"text": text})
    await port.begin(intent, TARGET, 1000)
    channel = Channel.KEYBOARD if unit == "key_sequence" else Channel.OBJECT
    command = UnitCommand(replace(KEYS, unit=unit, channel=channel), TARGET, intent)
    result = reply("dispatched", unit="keyEvent", planned=events, acceptedAtLeast=events, stopReason=None)
    if valid:
        port._check_progress("op", command, result)
        assert not port.calls.retired
    else:
        with pytest.raises(ValueError, match="progress"):
            port._check_progress("op", command, result)
        assert port.calls.retired


@pytest.mark.anyio
@pytest.mark.parametrize(
    "negotiated,unit,size,prepare,accepted",
    [
        (True, "native_text_edit", 3, False, True),
        (True, "key_sequence", 3, False, True),
        (True, "native_text_edit", 2, False, False),
        (False, "key_sequence", 3, False, False),
        (True, "native_value_replace", 3, False, False),
        (True, "key_sequence", 3, True, False),
    ],
)
async def test_progress_requires_negotiated_matching_unit_and_utf16_length(negotiated, unit, size, prepare, accepted):
    from computer_use.native.contracts import Channel, UnitCommand

    port = port_for(capability=negotiated)
    intent = Intent("insert", {"text": "A😀"})
    await port.begin(intent, APP, 1000)
    channel = Channel.KEYBOARD if unit == "key_sequence" else Channel.OBJECT
    command = UnitCommand(replace(KEYS, unit=unit, channel=channel), APP, intent, prepare=prepare)
    response = reply("dispatched", planned=size, acceptedAtLeast=size, stopReason=None)
    if accepted:
        port._check_progress("op", command, response)
        assert not port.calls.retired
    else:
        with pytest.raises(ValueError, match="progress"):
            port._check_progress("op", command, response)
        assert port.calls.retired


@pytest.mark.anyio
@pytest.mark.parametrize("capability", [True, False])
@pytest.mark.parametrize(("field", "decoded"), [("capture", "capture"), ("cursorClip", "cursor_clip")])
async def test_foreground_capture_changes_require_agreement_and_survive_decode(capability, field, decoded):
    port = port_for(capability=capability)
    await port.begin(Intent("insert", {"text": "A😀"}), APP, 1000)
    wire = reply("dispatched", acceptedAtLeast=3, stopReason=None)
    wire.pop("inputProgress")
    wire["impact"] = {
        "coverage": "complete",
        "foregroundChanged": "no",
        "effects": [],
        "clipboardRestoration": "notUsed",
        "desktopChanges": {
            "keyboardFocus": "no",
            "cursor": "no",
            "targetOrder": "no",
            "clipboard": "no",
            "inputActivity": "yes",
            "globalInput": "no",
            field: "unknown",
        },
    }
    response = decode_execution_result("execute", wire)
    if capability:
        port._check_capture("op", response)
        desktop = decode_step_result(response, platform="windows").impact.desktop_changes
        assert desktop[decoded] == "unknown" and desktop["cursor"] == "no"
    else:
        with pytest.raises(ValueError, match="capture"):
            port._check_capture("op", response)
        assert port.calls.retired


@pytest.mark.anyio
async def test_atomic_edit_cannot_claim_an_acknowledged_substring():
    from computer_use.native.contracts import Channel, UnitCommand

    port = port_for()
    intent = Intent("insert", {"text": "A😀"})
    await port.begin(intent, APP, 1000)
    step = UnitCommand(replace(KEYS, unit="native_text_edit", channel=Channel.OBJECT), APP, intent)
    with pytest.raises(ValueError, match="progress"):
        port._check_progress("op", step, reply("partial", acceptedAtLeast=1))


def interrupted_input(reply_kind):
    import asyncio

    from regression.background.test_background_read_transport import ReplyConnection

    class Interrupted(ReplyConnection):
        def __init__(self):
            super().__init__(None, platform="windows")
            self._hello["capabilities"] += ("nativeBoundContracts", "nativeTextInput")
            if reply_kind != "legacy":
                self._hello["capabilities"] += ("nativeDispatchEvidenceV1",)
            self.methods = []
            self.signal = asyncio.Event()

        def _write(self, frame):
            method = frame["method"]
            self.methods.append(method)
            if method == "begin":
                result = {"operation": "operation", "target": frame["params"]["target"], "remainingMs": 1000}
                if reply_kind != "legacy":
                    result["dispatchEvidence"] = "v1"
            elif method == "finish":
                result = {"cleanup": "unknown" if reply_kind == "finish_lost" else "complete"}
                if frame["params"].get("afterObservation") and result["cleanup"] == "complete":
                    result["foregroundPending"] = True
            else:
                assert method == "execute" and self.methods == ["begin", "execute"]
                self.current = frame
                self.signal.set()
                return
            self.payload = {"result": result}
            super()._write(frame)

        def answer(self):
            result = reply(stopReason="cancelled")
            result["errorCode"] = "cancelled"
            if reply_kind == "completed":
                result = reply("dispatched", acceptedAtLeast=3, stopReason=None)
            if reply_kind == "prepare":
                result = reply("notDispatched")
                result.pop("inputProgress")
                result.update(preparation=["local keyboard receiver"], errorCode=None, confirmation="confirmed")
            if reply_kind == "wrong_target":
                result["target"] = encode_target(ELEMENT)
            if reply_kind == "malformed":
                result["inputProgress"]["planned"] = 7
            self.payload = {"result": result}
            super()._write(self.current)

        def _cancel_pending(self, pending):
            if pending["cancelSent"]:
                return
            pending["cancelSent"] = True
            self.methods.append("cancel")
            if self._pending is pending and reply_kind not in ("lost", "legacy", "repeat"):
                asyncio.get_running_loop().call_later(0.002 if reply_kind == "late" else 0, self.answer)

    conn = Interrupted()
    wire = ConnectionPort(conn, HostPolicy())
    keys = replace(KEYS, global_input=Knowledge.NO)
    if reply_kind == "prepare":
        keys = replace(
            keys,
            readiness=Knowledge.NO,
            pending=("receiver",),
            preparation_options=("background",),
            mechanism_family="virtualRuntime",
        )
    port = RecordingPort([observed(keys, platform="windows")], [])
    port.begin, port.execute, port.finish = wire.begin, wire.execute, wire.finish
    return conn, port


def test_cancellation_and_retirement_share_the_first_cleanup_deadline(monkeypatch):
    from computer_use.native import connection as native

    now = 100
    monkeypatch.setattr(native, "_now", lambda: now)
    monkeypatch.setattr(native, "requestCleanupGraceMs", 750)
    pending = {"startedAt": 0}
    assert native.Connection._cleanup_seconds(pending, 5000) == 0.75
    now += 700
    assert native.Connection._cleanup_seconds(pending, 5000) == 0.05
    now += 80
    assert native.Connection._cleanup_seconds(pending, 5000) == 0
    assert native.Connection._cleanup_seconds({"startedAt": 0}, 100) == 0


@pytest.mark.anyio
@pytest.mark.parametrize("cut", ["exit", "expiry", "cancel", "cancel_then_exit", "simultaneous"])
async def test_disconnected_input_settles_the_original_driver_within_the_cleanup_allowance(monkeypatch, cut):
    import asyncio

    from computer_use.native import connection as native

    conn, port = interrupted_input("lost")
    retiring, release = asyncio.Event(), asyncio.Event()

    async def wait():
        retiring.set()
        await release.wait()
        child.returncode = 0
        return 0

    child = SimpleNamespace(stdin=SimpleNamespace(close=lambda: None), returncode=None, wait=wait)
    conn._child, conn._child_uses_eof = child, True
    monkeypatch.setattr(native, "requestCleanupGraceMs", 5 if cut == "expiry" else 750)
    call = asyncio.create_task(Engine(port).execute(Intent("insert", {"text": "A😀"}), TARGET))
    await asyncio.wait_for(conn.signal.wait(), 2)
    if cut in ("cancel_then_exit", "simultaneous"):
        call.cancel("host stop")
        if cut == "cancel_then_exit":
            await asyncio.sleep(0)
            assert conn.methods[-1] == "cancel"
    conn.close(RuntimeError("input channel lost"))
    try:
        await asyncio.wait_for(retiring.wait(), 1)
        if cut == "cancel":
            call.cancel()
        wait_for_exit = cut != "expiry"
        done, _ = await asyncio.wait((call,), timeout=0.02 if wait_for_exit else 0.3)
    finally:
        release.set()
        await conn.wait_closed()
    cancelled = cut in ("cancel", "cancel_then_exit", "simultaneous")
    with pytest.raises(asyncio.CancelledError if cancelled else ComputerUseError) as stopped:
        await call
    assert bool(done) != wait_for_exit
    if cancelled:
        assert stopped.value.input_failure.effect == "possible"
    else:
        assert stopped.value.code == "execution_unknown" and stopped.value.effect == "possible"
    assert port.calls.retired and conn.methods == ["begin", "execute", "cancel"]
    (attempt,) = stopped.value.impact["attempts"]
    assert attempt.dispatch == "unknown" and attempt.input_progress is None


@pytest.mark.anyio
async def test_disconnect_during_cancel_is_consumed_by_the_owning_input():
    """The host has a receiver for this late error. Do not report it twice to the loop."""
    import asyncio

    conn, port = interrupted_input("lost")
    loop = asyncio.get_running_loop()
    prior, leaked = loop.get_exception_handler(), []
    loop.set_exception_handler(lambda _, context: leaked.append(context))
    try:
        call = asyncio.create_task(Engine(port).execute(Intent("insert", {"text": "A😀"}), TARGET))
        await asyncio.wait_for(conn.signal.wait(), 2)
        call.cancel("host stop")
        await asyncio.sleep(0)
        assert conn.methods == ["begin", "execute", "cancel"]
        conn.close(RuntimeError("input channel lost"))
        with pytest.raises(asyncio.CancelledError) as stopped:
            await call
        await conn.wait_closed()
        await asyncio.sleep(0)
        assert stopped.value.input_failure.effect == "possible"
        assert not leaked
    finally:
        loop.set_exception_handler(prior)


@pytest.mark.anyio
@pytest.mark.parametrize("cancel", [False, True])
async def test_cancelled_addressed_input_closes_without_deferring_to_a_cancelled_read(cancel):
    import asyncio

    from computer_use.interaction.write.request.foreground_return import complete_return
    from computer_use.native.foreground_return import foreground_return_scope
    from computer_use.session.operations import operation_budget

    conn, port = interrupted_input("late")
    conn._hello["capabilities"] += ("nativePostwriteForegroundReturn",)
    wire = port.finish.__self__
    intent = Intent("insert", {"text": "A😀"})
    if not cancel:
        with operation_budget(5000), foreground_return_scope(wire) as owner:
            opened = await wire.begin(intent, TARGET, 1000)
            await wire.finish(opened.token)
            assert owner.operation == opened.token
            assert conn.sent[-1]["params"]["afterObservation"] is True
        return

    async def interrupted_call():
        with operation_budget(5000), foreground_return_scope(wire) as owner:
            try:
                await Engine(port).execute(intent, TARGET)
            except asyncio.CancelledError as stopped:
                await complete_return(owner, None, stopped)
                raise

    task = asyncio.create_task(interrupted_call())
    await asyncio.wait_for(conn.signal.wait(), 2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError) as stopped:
        await task
    assert conn.methods == ["begin", "execute", "cancel", "finish"]
    assert getattr(stopped.value, "scope_cleanup", None) is None
    assert not wire.calls.retired and "afterObservation" not in conn.sent[-1]["params"]
    (attempt,) = stopped.value.impact["attempts"]
    assert attempt.input_progress.accepted_at_least == 1
    assert attempt.cleanup == "complete"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "kind,field,value",
    [("insert", "text", "A😀"), ("replace", "text", "B私"), ("key", "key", "shift+Left")],
    ids=["insert", "replace", "key"],
)
async def test_virtual_input_diagnostics_omit_payload_without_changing_the_request(monkeypatch, kind, field, value):
    from computer_use.native import connection as native

    events = []
    monkeypatch.setattr(native, "diagnostic", events.append)
    conn, port = interrupted_input("partial")
    conn._hello["capabilities"] += ("nativeKeyboardIntents",)
    await port.begin(Intent(kind, {field: value}), TARGET, 1000)
    (request,) = conn.sent
    assert request["params"]["intent"]["parameters"][field] == value
    (event,) = (e for e in events if e["kind"] == "command_start")
    assert "virtualInput" not in event["params"] and event["params"]["intent"]["kind"] == kind
    assert value not in str(events)


@pytest.mark.anyio
@pytest.mark.parametrize(
    "reply_kind",
    ["partial", "completed", "late", "lost", "wrong_target", "malformed", "legacy", "repeat", "finish_lost"],
)
async def test_cancelled_window_input_recovers_only_the_matching_terminal_receipt(monkeypatch, reply_kind):
    import asyncio

    from computer_use.native import connection as native

    monkeypatch.setattr(native, "requestCleanupGraceMs", 30 if reply_kind == "lost" else 500)
    conn, port = interrupted_input(reply_kind)
    operation = asyncio.create_task(Engine(port).execute(Intent("insert", {"text": "A😀"}), TARGET))
    await asyncio.sleep(0)
    if operation.done():
        await operation
    await asyncio.wait_for(conn.signal.wait(), 2)
    if reply_kind == "completed":
        conn.answer()
    operation.cancel("original host stop")
    if reply_kind == "repeat":
        await asyncio.sleep(0)
        operation.cancel("second stop")
    with pytest.raises(asyncio.CancelledError, match="original host stop") as stopped:
        await operation
    (attempt,) = stopped.value.impact["attempts"]
    assert conn.methods.count("execute") == 1 and conn.methods.count("cancel") <= 1
    assert port.inspections == 1 and not port.calls.busy
    if reply_kind in ("partial", "late", "completed", "finish_lost"):
        done = reply_kind == "completed"
        assert (attempt.dispatch, attempt.cleanup) == ("dispatched" if done else "partial", "complete")
        assert attempt.input_progress.accepted_at_least == (3 if done else 1)
        assert attempt.input_progress.stop_reason == (None if done else "cancelled")
        assert conn.methods[-1] == "finish" and port.calls.retired == (reply_kind == "finish_lost")
        if reply_kind == "finish_lost":
            assert stopped.value.scope_cleanup == "unknown"
    else:
        assert attempt.input_progress is None and attempt.dispatch == "unknown"
        assert port.calls.retired


@pytest.mark.anyio
@pytest.mark.parametrize("reply_kind", ["late", "finish_lost", "prepare", "lost"])
async def test_mcp_host_stop_reports_cancelled_input_once(monkeypatch, reply_kind):
    import asyncio

    from computer_use import Computer
    from computer_use.client.execution import ExecutionCancellation
    from computer_use.native import connection as native
    from computer_use_mcp import runtime

    if reply_kind == "lost":
        monkeypatch.setattr(native, "requestCleanupGraceMs", 30)
    monkeypatch.setattr(runtime, "require_image_delivery", lambda: None)
    for name in (
        "set_execution_guard",
        "set_diagnostic_handler",
        "set_text_page_handler",
        "set_observation_handler",
        "set_action_handler",
        "set_drag_result_handler",
    ):
        monkeypatch.setattr(runtime, name, lambda _handler: None)
    cancellation = ExecutionCancellation()
    conn, port = interrupted_input(reply_kind)

    def factory():
        computer = Computer()
        computer.interruptible = lambda: computer._executor.run(
            lambda: Engine(port).execute(Intent("insert", {"text": "A😀"}), TARGET)
        )
        return computer

    host = runtime.Runtime(lambda _message: None, computer_factory=factory)
    try:
        message = {"code": "computer.interruptible()", "executionId": "stop-text"}
        execution = asyncio.create_task(host.execute(message, cancellation=cancellation))
        await asyncio.wait_for(conn.signal.wait(), 2)
        cancellation.cancel()
        result = await asyncio.wait_for(execution, 3)
        later = await host.execute({"code": "pass", "executionId": "fresh-call"})
    finally:
        await host.close()
    assert conn.methods == ["begin", "execute", "cancel"] + ([] if reply_kind == "lost" else ["finish"])
    meta = result["_meta"]["computer-use"]
    assert result["isError"] and not meta["receipts"]
    failure = meta["failure"]
    assert failure["code"] == "cancelled"
    assert failure.get("scope_cleanup") == ("unknown" if reply_kind in ("finish_lost", "lost") else None)
    (attempt,) = failure["impact"]["attempts"]
    if reply_kind in ("prepare", "lost"):
        assert failure["effect"] == "possible" and attempt["input_progress"] is None
        assert attempt["dispatch"] == ("notDispatched" if reply_kind == "prepare" else "unknown")
        if reply_kind == "prepare":
            assert attempt["preparation_only"] and attempt["preparation"] == ["local keyboard receiver"]
            assert conn.current["params"]["command"]["kind"] == "prepare_receiver"
        assert "1/3" not in str(result["content"])
    else:
        assert failure["effect"] == "partial" and attempt["input_progress"]["accepted_at_least"] == 1
        assert str(result["content"]).count("1/3") == 1
    assert "A😀" not in str(result)
    assert "failure" not in later["_meta"]["computer-use"] and "1/3" not in str(later)
