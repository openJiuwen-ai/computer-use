# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Independent Linux mechanism contracts, using a desktop with no UI or event server."""

import asyncio
import time
from contextlib import nullcontext
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from computer_use.interaction.write.resolution.scroll import ScrollPointerQuery
from computer_use.native.contracts import Binding
from computer_use.native.semantics import UNKNOWN
from computer_use.protocol.execution import decode_point_location_request


def element_binding():
    return {
        "session": "session",
        "instance": "instance",
        "rootWindow": "window",
        "surface": "surface",
        "node": "node",
        "capture": None,
    }


@pytest.fixture
def runtime(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3] / "os_adapter/linux/src"))
    from computer_use_linux.runtime.native import NativeExecution

    def make(session_type="x11", xtest=True):
        ax = SimpleNamespace(native_key=id)
        desktop = SimpleNamespace(
            session_type=session_type,
            can_capture=False,
            can_input=xtest,
            allow_global_input=True,
            keys=set(),
            buttons=set(),
        )
        backend = SimpleNamespace(
            ax=ax, desktop=desktop, coordinate=lambda _ctx: nullcontext(), ensure_unlocked=lambda: None
        )
        return NativeExecution(backend, "session")

    return make


def test_x11_focus_is_independent_of_xtest(runtime):
    x11 = runtime(xtest=False)
    assert "nativeFocusIntentV1" in x11.capabilities
    assert "nativeKeyboardIntents" not in x11.capabilities
    assert "nativeFocusIntentV1" not in runtime("wayland", False).capabilities


@pytest.mark.parametrize(
    "enabled,sensitive,disabled",
    [
        (UNKNOWN, False, False),
        (False, UNKNOWN, False),
        (False, False, True),
        (False, True, False),
    ],
)
def test_linux_scroll_disabled_requires_two_explicit_false_states(enabled, sensitive, disabled):
    from computer_use.errors import ComputerUseError

    query = ScrollPointerQuery(
        SimpleNamespace(platform="linux"),
        "operation",
        Binding("session", "instance", "window", "surface", "node"),
        lambda: 1000,
    )

    async def field(_node, name):
        return {"enabled": enabled, "sensitive": sensitive}[name]

    query._field = field
    if disabled:
        with pytest.raises(ComputerUseError, match="disabled"):
            asyncio.run(query._enabled("node"))
    else:
        asyncio.run(query._enabled("node"))


@pytest.mark.parametrize(
    "role,actions,equivalent",
    [
        ("toggle button", ["toggle"], "toggle"),
        ("push button", ["press", "activate"], "press"),
        ("entry", ["activate"], None),
        ("table row", ["activate"], None),
        ("list item", ["click"], "click"),
        ("panel", ["click", "CLICK"], None),
        ("push button", ["click", "CLICK", "activate"], None),
    ],
)
def test_linux_click_offers_certify_only_a_unique_equivalent_action(runtime, role, actions, equivalent):
    from computer_use_linux.control.click.passes.project_click_offers import project_click_offers

    target = element_binding()
    contracts = {str(i): {} for i in range(len(actions))}
    operation = SimpleNamespace(
        target=target,
        contracts=contracts,
        intent={"kind": "click", "parameters": {}},
        click_contract="v3",
        action_intent_offers=True,
    )
    result = {
        "binding": target,
        "nativeRole": role,
        "actionsComplete": True,
        "primitives": [
            {
                "id": str(i),
                "unit": "native_action",
                "pending": [],
                "supported": "yes",
                "readiness": "yes",
                "action": {"name": name},
            }
            for i, name in enumerate(actions)
        ],
    }
    # A window-scoped operation can bind the resolved element during inspection.
    operation.target = {**target, "node": None}
    offers = project_click_offers(operation, result)["primitives"]
    assert [p["action"]["name"] for p in offers if p["click"].get("equivalence") == "elementClick"] == (
        [] if equivalent is None else [equivalent]
    )
    assert all(p["click"]["admission"] == "unavailable" for p in offers if p["action"]["name"] != equivalent)


