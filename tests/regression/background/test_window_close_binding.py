# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.errors import WINDOW_CLOSE_CONTROL_REPLACED, ComputerUseError
from computer_use.identity import freeze_result
from computer_use.interaction.requests import ExecuteAction
from computer_use.interaction.write import progress
from computer_use.interaction.write.request.model import ActionPlan
from computer_use.interaction.write.request.passes import resolve_window_close
from computer_use.interaction.write.request.pipeline import ExecuteNativeWrite
from computer_use.native.contracts import Binding, Dispatch, Intent
from computer_use.protocol.session import failure_error


@pytest.mark.parametrize(
    ("capabilities", "parameters"),
    [
        (
            {"nativeWindowCloseBinding", "nativeWindowCloseRecovery"},
            {"windowCloseControl": True, "windowCloseControlRecovery": True},
        ),
        ({"nativeWindowCloseBinding"}, {"windowCloseControl": True}),
        (set(), {}),
    ],
)
def test_window_close_carries_the_original_close_binding_to_capable_drivers(monkeypatch, capabilities, parameters):
    root = Binding("session", "instance", "window", "surface", "source")
    instance = SimpleNamespace(
        directory={"session": root.session},
        evidence={},
        members={
            "window": {
                "instance": root.instance,
                "window": root.root_window,
                "surface": root.surface,
                "node": root.node,
            }
        },
    )
    owner = SimpleNamespace(_instance=instance)
    monkeypatch.setattr(resolve_window_close, "refresh", AsyncMock())
    monkeypatch.setattr(resolve_window_close, "require_identity", lambda *_args, **_kwargs: None)

    @asynccontextmanager
    async def operation(target, _milliseconds):
        assert target == root
        yield SimpleNamespace(token="read", remaining=lambda: 700)

    relation = {
        "source": root.node,
        "state": "complete",
        "certainty": "confirmed",
        "property": "AXCloseButton",
        "targets": ["original-control"],
    }
    native = SimpleNamespace(
        platform="macos",
        capabilities=capabilities,
        calls=SimpleNamespace(open=operation),
        query_relation=AsyncMock(
            return_value={"session": root.session, "surface": root.surface, "platform": "macos", "relation": relation},
        ),
    )
    original = ExecuteAction(owner, Intent("closeWindow"), root)
    resolved = asyncio.run(
        resolve_window_close.create(controller=SimpleNamespace(port=native))(
            ActionPlan(original),
            None,
        )
    )
    native.query_relation.assert_awaited_once_with("read", root, "AXCloseButton", None, 1, 700)
    assert resolved.request is original
    assert resolved.target == Binding("session", "instance", "window", "surface", "original-control")
    assert resolved.mechanism == Intent("click", parameters)
    assert resolved.close_recovery_root == (root if "windowCloseControlRecovery" in parameters else None)


ROOT = Binding("session", "instance", "window", "surface", "window-root")
ORIGINAL = Binding("session", "instance", "window", "surface", "original-control")
CURRENT = Binding("session", "instance", "window", "surface", "current-control")


def replacement_failure(at="inspect", code=WINDOW_CLOSE_CONTROL_REPLACED):
    attempts = ()
    if at == "inspect":
        error = failure_error(
            at, {"code": code, "detail": "native detail", "effect": "none", "target": "original control"}
        )
    else:
        error = progress.failure(code, "original control", "native detail", Dispatch.NOT_DISPATCHED, ())
        attempts = (
            {
                "dispatch": "notDispatched",
                "cleanup": "complete",
                "preparation": (),
                "actual": {
                    "coverage": "complete",
                    "omitted_effects": 0,
                    "foreground_changed": "no",
                    "clipboard_restoration": "notUsed",
                    "effects": (),
                },
            },
        )
    error.impact = {"global_input_allowed": False, "attempts": attempts}
    return error


