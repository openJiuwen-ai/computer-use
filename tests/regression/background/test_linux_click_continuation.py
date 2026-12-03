# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import time
from pathlib import Path
from threading import Event
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest


@pytest.fixture
def linux(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "os_adapter/linux/src"))
    from computer_use_linux.contracts.protocol import Request
    from computer_use_linux.runtime.native_operation import NativeOperation

    target = {"session": "s", "instance": "i", "rootWindow": "w", "surface": "w", "node": "A", "capture": None}
    deadline = time.monotonic() + 2
    op = NativeOperation(
        target,
        deadline,
        {"kind": "click", "parameters": {}},
        writable=True,
        click_contract="v3",
        action_intent_offers=True,
    )
    return op, Request(deadline, Event())


@pytest.mark.parametrize("send_started", [False, True])
def test_action_withdrawn_before_send_retains_pointer_fallback(linux, send_started):
    from computer_use_linux.control.click.passes.project_click_offers import project_click_offers
    from computer_use_linux.control.click.pipeline import NativeClickPipeline
    from computer_use_linux.control.native_action import NativeAction

    op, ctx = linux
    ax = NS(glib=NS(Error=RuntimeError), begin=lambda ctx: ctx.check())
    present = {"state": "complete", "items": [{"name": "click"}]}
    absent = {"state": "complete", "items": []}
    action = NativeAction(
        NS(ax=ax),
        NS(pins=set()),
        None,
        NS(action_catalogue=Mock(side_effect=[present, present if send_started else absent])),
    )
    action.target.read = Mock(return_value=("A", None, ["Action"], "push button", True))
    action.target.validate_scope = Mock(return_value="A")
    action.target.call = Mock(side_effect=["click", RuntimeError("provider reply lost")])
    offers = project_click_offers(op, action.inspect(op, op.target, (), ctx))
    primitive = offers["primitives"][0]
    command = {"kind": "native_action", "primitiveId": primitive["id"], "target": op.target, "foreground": False}
    receipt = NativeClickPipeline(action, None, None).run(op, command, ctx)
    if send_started:
        assert (receipt["dispatch"], receipt["click"]["continuation"]["kind"]) == ("unknown", "observe")
        assert op.dispatched
    else:
        assert (receipt["retryReason"], receipt["click"]["continuation"]["kind"]) == (
            "routeUnavailable",
            "reselectWithinScope",
        )
        assert not op.dispatched
        action.target.call.assert_not_called()


@pytest.mark.parametrize(
    "sample,expected",
    [("timeout", "observation_incomplete"), ("absent", "observation_incomplete"), ("defunct", "stale_target")],
)
def test_accessible_lifetime_requires_positive_invalidation(linux, sample, expected):
    from computer_use_linux.contracts.protocol import Failure
    from computer_use_linux.objects.native_accessibility import NativeAccessibility

    ax = NS(
        native_key=id,
        dead={},
        glib=NS(Error=RuntimeError),
        refresh=lambda _: None,
        call=lambda fn, *args: fn(*args),
        atspi=NS(StateType=NS(DEFUNCT="DEFUNCT")),
    )
    state = None if sample == "absent" else NS(contains=lambda _: sample == "defunct")
    read_state = Mock(return_value=state, side_effect=RuntimeError("query timed out") if sample == "timeout" else None)
    ax.atspi.Accessible = NS(get_state_set=read_state)
    with pytest.raises(Failure) as error:
        NativeAccessibility.live(ax, object())
    assert error.value.code == expected


@pytest.mark.parametrize("failed", ["action", "pointer"])
def test_optional_query_retains_independent_click_candidate(linux, failed):
    from computer_use_linux.contracts.protocol import Failure
    from computer_use_linux.control.input_context.pipeline import NativeInputContextPipeline

    op, ctx = linux

    def offer(unit, channel):
        def inspect(op, target, within, ctx):
            if unit == {"action": "native_action", "pointer": "pointer_sequence"}[failed]:
                raise Failure("One mechanism timed out", "input_unavailable")
            pid = op.contract(unit, target, within)
            return {
                "binding": target,
                "nativeRole": "push button",
                "actionsComplete": unit == "native_action",
                "primitives": [
                    {
                        "id": pid,
                        "unit": unit,
                        "channel": channel,
                        "pending": [],
                        "supported": "yes",
                        "readiness": "yes",
                        "action": {"name": "click"},
                    }
                ],
            }

        return NS(inspect=inspect, ax=NS(glib=NS(Error=RuntimeError)))

    units = NS(action=offer("native_action", "object"), element_pointer=offer("pointer_sequence", "pointer"), text=None)
    scope = NS(operation=op, target=op.target, request={"within": []})
    result = NativeInputContextPipeline(units, {"nativeElementPointer"}, NS()).run(scope, ctx)
    assert [(p["unit"], p["click"]["admission"]) for p in result["primitives"]] == [
        ("pointer_sequence" if failed == "action" else "native_action", "ready")
    ]