@pytest.mark.parametrize("role,action", [("toggle button", "toggle"), ("list item", "click")])
def test_linux_observed_action_agrees_with_click_offer(runtime, native_read, role, action):
    import json

    from computer_use_linux.read.native_observation import encode_observation

    fields = {"role": role, "name": "test", "enabled": True}
    row = {
        "node": "root",
        "values": fields,
        "fieldStatus": {},
        "requestedFields": list(fields),
        "actions": {"state": "complete", "items": [{"name": action}]},
    }
    graph = encode_observation(
        {
            "nodes": [row],
            "roots": ["root"],
            "session": "session",
            "surface": "surface",
            "observed": {"id": "observed", "startedAt": 1, "completedAt": 2},
        }
    )
    frame = native_read.open_read_frame("json", json.dumps(graph).encode(), 8192)
    numbered = frame.capture("window", ["nativeActionIntents"]).with_aliases({"root": "0"})
    assert "(clickable)" in numbered.prepare(compact=False).render(True).text()


def test_linux_global_declares_only_available_intents(runtime):
    x11 = runtime()
    assert "nativeGlobalInputIntentsV1" in x11.capabilities and "nativeGlobalInput" in x11.capabilities
    assert "nativePointLocation" in x11.capabilities
    assert "nativeHeldDragStateV1" in x11.capabilities
    assert {c.split(":")[1] for c in x11.capabilities if c.startswith("nativeGlobalInput:")} == {
        "click",
        "drag",
        "drag_begin",
        "drag_move",
        "drag_end",
        "scroll",
        "key",
        "insert",
    }
    for desktop in [runtime("wayland", False), runtime(xtest=False)]:
        assert "nativeGlobalInputIntentsV1" in desktop.capabilities
        assert "nativeGlobalInput" not in desktop.capabilities
        assert "nativeHeldDragStateV1" not in desktop.capabilities
        assert not any(c.startswith("nativeGlobalInput:") for c in desktop.capabilities)


@pytest.mark.parametrize(
    "kind,params",
    [
        ("click", {"x": 3, "y": 4}),
        ("scroll", {"x": 3, "y": 4, "direction": "down", "pages": 0.5}),
        ("drag", {"fromX": 3, "fromY": 4, "toX": 7, "toY": 8}),
        ("key", {"key": "Return"}),
        ("insert", {"text": "abc"}),
    ],
)
def test_global_x11_dispatches_once_without_capture_or_receiver(runtime, kind, params):
    from computer_use_linux.contracts.protocol import Request

    engine = runtime()
    sent = []

    def pointer(kind, points, ctx, *, callbacks, **options):
        callbacks.before_dispatch()
        sent.append((kind, points))

    def keyboard(content, ctx, *, before_dispatch):
        before_dispatch()
        sent.append((kind, content))

    engine.b.desktop.pointer_sequence = pointer
    engine.b.desktop.press_key = engine.b.desktop.type_text = keyboard
    ctx = Request(time.monotonic() + 2, Event())
    target = {"session": "session", "global": True}
    write = {"mode": "write", "intent": {"kind": kind, "parameters": params, "globalInput": True}, "target": target}
    lease = engine.perform("begin", write, ctx)
    command = {"kind": "global_input", "primitiveId": "global", "target": target, "foreground": False}
    step = {"operation": lease["operation"], "command": command, "step": 1}
    first = engine.perform("execute", step, ctx)
    assert first["dispatch"] == "dispatched" and first["confirmation"] == "notRequested"
    assert engine.perform("finish", {"operation": lease["operation"]}, ctx)["cleanup"] == "complete"
    assert engine.perform("execute", step, ctx) == first
    assert len(sent) == 1


def test_linux_global_point_uses_retained_image_mapping_once(runtime):
    from computer_use_linux.contracts.protocol import Request

    engine = runtime()
    target = {
        "session": "session",
        "instance": None,
        "rootWindow": None,
        "surface": None,
        "node": None,
        "capture": "capture",
    }
    capture = object()
    engine.captures.entries["capture"] = SimpleNamespace(target=target, capture=capture)
    engine.b.desktop.point = Mock(return_value=(10, 20))
    request = decode_point_location_request({"target": target, "point": {"x": 2, "y": 4}})
    assert engine.perform("locatePoint", request, Request(time.monotonic() + 2, Event())) == {
        "point": {"x": 10, "y": 20}
    }
    engine.b.desktop.point.assert_called_once_with(capture, 2, 4)


