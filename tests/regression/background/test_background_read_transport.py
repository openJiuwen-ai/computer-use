# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
import json
from copy import deepcopy

import pytest
from computer_use import diagnostics
from computer_use.native import connection as transport
from computer_use.native.contracts import Binding, HostPolicy
from computer_use.native.queries import write_result_observation
from computer_use.native.transport import ConnectionPort


def _observation(platform="macos"):
    def string(value):
        return {"nativeType": "CFString", "data": value}

    source, element, role_key, role, title_key = {
        "macos": ("macos.ax", "AXUIElement", "AXRole", "AXWindow", "AXTitle"),
        "windows": ("windows.uia", "UIAElement", "ControlType", "ControlType.Window", "Name"),
        "linux": ("linux.atspi", "Accessible", "role", "frame", "name"),
    }[platform]
    return {
        "kind": "observation",
        "session": "session",
        "platform": platform,
        "roots": ["root"],
        "nodes": [
            {
                "id": "root",
                "kind": "element",
                "nativeType": element,
                "source": source,
                "properties": [
                    {"key": [source, role_key], "value": string(role)},
                    {"key": [source, title_key], "value": string("Settings")},
                ],
            }
        ],
        "read": {
            "intervalNs": [0, 1000000],
            "details": [["surface", string("surface")], ["observation_id", string("capture")]],
        },
    }


class ReplyConnection(transport.Connection):
    def __init__(self, payload, *, platform="macos", wrong_request=False):
        self.invalidated = False
        super().__init__(self._invalidate)
        self._hello = {
            "version": 6,
            "session": "session",
            "platform": platform,
            "maxTimeoutMs": 30000,
            "capabilities": ("nativeOperations", "nativeUnitReadinessV2"),
        }
        self.payload = payload
        self.wrong_request = wrong_request
        self.sent = []

    def _invalidate(self):
        self.invalidated = True

    async def _connect(self, deadline=None):
        return None

    def _write(self, value):
        self.sent.append(value)
        response = dict(
            version=value["version"], session=value["session"], id=value["id"] + self.wrong_request, **self.payload
        )
        line = json.dumps(response, ensure_ascii=True).encode() + b"\r\n"
        split = len(line) // 2
        self._receive(line[:split])
        self._receive(line[split:])


@pytest.mark.parametrize(
    ("requested", "prepared"), [(True, True), (True, False), (True, None), (False, None)],
)
def test_window_visibility_begin_result_reaches_read_lease(requested, prepared):
    class BeginConnection(ReplyConnection):
        def _write(self, value):
            if value["method"] == "begin":
                assert value["params"]["intent"]["parameters"] == ({"windowVisibility": True} if requested else {})
                result = {"operation": "read-operation", "target": value["params"]["target"], "remainingMs": 2000}
                if prepared is not None:
                    result["windowVisibilityPrepared"] = prepared
            else:
                assert value["method"] == "finish"
                assert value["params"] == {"operation": "read-operation"}
                result = {"cleanup": "complete"}
            self.payload = {"result": result}
            super()._write(value)

    async def run():
        connection = BeginConnection(None)
        port = ConnectionPort(connection, HostPolicy())
        target = Binding("session", "application", "window", "surface")
        async with port.calls.open(target, 2000, window_visibility=requested) as lease:
            assert lease.window_visibility_prepared is prepared
            assert lease.bounded(1000).window_visibility_prepared is prepared
        assert [request["method"] for request in connection.sent] == ["begin", "finish"]
        assert not port.calls.retired

    asyncio.run(run())


def test_foreground_uia_tree_uses_only_its_negotiated_window_options(native_read):
    async def run():
        connection = ReplyConnection({"result": _observation("windows")}, platform="windows")
        connection._hello["capabilities"] += ("nativeStrictWindowRead", "nativeUiaReadV2")
        port = ConnectionPort(connection, HostPolicy())
        port._operations["operation"] = (connection.session_identity, None)
        target = Binding("session", None, None, "surface", node="root")

        async def sample():
            await port.nodes(
                "operation", target, ["ControlType", "Name"], 20, 10, 30000, scope_kind="window",
                strict_window=True, visible_only=True,
            )

        with pytest.raises(ValueError, match="foreground tree"):
            await sample()
        connection._hello["capabilities"] += ("nativeForegroundUiaV1",)
        await sample()
        query = connection.sent[0]["params"]["query"]
        assert query["strictWindow"] is query["visibleOnly"] is True
        assert not {"viewportFeedback", "focusedElement", "actionDetail"} & query.keys()

    asyncio.run(run())