def recovery_run(error, *, control=CURRENT, outcome=None, retired=False):
    plan = ActionPlan(
        ExecuteAction(SimpleNamespace(), Intent("closeWindow"), ROOT),
        target=ORIGINAL,
        mechanism=Intent("click", {"windowCloseControl": True, "windowCloseControlRecovery": True}),
        close_recovery_root=ROOT,
    )

    @asynccontextmanager
    async def operation(target, _milliseconds):
        assert target == ROOT
        yield SimpleNamespace(token="read", remaining=lambda: 700)

    query = AsyncMock(
        return_value={
            "session": ROOT.session,
            "surface": ROOT.surface,
            "platform": "macos",
            "relation": {
                "source": ROOT.node,
                "state": "complete",
                "certainty": "confirmed",
                "property": "AXCloseButton",
                "targets": [control.node],
            },
        }
    )
    port = SimpleNamespace(query_relation=query, calls=SimpleNamespace(open=operation, retired=retired))
    engine = SimpleNamespace(pipeline=object(), execute=AsyncMock(side_effect=[error, outcome]))
    node = ExecuteNativeWrite(SimpleNamespace(port=port, engine=engine))
    return node._arun(plan, None), engine.execute, query


@pytest.mark.parametrize("at", ["inspect", "execute"])
def test_current_close_control_finishes_original_window_once(at):
    first = replacement_failure(at)
    first.impact["decisions"] = ({"stage": at},)
    pressed = {"dispatch": "dispatched", "preparation": (), "cleanup": "complete"}
    result = {"status": "performed", "impact": {"global_input_allowed": False, "attempts": (pressed,)}}
    result["impact"]["decisions"] = ({"stage": "execution", "attempt": 1},)
    run, dispatch, query = recovery_run(first, outcome=result)
    receipt = asyncio.run(run)
    assert receipt["intent"] == "closeWindow"
    assert receipt["impact"]["attempts"] == (*first.impact["attempts"], pressed)
    assert receipt["impact"]["decisions"] == (
        {"stage": at}, {"stage": "execution", "attempt": len(first.impact["attempts"]) + 1},
    )
    query.assert_awaited_once_with("read", ROOT, "AXCloseButton", None, 1, 700)
    assert [call.args[1] for call in dispatch.await_args_list] == [ORIGINAL, CURRENT]


def test_further_replacement_stops_with_both_effect_free_attempts():
    first, last = replacement_failure("execute"), replacement_failure("execute")
    last_impact = last.impact["attempts"]
    run, dispatch, query = recovery_run(first, outcome=last)
    with pytest.raises(ComputerUseError) as stopped:
        asyncio.run(run)
    assert stopped.value is last
    assert stopped.value.code == "stale_target"
    assert stopped.value.impact["attempts"] == (*first.impact["attempts"], *last_impact)
    assert dispatch.await_count == 2
    query.assert_awaited_once()


@pytest.mark.parametrize("during_query", [False, True])
def test_cancelled_close_refresh_keeps_all_known_attempts(during_query):
    first = replacement_failure("execute")
    cancelled = asyncio.CancelledError()
    pressed = {"dispatch": "dispatched", "preparation": (), "cleanup": "complete"}
    if not during_query:
        cancelled.impact = freeze_result({"global_input_allowed": False, "attempts": (pressed,)})
        cancelled.action_receipt = freeze_result({
            "status": "dispatched", "target": "replacement", "detail": "sent once", "impact": cancelled.impact,
        })
    run, dispatch, query = recovery_run(first, outcome=cancelled)
    if during_query:
        query.side_effect = cancelled
    with pytest.raises(asyncio.CancelledError) as stopped:
        asyncio.run(run)
    assert stopped.value is cancelled
    expected = first.impact["attempts"] if during_query else (*first.impact["attempts"], pressed)
    assert stopped.value.impact["attempts"] == expected
    if not during_query:
        assert stopped.value.action_receipt["impact"] == stopped.value.impact
        assert stopped.value.action_receipt["intent"] == "closeWindow"
    assert dispatch.await_count == (1 if during_query else 2)
    query.assert_awaited_once()