@pytest.mark.parametrize(
    "names,expected",
    [
        (["click", "show menu", "delete"], ["show menu"]),
        (["open", "click"], []),
        (["show menu", "SHOW MENU"], []),
        (["showmenu", "show menu"], ["showmenu"]),
    ],
)
def test_linux_open_menu_declares_only_a_unique_menu_action(runtime, names, expected):
    from computer_use_linux.runtime.native_operation import NativeOperation

    engine = runtime(xtest=False)
    target = element_binding()
    operation = NativeOperation(
        target, time.monotonic() + 1, {"kind": "openMenu", "parameters": {}}, writable=True, action_intent_offers=True
    )
    engine.action.target.read = Mock(return_value=(object(), None, [], "entry", True))
    engine.facts.action_catalogue = Mock(
        return_value={"state": "complete", "items": [{"name": name} for name in names]}
    )
    result = engine.action.inspect(operation, target, (), None)
    certified = [p["action"]["name"] for p in result["primitives"] if p.get("satisfiesIntent") == "openMenu"]
    assert certified == expected
    for primitive in result["primitives"]:
        assert operation.contracts[primitive["id"]]["usable"] == (primitive["action"]["name"] in expected)


def test_raw_click_cleans_up_held_button_after_x11_failure(runtime):
    from computer_use_linux.contracts.protocol import Failure, Request
    from computer_use_linux.system.x11 import X11

    engine = runtime()
    desktop = engine.b.desktop
    desktop.xlib = SimpleNamespace(MotionNotify=6, ButtonPress=4, ButtonRelease=5, KeyRelease=3)
    desktop.root = SimpleNamespace(get_geometry=lambda: SimpleNamespace(width=600, height=400))
    desktop.require_idle_input = lambda: None
    desktop.pointer_sequence = X11.pointer_sequence.__get__(desktop)
    desktop.pointer_preflight = X11.pointer_preflight.__get__(desktop)
    desktop.release = X11.release.__get__(desktop)
    events = []

    def send_event(event, detail=0, x=0, y=0):
        events.append(event)
        if event == desktop.xlib.ButtonPress:
            raise Failure("Lost X11 reply", "execution_unknown", effect="possible")

    desktop._event = send_event
    ctx = Request(time.monotonic() + 2, Event())
    target = {"session": "session", "global": True}
    write = {
        "mode": "write",
        "intent": {"kind": "click", "parameters": {"x": 3, "y": 4}, "globalInput": True},
        "target": target,
    }
    lease = engine.perform("begin", write, ctx)
    command = {"kind": "global_input", "primitiveId": "global", "target": target, "foreground": False}
    step = {"operation": lease["operation"], "command": command, "step": 1}
    result = engine.perform("execute", step, ctx)
    assert result["dispatch"] == "partial" and result["cleanup"] == "complete"
    assert result["errorCode"] == "execution_unknown"
    assert engine.perform("execute", step, ctx) == result
    assert events == [desktop.xlib.MotionNotify, desktop.xlib.ButtonPress, desktop.xlib.ButtonRelease]
    assert not desktop.buttons


def connect_in_memory(monkeypatch, connection, engine):
    import json
    from unittest.mock import AsyncMock

    from computer_use_linux.contracts.protocol import Failure, Request

    requests = []

    def write(frame):
        requests.append(frame["method"])
        ctx = Request(time.monotonic() + frame["timeoutMs"] / 1000, Event())
        try:
            reply = {"result": engine.perform(frame["method"], frame["params"], ctx)}
        except Failure as error:
            reply = {"error": error.wire()}
        response = {"version": 6, "id": frame["id"], "session": "session", **reply}
        connection._receive((json.dumps(response) + "\n").encode())

    monkeypatch.setattr(connection, "_connect", AsyncMock())
    monkeypatch.setattr(connection, "_write", write)
    monkeypatch.setattr(
        connection,
        "_hello",
        {
            "version": 6,
            "session": "session",
            "platform": "linux",
            "maxTimeoutMs": 1000,
            "globalInputAllowed": connection.allow_global_input,
            "capabilities": engine.capabilities,
        },
    )
    return requests


def test_explicit_computer_key_reaches_x11_without_observation_or_focus(runtime, monkeypatch):
    from computer_use import Computer

    engine = runtime()
    keys = []

    def press(key, ctx, *, before_dispatch):
        ctx.check()
        before_dispatch()
        keys.append(key)

    engine.b.desktop.press_key = press
    with Computer(allow_global_input=True) as computer:
        wire = connect_in_memory(monkeypatch, computer._controller.port.connection, engine)
        result = computer.press_key("Return")
        assert result.status == "dispatched"
        assert keys == ["Return"]
        assert wire == ["begin", "execute", "finish"]


