# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Negotiated window frames must reach the same Rust reader and diagnostics."""

import asyncio
import base64
import json

import pytest
from computer_use import diagnostics
from computer_use.native.contracts import Binding, HostPolicy
from computer_use.native.transport import ConnectionPort
from unit_tests.test_read_rust_transport import ReplyConnection, _observation


def _line(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, sort_keys=True).encode()


class DeltaConnection(ReplyConnection):
    def __init__(self, *, platform="macos", support=True):
        super().__init__({}, platform=platform)
        self.os_name = platform
        self._hello["capabilities"] += ("nativeFocusedReadV1",)
        if support:
            self._hello["capabilities"] += ("nativeObservationDeltaV1",)
        self.previous = None
        self.patches = 0

    def _write(self, value):
        self.sent.append(value)
        result = _observation(self.os_name)
        title = f"界面 {len(self.sent)}"
        result["nodes"][0]["properties"][1]["value"]["data"] = title
        identity = {"version": value["version"], "session": value["session"], "id": value["id"]}
        full = _line(dict(**identity, result=result))
        base = value["params"]["query"].get("observationBase")
        response = full
        if base and self.previous and base == self.previous[0]:
            old = self.previous[1]
            opening = full.index(b'"nodes"')
            end = full.index(title.encode())
            assert old[opening:end] == full[opening:end]
            patch = {
                "base": base,
                "kind": self.os_name + "ObservationDelta",
                "copies": [[opening, opening, end - opening]],
                "size": len(full),
                "literal": base64.b64encode(full[:opening] + full[end:]).decode(),
            }
            response = _line(dict(**identity, result=patch))
            self.patches += 1
        if base is not None:
            self.previous = value["id"], full
        self._receive(response[:32])
        self._receive(response[32:] + b"\n")


@pytest.mark.parametrize("support", [True, False])
@pytest.mark.parametrize("platform", ["macos", "windows"])
def test_only_negotiated_windows_use_the_last_accepted_base_and_deliver_all_current_fields(native_read, support, platform):
    async def run():
        connection = DeltaConnection(support=support, platform=platform)
        port = ConnectionPort(connection, HostPolicy())
        port._operations["op"] = (connection.session_identity, None)
        target = Binding("session", None, None, "surface", node="root")
        records = []
        diagnostics.set_diagnostic_handler(records.append)
        try:
            for step, whole in enumerate((True, False, True, True), 1):
                fields = ["AXRole", "AXTitle"] if platform == "macos" else ["ControlType", "Name"]
                observation = await port.nodes(
                    "op", target, fields, 2000, 100, 5000, focused_element=whole if platform == "macos" else None,
                    scope_kind="window" if whole else "node",
                )
                assert observation.capture.node_view("root", ["name"]) == {"name": f"界面 {step}"}
                if step == 3:
                    # A driver is free to evict its last reply and send a full one.
                    connection.previous = None
        finally:
            diagnostics.set_diagnostic_handler(None)
        bases = [message["params"]["query"].get("observationBase") for message in connection.sent]
        first, _, third, _ = (message["id"] for message in connection.sent)
        assert bases == ([0, None, first, third] if support else [None] * 4)
        assert connection.patches == int(support)
        assert len(connection.sent) == 4
        replies = [record["result"] for record in records if record["kind"] == "command_end"]
        assert [r["nodes"][0]["properties"][1]["value"]["data"] for r in replies] == [f"界面 {i}" for i in range(1, 5)]

    asyncio.run(run())


@pytest.mark.parametrize("platform", ["macos", "windows"])
def test_focused_probe_cannot_displace_the_window_baseline(native_read, platform):
    async def run():
        connection = DeltaConnection(platform=platform)
        port = ConnectionPort(connection, HostPolicy())
        port._operations["op"] = (connection.session_identity, None)
        target = Binding("session", None, None, "surface", node="root")
        for limit in (2000, 8, 2000):
            await port.nodes(
                "op", target, ["AXRole"] if platform == "macos" else ["Name"], limit, 100, 5000,
                focused_element=True if platform == "macos" else None, scope_kind="window",
            )
        queries = [message["params"]["query"] for message in connection.sent]
        assert "observationBase" not in queries[1]
        assert queries[2]["observationBase"] == connection.sent[0]["id"]

    asyncio.run(run())


@pytest.mark.parametrize(
    "change",
    [
        {"base": 99},
        {"kind": "windowsObservationDelta"},
        {"size": 17 << 20},
        {"size": False},
        {"literal": "!!"},
        {"copies": [[0, -1, 1]]},
        {"copies": [[1, 0, 1]]},
        {"copies": [[0, 0, 1], [0, 0, 1]]},
        {"copies": [[0, 0, 0]]},
        {"copies": [[0, 0, True]]},
        {"copies": [[0, 1, 1]]},
        {"copies": [[0, 0, 1]] * 8193},
    ],
)
def test_invalid_delta_cannot_rebind_a_base_or_expand_past_a_frame(change):
    from computer_use.native.observation_frames import _apply_delta

    patch = {"kind": "macosObservationDelta", "base": 1, "size": 1, "literal": "", "copies": [[0, 0, 1]]}
    with pytest.raises(ValueError):
        _apply_delta({**patch, **change}, (1, b"A"), 1024, "macos")


def test_delta_cannot_change_reply_identity_or_follow_a_new_session():
    from computer_use.native.observation_frames import ObservationFrames

    frames = ObservationFrames()
    target = Binding("session", None, None, "surface", node="root")
    body = _line({"version": 6, "session": "session", "id": 1, "result": _observation()})

    def decode(raw, _):
        return json.loads(raw)

    frames.decoder("macos", target, {}, decode)(body, 10000)
    patch = {
        "kind": "macosObservationDelta",
        "base": 1,
        "size": len(body),
        "literal": "",
        "copies": [[0, 0, len(body)]],
    }
    delta = _line({"version": 6, "session": "session", "id": 2, "result": patch})
    with pytest.raises(ValueError, match="mismatched"):
        frames.decoder("macos", target, {}, decode)(delta, 10000)
    new_query = {}
    other = Binding("different", None, None, "surface", node="root")
    with pytest.raises(ValueError, match="unexpected"):
        frames.decoder("macos", other, new_query, decode)(delta, 10000)
    assert new_query == {"observationBase": 0}