@pytest.mark.parametrize("phase", ["hover", "press"])
def test_click_receipt_tracks_first_button_independently_of_motion(linux, phase):
    from computer_use.protocol.execution import validate_click_receipt
    from computer_use_linux.contracts.protocol import Failure
    from computer_use_linux.control.click.pipeline import NativeClickPipeline

    op, ctx = linux

    def sequence(kind, points, ctx, *, callbacks):
        callbacks.before_dispatch()
        callbacks.event_progress("enter", 6, 0)
        callbacks.event_progress("return", 6, 0)
        if phase == "press":
            callbacks.event_progress("enter", 4, 1)
        raise Failure("original hit can no longer be used", "input_unavailable")

    desktop = NS(
        pointer_sequence=sequence,
        xlib=NS(MotionNotify=6, ButtonPress=4),
        allow_global_input=True,
        keys=set(),
        buttons=set(),
    )
    pointer = NS(desktop=desktop, options=lambda intent: {}, click_state=lambda *args: ([(0, 0)], "window", None, True))
    ident = op.contract(
        "pointer_sequence",
        op.target,
        (),
        elementPointer=True,
        supported=True,
        click={
            "admission": "ready",
            "routeFamily": "linux.x11.xtest",
            "delivery": "desktop_pointer",
            "preparationOptions": [],
        },
    )
    receipt = NativeClickPipeline(None, None, pointer).run(
        op, {"kind": "pointer_sequence", "primitiveId": ident, "target": op.target, "foreground": False}, ctx
    )
    validate_click_receipt(receipt["click"], op.target, receipt["dispatch"], receipt["cleanup"])
    if phase == "hover":
        assert not op.dispatched
        assert receipt["dispatch"] == "notDispatched"
        assert receipt["click"]["preparationEvidence"][0]["kind"] == "pointerPreparation"
        assert not receipt["click"]["transportEvidence"]["callEntered"]
    else:
        assert op.dispatched and receipt["dispatch"] == "unknown"
        assert receipt["click"]["continuation"]["kind"] == "observe"


@pytest.mark.parametrize("failure", ["query", "defunct", "cancelled"])
def test_accessibility_window_retirement_requires_known_loss(linux, failure):
    from computer_use_linux.contracts.protocol import Failure
    from computer_use_linux.windowing.desktop import AccessibilityDesktop

    window = NS(key="w", accessible=object(), pid=1, process_start="p")
    instance = NS(window=window, alive=True)
    desktop = AccessibilityDesktop(NS(glib=NS(Error=RuntimeError)), Mock(), "wayland")
    failures = {
        "query": RuntimeError("one metadata query timed out"),
        "defunct": Failure("window defunct", "stale_target"),
        "cancelled": Failure("cancel", "cancelled"),
    }
    desktop.info = Mock(side_effect=[failures[failure], window])
    with pytest.raises(Failure) as exc:
        desktop.validate(instance)
    if failure == "defunct":
        assert exc.value.code == "stale_target"
        desktop.retire.assert_called_once_with("w")
    else:
        assert exc.value.code == ("cancelled" if failure == "cancelled" else "observation_incomplete")
        desktop.retire.assert_not_called()
        assert desktop.validate(instance) is window


@pytest.mark.parametrize("failure", ["target_destroyed", "different_resource", "query_timeout"])
def test_x11_observation_retires_only_the_missing_window(linux, failure):
    from computer_use_linux.contracts.protocol import Failure
    from computer_use_linux.system.x11 import X11

    class BadWindow(Exception):
        def __init__(self, xid):
            self.resource_id = NS(id=xid)

    desktop = X11.__new__(X11)
    desktop.bad_window_error = BadWindow
    desktop.pump, desktop.retire = Mock(), Mock()
    window = NS(key=17, pid=23, process_start="ident")
    error = {
        "target_destroyed": BadWindow(17),
        "different_resource": BadWindow(19),
        "query_timeout": RuntimeError("server metadata unavailable"),
    }[failure]
    desktop.info = Mock(side_effect=[error, window])
    instance = NS(alive=True, window=window)
    with pytest.raises(Failure) as exc:
        desktop.validate(instance)
    if failure == "target_destroyed":
        assert exc.value.code == "stale_target"
        desktop.retire.assert_called_once_with(17)
    else:
        assert exc.value.code == "observation_incomplete"
        desktop.retire.assert_not_called()
        assert desktop.validate(instance) is window