def test_focus_and_key_admission_on_x11_without_xtest(runtime, monkeypatch):
    from computer_use.errors import ComputerUseError
    from computer_use.native.connection import Connection

    engine = runtime(xtest=False)
    engine.b.ax.begin = lambda ctx: ctx.check()
    engine.directory.validate = lambda target, ctx: ctx.check()
    target = element_binding()
    flags = ("FOCUSED", "FOCUSABLE", "ENABLED", "SENSITIVE", "EDITABLE", "READ_ONLY")
    state = SimpleNamespace(contains={"FOCUSED", "FOCUSABLE", "ENABLED"}.__contains__)
    engine.b.ax.atspi = SimpleNamespace(StateType=SimpleNamespace(**{flag: flag for flag in flags}))
    engine.keyboard.target.read = Mock(return_value=(object(), state, ["Component"], "entry", True))
    engine.keyboard.target.state = Mock(return_value=state)
    engine.keyboard.target.validate_scope = Mock()
    window = SimpleNamespace(key=15, mapped=True)
    engine.directory.surfaces["surface"] = window
    engine.b.desktop.validate = lambda selected: selected
    engine.b.desktop.active = lambda: window.key
    engine.b.desktop.focus_belongs = lambda key: key == window.key
    conn = Connection(lambda: None)
    wire = connect_in_memory(monkeypatch, conn, engine)

    async def run():
        focus = await conn.request(
            "begin", {"mode": "write", "target": target, "intent": {"kind": "focus", "parameters": {}}}
        )
        assert focus["target"] == target
        context = await conn.request(
            "inspect",
            {
                "operation": focus["operation"],
                "target": target,
                "query": {"kind": "inputContext", "within": []},
            },
        )
        (primitive,) = context["primitives"]
        receipt = await conn.request(
            "execute",
            {
                "operation": focus["operation"],
                "step": 1,
                "command": {
                    "kind": "prepare_receiver",
                    "primitiveId": primitive["id"],
                    "target": target,
                    "foreground": False,
                },
            },
        )
        assert receipt["confirmation"] == "confirmed" and receipt["dispatch"] == "notDispatched"
        assert receipt["preparation"] == [] and receipt["errorCode"] is None
        assert (await conn.request("finish", {"operation": focus["operation"]}))["cleanup"] == "complete"
        # A bound begin asks the driver for its actual offers. The X11
        # preflight owns the absence of XTEST and must never dispatch a key.
        key = await conn.request(
            "begin", {"mode": "write", "target": target, "intent": {"kind": "key", "parameters": {"key": "Return"}}}
        )
        with pytest.raises(ComputerUseError) as unavailable:
            await conn.request(
                "inspect",
                {"operation": key["operation"], "target": target, "query": {"kind": "inputContext", "within": []}},
            )
        assert unavailable.value.code == "unsupported_operation" and unavailable.value.effect == "none"
        assert (await conn.request("finish", {"operation": key["operation"]}))["cleanup"] == "complete"

    asyncio.run(run())
    assert wire == ["begin", "inspect", "execute", "finish", "begin", "inspect", "finish"]


@pytest.mark.parametrize("signed", [False, True])
def test_menu_declaration_reaches_connection_only_after_feature_negotiation(runtime, monkeypatch, signed):
    from computer_use.native.connection import Connection
    from computer_use.native.contracts import HostPolicy, Intent
    from computer_use.native.transport import ConnectionPort, decode_binding

    engine = runtime(xtest=False)
    engine.b.ax.begin = lambda ctx: ctx.check()
    engine.directory.validate = lambda target, ctx: ctx.check()
    engine.action.target.read = Mock(return_value=(object(), None, [], "push button", True))
    engine.facts.action_catalogue = Mock(
        return_value={"state": "complete", "items": [{"name": "show menu"}, {"name": "click"}]}
    )
    conn = Connection(lambda: None)
    connect_in_memory(monkeypatch, conn, engine)
    if not signed:
        conn._hello["capabilities"] = [v for v in engine.capabilities if v != "nativeActionIntentOffersV1"]
    port = ConnectionPort(conn, HostPolicy())
    binding = decode_binding(element_binding())

    async def run():
        opened = await port.begin(Intent("openMenu", {}), binding, 1000)
        facts = await port.inspect(opened.token, binding, 1000)
        assert engine.current.action_intent_offers is signed
        assert [item.action for item in facts.primitives if item.satisfies_intent] == (["show menu"] if signed else [])
        await port.finish(opened.token)

    asyncio.run(run())