@pytest.mark.parametrize("feedback", [True, False])
def test_only_automatic_foreground_feedback_can_limit_unfocused_outlines(native_read, feedback):
    async def run():
        connection = ReplyConnection({"result": _observation()})
        connection._hello["capabilities"] += ("nativeForegroundTreeV1", "nativeFocusedReadV1", "nativeQueryActionProfile")
        if feedback:
            connection._hello["capabilities"] += ("nativeViewportFeedbackV1",)
        port = ConnectionPort(connection, HostPolicy())
        port._operations["operation"] = (connection.session_identity, None)
        target = Binding("session", None, None, "surface", node="root")

        async def sample():
            await port.nodes(
                "operation", target, ["AXRole"], 1, 0, 30000, scope_kind="window", focused_element=True,
                action_detail="none", visible_only=True,
            )

        with write_result_observation():
            await sample()
        await sample()
        related, caller = (message["params"]["query"] for message in connection.sent)
        assert caller["visibleOnly"] is True
        assert "viewportFeedback" not in caller
        assert related == {**caller, **({"viewportFeedback": True} if feedback else {})}

    asyncio.run(run())


@pytest.mark.parametrize("supports_preservation", [False, True])
def test_related_read_preserves_refresh_without_changing_focus_facts(native_read, supports_preservation):
    async def run():
        connection = ReplyConnection({"result": _observation()})
        connection._hello["capabilities"] += ("nativeFocusedReadV1",)
        if supports_preservation:
            connection._hello["capabilities"] += ("nativePreservedWindowReadRefresh",)
        port = ConnectionPort(connection, HostPolicy())
        port._operations["operation"] = (connection.session_identity, None)
        target = Binding("session", None, None, "surface", node="root")

        async def read():
            await port.nodes("operation", target, ["AXRole"], 1, 0, 30000, scope_kind="window", focused_element=True)

        with pytest.raises(RuntimeError, match="receipt read failed"), write_result_observation():
            await read()
            raise RuntimeError("receipt read failed")
        await read()
        related, caller = (message["params"]["query"] for message in connection.sent)
        assert related == {**caller, **({"preserveWindowReadRefresh": True} if supports_preservation else {})}
        assert caller["focusedElement"] is True
        assert "preserveWindowReadRefresh" not in caller

    asyncio.run(run())


@pytest.mark.parametrize(
    ("semantic_url", "replace_nodes", "expected"),
    [
        (True, False, {"name": "Settings", "url": "file:///custom/item%20one"}),
        (True, True, {"name": "Replacement", "url": "file:///custom/item%20one"}),
        (False, True, {"name": "Settings"}),
    ],
)
def test_ax_read_preserves_ordinary_diagnostic_edits(native_read, semantic_url, replace_nodes, expected):
    observation = _observation()
    if semantic_url:
        observation["nodes"][0]["properties"].append({
            "key": ["macos.ax", "AXURL"],
            "value": {
                "nativeType": "CFURL",
                "data": "../item%20one",
                "metadata": [["base", {"nativeType": "CFURL", "data": "file:///tmp/parent/"}]],
            },
        })

    edited = []

    def edit(event):
        if event["kind"] != "command_end" or event["method"] != "inspect":
            return
        result = event["result"]
        if replace_nodes:
            result["nodes"] = deepcopy(result["nodes"])
            result["nodes"][0]["properties"][1]["value"]["data"] = "Replacement"
        if semantic_url:
            url = result["nodes"][0]["properties"][-1]["value"]
            url["metadata"][0][1]["data"] = "file:///custom/base/"
        edited.append(True)

    async def run():
        connection = ReplyConnection({"result": observation})
        port = ConnectionPort(connection, HostPolicy())
        port._operations["operation"] = (connection.session_identity, None)
        target = Binding("session", None, None, "surface", node="root")
        diagnostics.set_diagnostic_handler(edit)
        try:
            result = await port.nodes(
                "operation", target, ["AXRole", "AXTitle", "AXURL"], 1, 0, 30000, scope_kind="window",
            )
            assert result.capture.node_view("root", ["name", "url"]) == expected
            assert result.capture.source_tokens == ["root"]
            assert edited == [True]
        finally:
            diagnostics.set_diagnostic_handler(None)

    asyncio.run(run())


