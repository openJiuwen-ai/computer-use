# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One public click must deliver a late popup through the real MCP worker."""

import inspect
import os
import re
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

pytestmark = [pytest.mark.usefixtures("native_read")]


def popup_fixture(failure=None, *, capture_parent=False, transient=False, image_action_chain=False):
    """Replace native I/O only; retain public SDK, read, numbering and delivery paths."""
    import base64
    import json
    from contextlib import nullcontext
    from io import BytesIO
    from types import SimpleNamespace

    from computer_use.client.computer import App
    from computer_use.client.factory import session_controller
    from computer_use.errors import ComputerUseError
    from computer_use.interaction.read.accessibility._native import require_read_engine
    from computer_use.interaction.read.accessibility.frame import NativeReadCapture
    from computer_use.native.contracts import Binding, Cleanup, OpenedOperation
    from computer_use.native.lifecycle import CallLifecycle
    from computer_use.native.scopes import RunningApplication
    from computer_use.protocol.captures import decode_capture
    from computer_use.session.observation_data import observation_data
    from computer_use.session.state import AppState
    from PIL import Image

    def surface(key, parent=None, version=0):
        return {
            "window": key,
            "instance": "instance:" + key + (f":{version}" if version else ""),
            "surface": "surface:" + key,
            "node": "node:" + key,
            "title": "Accessibility" if key == "A" else "Open application",
            "kind": "sheet" if parent else "window",
            "parent": parent,
            "parentState": "known" if parent else "none",
            "modal": parent is not None,
            "nativeWindow": True,
            "accessibility": True,
        }

    engine = require_read_engine()

    def string(value):
        return {"nativeType": "CFString", "data": value}

    def prop(name, value, **facts):
        return {"key": ["macos.ax", name], "value": value, **facts}

    def node(token, role, title, *, children=(), press=False):
        properties = [prop("AXRole", string(role)), prop("AXTitle", string(title))]
        if children:
            items = [{"nativeType": "AXUIElement", "data": {"ref": child}} for child in children]
            details = {"relation": True, "certainty": "confirmed", "state": "complete", "total": len(items)}
            read = {
                "complete": True,
                "details": [[key, {"nativeType": "provider", "data": value}] for key, value in details.items()],
            }
            properties.append(prop("AXChildren", {"nativeType": "CFArray", "data": {"items": items}}, read=read))
        actions = [{"nativeType": "record", "data": {"fields": [["name", string("AXPress")]]}}] if press else []
        properties.append(
            {
                "key": ["toolkit", "actions"],
                "value": {"nativeType": "CFArray", "data": {"items": actions}},
                "read": {"complete": True},
            }
        )
        return {
            "id": token,
            "source": "macos.ax",
            "kind": "element",
            "nativeType": "AXUIElement",
            "properties": properties,
        }

    class Port:
        platform = "macos"

        def __init__(self):
            self.connection = SimpleNamespace(
                session="session",
                session_identity=(1, "session"),
                platform="macos",
                capabilities={"nativeCapture"},
                retain_session=lambda identity: nullcontext(),
            )
            self.capabilities = self.connection.capabilities
            self.calls = CallLifecycle(self)
            self.trace = []
            self.suffix_budgets = []
            self.clicked = self.popup_visible = False
            self.popup_read = False
            self.connection.close = lambda: setattr(self.connection, "session_identity", None)
            self.opened = self.finished = 0
            self.partial = self.fail_next_write = False
            self.version = 0
            self.writes = 0

        async def connect(self, timeout):
            return Binding("session", None, None, None)

        async def begin_read(self, target, timeout):
            self.calls.check_begin("read", "read", target)
            self.opened += 1
            return OpenedOperation(str(self.opened), target)

        async def finish(self, token):
            self.finished += 1
            return Cleanup.COMPLETE

        async def directory(self, token, target, query, timeout):
            self.trace.append(("directory", self.popup_visible))
            if self.clicked:
                self.suffix_budgets.append(("directory", timeout))
            if failure == "directory" and self.popup_read:
                raise TimeoutError("Optional popup directory recheck failed")
            tick = 10 * len(self.trace) if transient else 1
            partial = self.partial if transient or image_action_chain else self.popup_visible
            popup = surface("Sheet", None if transient else "A", self.version)
            return {
                "kind": "surfaces",
                "session": "session",
                "application": "application",
                "platform": "macos",
                "observed": {"id": f"directory:{tick}", "startedAt": tick, "completedAt": tick + 1},
                "surfaces": [surface("A"), *([popup] if self.popup_visible else [])],
                "focusedWindow": "Sheet" if self.popup_visible else "A",
                "stopReasons": ["unrelated AXError -25202"] if partial else [],
                "rootDiscoveryComplete": not partial,
                "provider": {"status": "notRequested", "attribute": None, "writeStatus": None},
            }

        async def nodes(self, token, target, fields, max_nodes, max_depth, timeout, **options):
            self.trace.append(("tree", target.root_window))
            if self.clicked:
                self.suffix_budgets.append(("tree:" + target.root_window, timeout))
            key = target.root_window
            if key == "A":
                # The first suffix directory still contains only the parent.
                # The popup appears while its perfectly usable AX tree is read.
                if not transient and not image_action_chain:
                    self.popup_visible = self.clicked
                children = [
                    node("add", "AXButton", "Add application", press=True),
                    node("unchanged", "AXButton", "Unchanged parent control"),
                ]
            else:
                self.popup_read = True
                if failure in ("tree", "both"):
                    raise ComputerUseError(
                        {
                            "code": "observation_incomplete",
                            "effect": "none",
                            "target": "popup AX",
                            "detail": "Popup AX is not ready",
                            "next": "use the captured popup image",
                        }
                    )
                children = [
                    node("search", "AXTextField", "Search applications"),
                    node("cancel", "AXButton", "Cancel file selection", press=True),
                ]
            root = "node:" + key
            root_title = "Accessibility" if key == "A" else "Open application"
            raw = {
                "kind": "observation",
                "session": "session",
                "platform": "macos",
                "roots": [root],
                "nodes": [node(root, "AXWindow", root_title, children=[child["id"] for child in children]), *children],
                "read": {
                    "intervalNs": [1, 2],
                    "details": [
                        ["surface", string("surface:" + key)],
                        ["observation_id", string("tree:" + key)],
                    ],
                },
            }
            frame = engine.open_read_frame("json", json.dumps(raw).encode(), 8192)
            return NativeReadCapture(frame.capture(options["scope_kind"], sorted(self.capabilities)))

        async def capture(self, token, target, max_dimension, timeout):
            self.trace.append(("image", target.root_window))
            self.suffix_budgets.append(("image", timeout))
            assert capture_parent or target.root_window == "Sheet", (
                "A tree-only click must not capture the unchanged parent"
            )
            if failure in ("image", "both"):
                raise TimeoutError("Popup screenshot unavailable")
            buffer = BytesIO()
            color = "#22bb44"
            if image_action_chain:
                if self.writes == 0:
                    color = "#eeeeee"
                elif self.writes > 2:
                    color = "#aa1199"
            with Image.new("RGB", (20, 10), color) as image:
                image.save(buffer, format="PNG")
            png = decode_capture(
                {
                    "id": "popup-capture" if target.root_window == "Sheet" else "parent-capture",
                    "kind": "window",
                    "scope": target.surface,
                    "startedAt": 1,
                    "completedAt": 2,
                    "width": 20,
                    "height": 10,
                    "png": base64.b64encode(buffer.getvalue()).decode(),
                },
                "window",
            )
            return {
                "image": png,
                "observed": {},
                "coordinates": {"nativeSpace": "screen", "toNative": (1, 0, 0, 1, 0, 0)},
            }

    port = Port()
    controller = session_controller(port)
    app = App(
        controller,
        {
            "selector": "application",
            "_nativeState": AppState("application", running=RunningApplication("application", "Fixture", "session")),
        },
        _internal=True,
    )

    async def dispatch(intent, target, *args, **kwargs):
        port.trace.append(("write", target.root_window, target.node))
        if image_action_chain:
            assert target.root_window == "A"
            port.writes += 1
            port.partial = True
            return {"target": "Fixture window", "status": "dispatched", "detail": "FIXTURE_DISPATCHED"}
        if transient:
            assert target.root_window == "A" and target.node == "add"
            if port.fail_next_write:
                raise ComputerUseError(
                    {
                        "code": "input_unavailable",
                        "effect": "none",
                        "target": "Add application",
                        "detail": "Write was refused",
                        "next": "observe the current window",
                    }
                )
            port.writes += 1
            port.popup_visible = not port.popup_visible
            detail = "POPUP_OPEN_DISPATCHED" if port.popup_visible else "POPUP_DISMISS_DISPATCHED"
            return {"target": "Add application", "status": "dispatched", "detail": detail}
        assert not port.clicked, "Observation recovery must never replay input"
        assert target.root_window == "A" and target.node == "add"
        port.clicked = True
        return {"target": "Add application", "status": "dispatched", "detail": "ADD_DISPATCHED_ONCE"}

    controller.engine.execute = dispatch
    controller.engine.execute_in_call = dispatch
    return SimpleNamespace(app=app, port=port, controller=controller, observation_data=observation_data)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