def test_empty_global_insert_needs_no_authorization_but_nonempty_key_does(runtime):
    from computer_use_linux.contracts.protocol import Request

    engine = runtime()
    engine.b.desktop.allow_global_input = False
    ctx = Request(time.monotonic() + 1, Event())
    target = {"session": "session", "global": True}
    for kind, params in [("insert", {"text": ""}), ("key", {"key": "Return"})]:
        lease = engine.perform(
            "begin",
            {
                "mode": "write",
                "target": target,
                "intent": {
                    "kind": kind,
                    "parameters": params,
                    "globalInput": True,
                },
            },
            ctx,
        )["operation"]
        result = engine.perform(
            "execute",
            {
                "operation": lease,
                "step": 1,
                "command": {
                    "kind": "global_input",
                    "primitiveId": "global",
                    "target": target,
                    "foreground": False,
                },
            },
            ctx,
        )
        assert result["dispatch"] == "notDispatched"
        if kind == "key":
            assert result["errorCode"] == "permission_required"
        else:
            assert result["confirmation"] == "confirmed" and result["errorCode"] is None
        engine.perform("finish", {"operation": lease}, ctx)


def test_element_locator_uses_only_original_bounds_and_freezes_result(runtime):
    from computer_use_linux.contracts.protocol import Failure, Request

    engine = runtime()
    ctx = Request(time.monotonic() + 1, Event())
    element = object()
    target = {**element_binding(), "node": engine.store.keep("surface", element)}
    engine.b.ax.begin = lambda ctx: ctx.check()
    engine.directory.validate = Mock()
    engine.b.ax.rect = Mock(return_value=(14, 23, 11, 13))
    assert engine.perform("locatePoint", {"target": target, "point": None}, ctx) == {"point": {"x": 19, "y": 29}}
    engine.b.ax.rect.assert_called_once_with(element)
    with pytest.raises(Failure, match="another surface"):
        engine.perform("locatePoint", {"target": {**target, "surface": "sibling"}, "point": None}, ctx)


def test_app_held_capability_requires_a_real_directed_provider_without_xtest(runtime):
    native = runtime(xtest=False)
    assert "nativeAppHeldDragV1" not in native.capabilities
    native.b.desktop.can_app_drag = True
    # The production X11 class supplies this port independently of XTEST.
    from computer_use_linux.runtime.native import NativeExecution
    directed = NativeExecution(native.b, "directed")
    assert "nativeAppHeldDragV1" in directed.capabilities
    assert "nativeAppInput:drag_begin" in directed.capabilities
    assert "nativeHeldDragStateV1" in directed.capabilities
    assert "nativeGlobalInput:drag_begin" not in directed.capabilities
    native.b.desktop.session_type = "wayland"
    assert "nativeAppHeldDragV1" not in NativeExecution(native.b, "wayland").capabilities


def test_app_held_end_uses_native_scope_without_a_live_image_or_accessibility(runtime):
    from uuid import uuid4

    from computer_use_linux.contracts.protocol import Request
    from computer_use_linux.runtime.native import NativeExecution

    original = runtime(xtest=False)
    original.b.desktop.can_app_drag = True
    native = NativeExecution(original.b, "session")
    identifier = str(uuid4())
    target = dict(element_binding(), node=None)
    scope = tuple(target[key] for key in ("session", "instance", "rootWindow", "surface"))
    native.drags.finished[identifier] = {"state": "released"}
    native.drags.finished_scopes[identifier] = scope
    native.directory.validate = Mock(side_effect=AssertionError("cleanup must not query a vanished window"))
    ctx = Request(time.monotonic() + 5, Event())
    operation = native.perform("begin", {"mode": "write", "target": target,
                               "intent": {"kind": "drag_end", "parameters": {"gestureId": identifier}}}, ctx)
    result = native.perform(
        "execute",
        {"operation": operation["operation"], "step": 1,
         "command": {"kind": "app_drag", "primitiveId": "app_drag", "target": target, "foreground": False}},
        ctx,
    )
    assert result["dispatch"] == "notDispatched" and result["confirmation"] == "confirmed"
    assert result["impact"]["effects"][0]["transport"] == "process"
    native.perform("finish", {"operation": operation["operation"]}, ctx)
    native.directory.validate.assert_not_called()