@pytest.mark.parametrize("prepared", [True, False])
def test_element_visibility_uses_one_read_lease_even_without_a_stream(monkeypatch, prepared):
    from computer_use.interaction.read.acquisition.reader import NativeReader

    class ElementConnection(ReplyConnection):
        def _write(self, value):
            if value["method"] == "begin":
                params = value["params"]
                assert params["target"]["node"] == "status"
                assert params["intent"] == {"kind": "read", "parameters": {"windowVisibility": True}}
                result = {
                    "operation": "status-read", "target": params["target"],
                    "remainingMs": 2000, "windowVisibilityPrepared": prepared,
                }
            else:
                assert value["method"] == "finish" and value["params"] == {"operation": "status-read"}
                result = {"cleanup": "complete"}
            self.payload = {"result": result}
            super()._write(value)

    async def collect(reader, lease, **kwargs):
        assert lease.target == target and lease.window_visibility_prepared is prepared
        assert kwargs["text_page"] and kwargs["strict_window"] and kwargs["max_nodes"] == 1
        return "Saved #1"

    monkeypatch.setattr(NativeReader, "collect", collect)
    connection = ElementConnection(None)
    reader = NativeReader(ConnectionPort(connection, HostPolicy()))
    target = Binding("session", "app", "window", "surface", "status")
    result = asyncio.run(reader.read(target, text_page=True, max_nodes=1, strict_window=True, window_visibility=True))
    assert result == "Saved #1"
    assert [call["method"] for call in connection.sent] == ["begin", "finish"]


@pytest.mark.parametrize(
    ("platform", "advertised", "tree", "image", "scheduled"),
    [
        ("macos", True, True, True, True),
        ("macos", True, True, False, False),
        ("macos", True, False, True, False),
        ("macos", False, True, True, False),
        ("macos", "no_capture", True, True, False),
        ("macos", "isolated", True, True, False),
        ("linux", True, True, True, False),
        ("windows", True, True, True, False),
    ],
)
@pytest.mark.parametrize("visibility", [False, True])
def test_fixed_image_catalogue_starts_only_with_explicit_tree_and_pixels(
    platform, advertised, tree, image, scheduled, visibility,
):
    from types import SimpleNamespace

    from computer_use.interaction.read.acquisition.components.helpers import native_lease
    from computer_use.interaction.read.acquisition.components.model import ComponentRequest
    from computer_use.interaction.read.views.window_reader import WindowReader

    class WindowConnection(ReplyConnection):
        def _write(self, value):
            if value["method"] == "begin":
                result = {"operation": "observe", "target": value["params"]["target"], "remainingMs": 2000}
                if visibility:
                    result["windowVisibilityPrepared"] = True
            else:
                assert value["method"] == "finish"
                result = {"cleanup": "complete"}
            self.payload = {"result": result}
            super()._write(value)

    connection = WindowConnection({}, platform=platform)
    if advertised != "no_capture":
        connection._hello["capabilities"] += ("nativeCapture",)
    if advertised == "isolated":
        connection._hello["capabilities"] += ("nativeReadIsolation",)
    if advertised:
        connection._hello["capabilities"] += ("nativeWindowCaptureCatalogueV1",)
    port = ConnectionPort(connection, HostPolicy())
    target = Binding("session", "app", "root", "surface", node="window")
    request = ComponentRequest(target, {}, include_image=image, include_tree=tree, image_if_sparse=not image)

    async def observe():
        if visibility:
            # Explicit windows reuse their visibility lease for *both* components.
            # App reads enter through the component scope below.
            calls = []

            async def collect(lease, **options):
                calls.append(("tree" if options else "image", lease.token, lease.window_visibility_prepared))

            provider = SimpleNamespace(collect=collect)
            reader = WindowReader(SimpleNamespace(port=port, reader=SimpleNamespace(reader=provider, images=provider)))
            ui = SimpleNamespace(_instance=SimpleNamespace(directory={"session": "session"}))
            item = {"instance": "app", "window": "root", "surface": "surface", "node": "window"}
            view = "both" if tree and image else "tree" if tree else "image"
            await reader.member(ui, item, view, window_visibility=True)
            assert calls == [(name, "observe", True) for name in ("tree", "image") if view in (name, "both")]
            return
        with port.calls.claim(2000) as remaining:
            lease = native_lease(SimpleNamespace(port=port))
            async with lease(request, SimpleNamespace(remaining=remaining)) as observed:
                assert observed.read.token == "observe"

    asyncio.run(observe())
    assert [entry["method"] for entry in connection.sent] == ["begin", "finish"]
    params = connection.sent[0]["params"]
    assert params["target"]["node"] is None
    expected = {"windowVisibility": True} if visibility else {}
    if scheduled:
        expected["windowCaptureCatalogue"] = True
    assert params["intent"] == {"kind": "read", "parameters": expected}