@pytest.mark.parametrize("failure", [None, "tree", "image", "both", "directory"])
async def test_one_public_click_delivers_late_popup_without_model_reread(tmp_path, failure):
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "computer_use_mcp"],
        cwd=Path(__file__).resolve().parents[3],
        env={**os.environ, "COMPUTER_USE_LOG_DIR": str(tmp_path)},
    )
    async with (
        stdio_client(params) as (read, write),
        ClientSession(read, write, read_timeout_seconds=timedelta(seconds=20)) as client,
    ):
        await client.initialize()

        async def call(code):
            result = await client.call_tool("computer_use", {"code": code})
            text = "\n".join(block.text for block in result.content if block.type == "text")
            assert not result.isError, text
            return result, text

        _, initial = await call(
            inspect.getsource(popup_fixture) + f"\nglobals().update(vars(popup_fixture({failure!r})))\napp.read()"
        )
        assert initial.count("Unchanged parent control") == 1
        match = re.search(r"(\d+) button Add application", initial)
        assert match is not None, initial
        # No explicit read, private collector call, or manually published observation.
        result, text = await call(f"port.trace.clear()\nclicked = app.element({match[1]}).click()")
        assert text.count("Action [dispatched]") == 1, text
        assert "ADD_DISPATCHED_ONCE" in text
        meta = result.meta["computer-use"]
        step, = meta["progress"]["steps"]
        receipt, = meta["progress"]["receipts"]
        assert receipt["step"] == step["number"] and receipt["target"] == f"Window 0 / Element {match[1]}"
        assert step["outcome"] == "dispatched" and step["observationStatus"] == "partial"
        assert any(
            item.get("capturedAfterAction") == receipt["number"]
            and item["index"] in receipt["deliveredBlocks"]
            and "Open application" in result.content[item["index"]].text
            for item in meta["observationBlocks"]
        )
        assert "Open application" in text
        assert "Unchanged parent control" not in text  # The parent retains its delivered diff baseline.
        assert "unrelated AXError -25202" in text
        if failure == "directory":
            assert "Optional popup directory recheck failed" in text
        assert ("Search applications" in text) == (failure not in ("tree", "both")), text
        assert all(block.type != "image" for block in result.content)

        # Inspect acknowledgements only after the previous tool result reached
        # the client. Capturing a component must not itself count as delivery.
        await call(
            "assert [entry for entry in port.trace if entry[0] == 'write'] == [('write', 'A', 'add')], port.trace\n"
            "assert port.trace.count(('tree', 'A')) == 1, port.trace\n"
            "assert port.trace.count(('tree', 'Sheet')) == 1, port.trace\n"
            "assert not any(entry[0] == 'image' for entry in port.trace), port.trace\n"
            "assert ('directory', False) in port.trace and ('directory', True) in port.trace, port.trace\n"
            "assert port.opened == port.finished, (port.opened, port.finished)\n"
            "assert all(0 < ms <= 5000 for _, ms in port.suffix_budgets), port.suffix_budgets\n"
            "assert all(ms <= 2000 for component, ms in port.suffix_budgets if component == 'tree:Sheet')\n"
            "assert clicked.status == 'dispatched', clicked\n"
            "assert clicked.observation_status == 'partial', clicked.observation_status\n"
            "coverage = {item['window']: item for item in observation_data(clicked.observation)['window_coverage']}\n"
            "assert coverage['Sheet']['requested'] == ('tree',), coverage\n"
            f"assert coverage['Sheet']['delivered'] == {() if failure in ('tree', 'both') else ('tree',)!r}, coverage\n"
            "assert set(coverage['Sheet']['included']) == set(coverage['Sheet']['delivered']), coverage\n"
            "assert coverage['A']['delivered'] == ('tree',), coverage\n"
        )
        if failure not in ("tree", "both"):
            popup_ref = re.search(r"(\d+) [^\n]*Search applications", text)
            assert popup_ref is not None, text
            await call(
                f"search = app.element({popup_ref[1]})\n"
                "assert search._snapshot['binding'].root_window == 'Sheet'\n"
                "assert search._snapshot['binding'].node == 'search'\n"
            )