@pytest.mark.parametrize("blocker", ["stale", "unknown", "same", "partial", "prep", "retired", "unfinished"])
def test_close_keeps_the_first_failure_when_replacement_or_absence_of_prior_effect_is_unproven(blocker):
    code = {"stale": "stale_target", "unknown": "observation_incomplete"}.get(blocker, WINDOW_CLOSE_CONTROL_REPLACED)
    error = replacement_failure("execute", code)
    if blocker == "partial":
        error.effect = "partial"
    if blocker == "prep":
        error.impact["attempts"][0]["actual"]["effects"] = ({"stage": "preparation", "state": "invoked"},)
    if blocker == "unfinished":
        error.scope_cleanup = "unknown"
    run, dispatch, query = recovery_run(
        error, control=ORIGINAL if blocker == "same" else CURRENT, retired=blocker == "retired"
    )
    with pytest.raises(ComputerUseError) as stopped:
        asyncio.run(run)
    assert stopped.value is error
    dispatch.assert_awaited_once()
    assert query.await_count == (1 if blocker == "same" else 0)


@pytest.mark.parametrize(
    ("scenario", "failure_code"),
    [
        ("live-root", None),
        ("unsupported-driver", "observation_incomplete"),
        ("ax-only-root", "observation_incomplete"),
        ("missing-root-node", "observation_incomplete"),
        ("excluded", "observation_incomplete"),
        ("ended", "stale_target"),
        ("replacement", "stale_target"),
        ("native-modal", "blocked_by_modal"),
    ],
)
def test_public_macos_close_queries_retained_native_root_after_directory_omission(monkeypatch, scenario, failure_code):
    from computer_use import App, Computer
    from computer_use.interaction.query.instances.scope import adopt
    from computer_use.interaction.write.request.observation import WriteWithObservation
    from computer_use.native.scopes import RunningApplication
    from computer_use.native.transport import encode_target
    from computer_use.session.interfaces import Knowledge, WindowEvidence, WindowIdentity
    from computer_use.session.state import AppState

    original = {
        "window": ROOT.root_window, "surface": ROOT.surface, "instance": ROOT.instance,
        "nativeWindow": True, "kind": "window", "parent": None, "parentState": "none",
        "modal": None, "node": ROOT.node, "accessibility": True, "title": "Original document",
    }
    if scenario == "ax-only-root":
        original["nativeWindow"] = False
    if scenario == "missing-root-node":
        original["node"] = None
    sibling = {**original, "window": "sibling", "surface": "sibling-surface", "instance": "sibling-instance"}
    directory = {
        "session": ROOT.session, "application": "app", "platform": "macos",
        "surfaces": [original, sibling], "stopReasons": [],
        "observed": {"id": "initial", "startedAt": 1, "completedAt": 2},
        "provider": {"status": "notRequested"},
    }
    omitted = {**directory, "surfaces": [sibling], "stopReasons": ["AX window catalogue incomplete"]}
    if scenario == "ended":
        omitted["endedWindows"] = [original]
    if scenario == "replacement":
        omitted["surfaces"].append({**original, "surface": "replacement", "instance": "replacement-instance"})
    native_root, native_control = encode_target(ROOT), encode_target(ORIGINAL)
    family = "macos.axAction.windowCloseButton"
    closed = []
    calls = []

    async def request(method, params, _metadata):
        calls.append((method, params))
        if method == "begin":
            if params["target"] == native_control:
                assert params["intent"] == {"kind": "click", "parameters": {"windowCloseControl": True},
                                            "globalInput": False}
            return {"operation": "read" if params["target"] == native_root else "close",
                    "target": params["target"], "clickContract": params.get("clickContract")}
        if method == "finish":
            return {"cleanup": "complete"}
        if method == "inspect" and params["operation"] == "read":
            assert params["target"] == native_root
            assert params["query"] == {"kind": "relation", "property": "AXCloseButton", "cursor": None, "limit": 1}
            assert not closed
            details = {"relation": True, "certainty": "confirmed", "state": "complete", "offset": 0, "total": 1}
            return {
                "kind": "observation", "session": ROOT.session, "platform": "macos", "roots": [ROOT.node],
                "nodes": [
                    {"id": ROOT.node, "kind": "element", "nativeType": "AXUIElement", "source": "macos.ax",
                     "properties": [{
                         "key": ["macos.ax", "AXCloseButton"],
                         "value": {"nativeType": "AXUIElement", "data": {"ref": ORIGINAL.node}},
                         "read": {"complete": True, "details": [
                             [key, {"nativeType": "provider", "data": value}]
                             for key, value in details.items()
                         ]},
                     }]},
                    {"id": ORIGINAL.node, "kind": "element", "nativeType": "AXUIElement",
                     "source": "macos.ax", "properties": None},
                ],
                "read": {"intervalNs": [3, 4], "details": [
                    ["surface", {"nativeType": "CFString", "data": ROOT.surface}],
                    ["observation_id", {"nativeType": "CFString", "data": "close-relation"}],
                ]},
            }
        if method == "inspect":
            assert params["target"] == native_control
            return {
                "kind": "inputContext", "binding": native_control, "observed": "original-close-button",
                "targetLabel": "Close", "nativeRole": "AXButton", "actionsComplete": True,
                "identity": "yes", "withinScope": "yes", "enabled": "yes",
                "blockedBy": ["original-sheet"] if scenario == "native-modal" else [], "within": [],
                "input": {"foregroundSurface": None, "keyboardSurface": None, "focusedNode": None,
                          "focusAncestors": [], "editor": None, "editorOwner": None, "selectionKnown": "unknown",
                          "geometryCurrent": "yes", "windowRoute": "unknown", "pointerRoute": "unknown"},
                "primitives": [{
                    "id": "press", "unit": "native_action", "channel": "object", "supported": "yes",
                    "readiness": "yes", "pending": [], "backgroundPreparation": "no", "globalInput": "no",
                    "action": {"name": "AXPress"},
                    "click": {"routeFamily": family, "interaction": "semantic", "delivery": "object_action",
                              "admission": "ready", "reason": None, "preparationOptions": [],
                              "preferenceProfile": "default"},
                }],
            }
        assert method == "execute"
        assert params["command"]["target"] == native_control
        assert params["command"]["kind"] == "native_action"
        assert params["command"]["primitiveId"] == "press"
        assert params["command"]["foreground"] is False
        closed.append(ROOT.root_window)
        return {
            "target": native_control, "dispatch": "dispatched", "detail": "Original close button pressed",
            "preparation": [], "confirmation": "unavailable", "cleanup": "complete",
            "errorCode": None, "retryReason": None, "context": None,
            "click": {"preparationEvidence": [],
                      "transportEvidence": {"kind": "nativeAction", "callEntered": True, "callReturned": True,
                                            "submitted": None, "expected": None},
                      "continuation": {"kind": "stop", "target": native_control, "routeFamily": family}},
        }

    async def no_followup(_pipeline, _request, observed, *_args, **_kwargs):
        return observed

    monkeypatch.setattr(WriteWithObservation, "observe", no_followup)
    with Computer(allow_global_input=False) as computer:
        controller = computer._controller
        capabilities = ["nativeClickPipelineV2"]
        if scenario != "unsupported-driver":
            capabilities.append("nativeWindowCloseBinding")
        monkeypatch.setattr(controller.transport, "_hello", {
            "session": ROOT.session, "platform": "macos", "capabilities": capabilities,
        })
        monkeypatch.setattr(controller.reader.directory, "scoped_surfaces", AsyncMock(return_value=omitted))
        monkeypatch.setattr(controller.transport, "request", request)
        app = App(controller, {"selector": "app", "_nativeState": AppState(
            "app", running=RunningApplication("app", "Fixture", ROOT.session),
        )}, _internal=True)
        instance = adopt(controller, app, directory)
        identity = WindowIdentity.of(original)
        ref = controller.interfaces.windows.reference(ROOT.session, "app", identity)
        if scenario == "excluded":
            instance.evidence[identity] = WindowEvidence(identity, Knowledge.NO)
        if failure_code:
            with pytest.raises(ComputerUseError) as failure:
                app.close_window(ref)
            assert failure.value.code == failure_code
        else:
            assert app.close_window(ref).status == "dispatched"

    methods = [method for method, _params in calls]
    if scenario == "live-root":
        assert closed == [ROOT.root_window]
        assert methods == ["begin", "inspect", "finish", "begin", "inspect", "execute", "finish"]
    else:
        assert not closed
        assert methods == (["begin", "inspect", "finish", "begin", "inspect", "finish"]
                           if scenario == "native-modal" else [])
