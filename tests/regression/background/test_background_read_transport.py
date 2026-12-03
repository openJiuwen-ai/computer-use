# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
import json
from copy import deepcopy

import pytest
from computer_use import diagnostics
from computer_use.native import connection as transport
from computer_use.native.contracts import Binding, HostPolicy
from computer_use.native.queries import preserve_window_read_refresh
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

        with pytest.raises(RuntimeError, match="receipt read failed"), preserve_window_read_refresh():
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