def test_scope_managed_read_defers_display_without_duplicate_parent_projection(monkeypatch):
    """Preview the new popup, then prepare both current trees after acquisition."""
    from computer_use.interaction.read.accessibility.preparation import PrepareSnapshotPipeline
    from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot

    fixture = popup_fixture()
    initial = fixture.app.read()
    add = re.search(r"(\d+) button Add application", initial.text)
    assert add is not None
    prepare = PrepareSnapshotPipeline.run
    preview = NativeSnapshot.preview_tokens

    def trace_prepare(pipeline, request, *args, **kwargs):
        fixture.port.trace.append(("prepare", request.snapshot.capture.source_tokens[0], request.public_api))
        return prepare(pipeline, request, *args, **kwargs)

    def trace_preview(snapshot, *args, **kwargs):
        fixture.port.trace.append(("preview", snapshot.capture.source_tokens[0]))
        return preview(snapshot, *args, **kwargs)

    monkeypatch.setattr(PrepareSnapshotPipeline, "run", trace_prepare)
    monkeypatch.setattr(NativeSnapshot, "preview_tokens", trace_preview)
    fixture.port.trace.clear()
    clicked = fixture.app.element(int(add[1])).click()
    assert "Search applications" in clicked.observation.text
    assert "Unchanged parent control" in clicked.observation.text
    trace = fixture.port.trace
    # The parent has no new objects. The popup still needs visible-first
    # allocation, and both current captures need their own public projection.
    assert ("preview", "node:A") not in trace, trace
    assert trace.count(("preview", "node:Sheet")) == 1, trace
    for root in ("node:A", "node:Sheet"):
        assert trace.count(("prepare", root, True)) == 1, trace
        assert ("prepare", root, False) not in trace, trace
    last_capture = max(index for index, entry in enumerate(trace) if entry[0] in ("tree", "image"))
    first_projection = next(index for index, entry in enumerate(trace) if entry[0] == "prepare" and entry[2])
    assert first_projection > last_capture, trace
    popup_ref = re.search(r"(\d+) [^\n]*Search applications", clicked.observation.text)
    assert popup_ref is not None
    search = fixture.app.element(int(popup_ref[1]))
    assert (search._snapshot["binding"].root_window, search._snapshot["binding"].node) == ("Sheet", "search")


@pytest.mark.anyio
@pytest.mark.parametrize(
    "case",
    [
        "dismissed",
        "consumed",
        "partial",
        "printed",
        "image",
        "explicit",
        "full",
        "refused",
        "reappeared",
        "replaced",
    ],
)
async def test_same_call_transient_window_delivery(tmp_path, case):
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "computer_use_mcp"],
        cwd=Path(__file__).resolve().parents[3],
        env={**os.environ, "COMPUTER_USE_LOG_DIR": str(tmp_path)},
    )
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()

        async def call(code):
            reply = await client.call_tool("computer_use", {"code": code})
            text = "\n".join(block.text for block in reply.content if block.type == "text")
            assert not reply.isError, text
            return reply, text

        _, initial = await call(
            inspect.getsource(popup_fixture) + "\nglobals().update(vars(popup_fixture(transient=True)))\napp.read()"
        )
        add = re.search(r"(\d+) button Add application", initial)
        assert add is not None
        before_close = {
            "partial": "port.partial = True",
            "printed": "print(opened.observation)",
            "image": "print_image(app.read(view='both', window=popup).screenshot)",
            "explicit": "app.read(view='both', window=popup)",
            "full": "app.read(view='both', window=popup, full=True)",
        }.get(case, "")
        after_close = {
            "refused": (
                "from computer_use.errors import ComputerUseError\n"
                "port.fail_next_write = True\ntry: button.click()\nexcept ComputerUseError: pass"
            ),
            "reappeared": "button.click()",
            "replaced": "port.version = 2\nbutton.click()",
        }.get(case, "")
        select_popup = "" if case == "dismissed" else (
            "popup = next(info.id for info in opened.choices if info.title == 'Open application')\n"
        )
        reply, text = await call(
            f"button = app.element({add[1]})\n"
            "opened = button.click()\n"
            f"{select_popup}"
            f"{before_close}\n"
            "closed = button.click()\n"
            f"{after_close}"
        )
        images = [block for block in reply.content if block.type == "image"]
        assert text.index("POPUP_OPEN_DISPATCHED") < text.index("POPUP_DISMISS_DISPATCHED")
        if case == "dismissed":
            assert "Search applications" not in text and not images
            assert "absent from the latest complete application observation" not in text
            await call(
                "assert opened.observation is None and opened.observation_status == 'not_requested'\n"
                "assert ('tree', 'Sheet') not in port.trace, port.trace\n"
                "assert closed.observation is not None"
            )
        elif case == "consumed":
            assert not images, text
            assert "Search applications" not in text
            note = "absent from the latest complete application observation"
            assert text.index("POPUP_OPEN_DISPATCHED") < text.index(note) < text.index("POPUP_DISMISS_DISPATCHED")
            await call(
                "from computer_use.session.interfaces import WindowLifetime\n"
                "coverage = observation_data(opened.observation)['window_coverage']\n"
                "assert [row['delivered'] for row in coverage] == [()], coverage\n"
                "assert opened.observation.screenshot is None\n"
                "assert 'Search applications' in opened.observation.text\n"
                "assert any(item.identity.window == 'Sheet' and item.lifetime is WindowLifetime.RETAINED "
                "for item in app._instance.evidence.values())"
            )
        else:
            assert bool(images) == (case in ("image", "explicit", "full")), text
            assert "Search applications" in text
            assert "absent from the latest complete application observation" not in text


@pytest.mark.parametrize("isolated", [False, True])
def test_combined_read_delivers_reference_free_text_when_image_connection_retires(isolated, native_read):
    from computer_use.errors import ComputerUseError
    from computer_use.session.observation_data import observation_data

    fixture = popup_fixture(capture_parent=True)
    if isolated:
        fixture.port.capabilities.add("nativeReadIsolation")

    async def lose_capture(*args, **kwargs):
        fixture.port.connection.session_identity = None
        raise ComputerUseError({
            "code": "execution_failed", "effect": "none", "target": "capture",
            "detail": "window capture connection interrupted",
        })

    fixture.port.capture = lose_capture
    result = fixture.app.read(view="both")
    assert "Accessibility" in result.text and "window capture connection interrupted" in result.text
    assert "references expired" in result.text.lower() and result.screenshot is None
    data = observation_data(result)
    assert not data["refs"] and not data["windows"]


def test_separate_reads_do_not_share_partial_text_on_the_same_native_error(native_read):
    from computer_use.errors import ComputerUseError

    failure = ComputerUseError({
        "code": "execution_failed", "effect": "none", "target": "native", "detail": "connection interrupted",
    })
    first = popup_fixture(capture_parent=True)
    second = popup_fixture(capture_parent=True)

    async def lose_image(*args, **kwargs):
        first.port.connection.session_identity = None
        raise failure

    async def lose_directory(*args, **kwargs):
        second.port.connection.session_identity = None
        raise failure

    first.port.capture = lose_image
    second.port.directory = lose_directory
    assert "Add application" in first.app.read(view="both").text
    with pytest.raises(ComputerUseError) as next_read:
        second.app.read(view="both")
    assert next_read.value is failure


@pytest.mark.parametrize(("view", "code"), [("image", "execution_failed"), ("both", "cancelled"), ("both", "permission_denied")])
def test_retired_capture_without_deliverable_history_keeps_its_failure(view, code, native_read):
    from computer_use.errors import ComputerUseError
    fixture = popup_fixture(capture_parent=True)

    async def stop(*args, **kwargs):
        fixture.port.connection.session_identity = None
        raise ComputerUseError({"code": code, "effect": "none", "target": "capture", "detail": "capture stopped"})

    fixture.port.capture = stop
    with pytest.raises(ComputerUseError) as error:
        fixture.app.read(view=view)
    assert error.value.code == code


def test_local_image_failure_keeps_the_delivered_element_binding(native_read):
    fixture = popup_fixture(failure="image", capture_parent=True)
    result = fixture.app.read(view="both")
    assert "Add application" in result.text and "Popup screenshot unavailable" in result.text
    ref = re.search(r"(\d+) button Add application", result.text)
    assert ref is not None
    fixture.app.element(int(ref[1])).click()
    assert ("write", "A", "add") in fixture.port.trace


@pytest.mark.parametrize("late", [False, True])
@pytest.mark.parametrize("fixed", [False, True])
@pytest.mark.parametrize("view", ["tree", "both"])
def test_one_collection_satisfies_explicit_read_and_still_discovers_popup(late, fixed, view):
    from computer_use.client.execution import execution_scope

    fixture = popup_fixture(transient=not late, capture_parent=view == "both")
    app, port = fixture.app, fixture.port
    initial = app.read()
    add = re.search(r"(\d+) button Add application", initial.text)
    assert add is not None
    parent = next(ref for ref, key in app._instance.windows.items() if key == "A")
    port.trace.clear()
    with execution_scope(app._executor):
        action = app.element(int(add[1])).click()
        requested = app.read(view=view, full=True, window=parent if fixed else None)
    assert port.trace.count(("write", "A", "add")) == 1, port.trace
    assert port.trace.count(("tree", "Sheet")) == 1, port.trace
    assert port.trace.count(("tree", "A")) <= 1, port.trace
    assert "Search applications" in action.observation.text
    assert any(item.title == "Open application" for item in action.choices)
    if fixed and not late:
        assert "Unchanged parent control" in requested.text
        assert "Search applications" not in requested.text
        assert "Unchanged parent control" not in action.observation.text
    if view == "both":
        assert requested.screenshot
    assert port.opened == port.finished


@pytest.mark.parametrize("fixed", [True, False])
def test_image_only_read_and_automatic_text_keep_their_own_components(fixed, monkeypatch):
    from computer_use.client.execution import execution_scope
    from computer_use.native.queries import reading_write_result

    fixture = popup_fixture(capture_parent=True, image_action_chain=True)
    app, port = fixture.app, fixture.port
    initial = app.read()
    add = int(re.search(r"(\d+) button Add application", initial.text)[1])
    port.trace.clear()
    original = port.nodes
    profile = []

    async def nodes(*args, **kwargs):
        profile.append(reading_write_result.get())
        return await original(*args, **kwargs)

    monkeypatch.setattr(port, "nodes", nodes)
    with execution_scope(app._executor):
        step = app.element(add).click()
        explicit = app.read(view="image", window=0 if fixed else None)
    assert port.trace.count(("image", "A")) == 1, port.trace
    assert port.trace.count(("tree", "A")) == 1, port.trace
    assert profile == [True]
    assert explicit.screenshot and "Unchanged parent control" not in explicit.text
    assert "Unchanged parent control" in step.observation.text
    assert not step.observation.screenshot
    assert port.opened == port.finished


def test_retained_points_do_not_require_images_between_clicks(native_read):
    from computer_use.client.execution import execution_scope

    fixture = popup_fixture(capture_parent=True, image_action_chain=True)
    app, port = fixture.app, fixture.port
    app.read(view="both")
    point = app.point((4, 4), window=0)
    port.trace.clear()
    with execution_scope(app._executor):
        first = app.click(at=point, window=0)
        second = app.click(at=point, window=0)
        final = app.read(window=0, view="both")
    assert first.observation is None and first.observation_status == "not_requested"
    assert second.observation is final
    assert port.writes == 2
    assert port.trace.count(("image", "A")) == 1
    assert port.trace.count(("tree", "A")) == 1, port.trace
    assert port.opened == port.finished


@pytest.mark.anyio
@pytest.mark.parametrize("window", [None, 0])
async def test_mcp_modal_receiver_can_take_the_next_key_before_the_script_returns(tmp_path, window):
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "computer_use_mcp"],
        cwd=Path(__file__).resolve().parents[3],
        env={**os.environ, "COMPUTER_USE_LOG_DIR": str(tmp_path)},
    )
    async with (
        stdio_client(params) as (read, write),
        ClientSession(read, write, read_timeout_seconds=timedelta(seconds=20)) as client,
    ):
        await client.initialize()
        setup = inspect.getsource(popup_fixture) + """
globals().update(vars(popup_fixture()))
app.read()
"""
        initial = await client.call_tool("computer_use", {"code": setup})
        text = "\n".join(x.text for x in initial.content if x.type == "text")
        number = re.search(r"(\d+) button Add application", text)[1]
        script = f"""
actual = controller.engine.execute
async def accept(intent, target, *args, **kwargs):
    if intent.kind == 'click':
        result = await actual(intent, target, *args, **kwargs)
        port.popup_visible = True
        return result
    print('key target', target.root_window)
    return dict(target='key', status='dispatched', detail='KEY_DISPATCHED_ONCE')
controller.engine.execute = controller.engine.execute_in_call = accept
app.element({number}).click()
app.press_key("Escape", window={window!r})
"""
        result = await client.call_tool("computer_use", {"code": script})
        text = "\n".join(x.text for x in result.content if x.type == "text")
        assert not result.isError, text
        assert "key target Sheet" in text, text
        assert result.meta["computer-use"]["progress"]["receiptCount"] == 2


def test_optional_automatic_projection_cannot_cancel_the_requested_image(monkeypatch):
    from computer_use.client.execution import execution_scope
    from computer_use.interaction.read.views.pipeline import InterfaceReadPipeline

    fixture = popup_fixture(capture_parent=True, image_action_chain=True)
    app, port = fixture.app, fixture.port
    add = int(re.search(r"(\d+) button Add application", app.read().text)[1])
    present = InterfaceReadPipeline.present

    async def render(self, owner, request, *args):
        if request.view == "tree":
            raise TimeoutError("Automatic text unavailable")
        return await present(self, owner, request, *args)

    monkeypatch.setattr(InterfaceReadPipeline, "present", render)
    port.trace.clear()
    with execution_scope(app._executor):
        step = app.element(add).click()
        image = app.read(window=0, view="image")
    assert image.screenshot
    assert step.status == "dispatched"
    assert step.observation_status == "unavailable"
    assert step.observation_error.code == "observation_timeout"
    assert "Automatic text unavailable" in step.observation_error.detail
    assert port.trace.count(("image", "A")) == port.trace.count(("tree", "A")) == 1
    assert port.opened == port.finished


@pytest.mark.parametrize("view", ["tree", "both", "image"])
def test_explicit_parent_does_not_upgrade_automatic_only_popup_to_selected_text_or_pixels(view, monkeypatch):
    from computer_use.client.execution import execution_scope
    from computer_use.native.queries import reading_write_result

    fixture = popup_fixture(capture_parent=True, transient=True)
    app, port = fixture.app, fixture.port
    add = int(re.search(r"(\d+) button Add application", app.read().text)[1])
    original = port.nodes
    profiles = []

    async def nodes(token, target, *args, **kwargs):
        profiles.append((target.root_window, reading_write_result.get()))
        return await original(token, target, *args, **kwargs)

    monkeypatch.setattr(port, "nodes", nodes)
    port.trace.clear()
    with execution_scope(app._executor):
        opened = app.element(add).click()
        principal = app.read(view=view, full=True, window=0)
    assert bool(principal.screenshot) == (view != "tree")
    assert "Search applications" not in principal.text
    assert "Search applications" in opened.observation.text
    assert ("Sheet", True) in profiles and ("Sheet", False) not in profiles
    assert ("A", view == "image") in profiles
    assert ("image", "Sheet") not in port.trace
    assert port.opened == port.finished
