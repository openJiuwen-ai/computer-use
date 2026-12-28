# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Real typed read captures with controlled window and app event timelines."""

import asyncio
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.interaction.read.accessibility.frame import NativeReadCapture, NativeReadFrame
from computer_use.interaction.read.acquisition.facts import tree_cache
from computer_use.interaction.read.acquisition.facts.refresh import prepare_application
from test_read_rust_transport import _observation
from test_window_event_tree_cache import ROOT, collect

PROVIDERS = {
    "windows": ("Value.Value", "RawViewChildren", "ControlType.Edit"),
    "linux": ("Text.text", "children", "entry"),
    "macos": ("AXValue", "AXChildren", "AXTextField"),
}


def graph(engine, platform, value, version, *, local=False, name="Editor"):
    raw = _observation(platform)
    field, children, role = PROVIDERS[platform]
    root = raw["nodes"][0]
    leaf = _observation(platform)["nodes"][0]
    leaf["id"] = "editor"
    leaf["properties"][0]["value"]["data"] = role
    leaf["properties"][1]["value"]["data"] = name
    leaf["properties"].append({"key": [leaf["source"], field], "value": {"nativeType": "CFString", "data": value}})
    raw["read"]["intervalNs"] = [version * 1000000, (version + 1) * 1000000]
    raw["read"]["details"][1][1]["data"] = f"snapshot:{version}"
    if platform != "macos":
        raw["read"]["details"].append(["change_token", {"nativeType": "CFString", "data": f"sub:{version}"}])
    for node, links in ((root, [{"nativeType": leaf["nativeType"], "data": {"ref": "editor"}}]), (leaf, [])):
        meta = {"relation": True, "certainty": "confirmed", "state": "complete", "total": len(links)}
        node["properties"].append(
            {
                "key": [node["source"], children],
                "value": {"nativeType": "CFArray", "data": {"items": links}},
                "read": {
                    "complete": True,
                    "details": [[k, {"nativeType": "provider", "data": v}] for k, v in meta.items()],
                },
            }
        )
    raw["nodes"] = [leaf] if local else [root, leaf]
    raw["roots"] = ["editor" if local else "root"]
    frame = engine.open_read_frame("json", json.dumps(raw).encode(), 65536)
    return NativeReadCapture(NativeReadFrame(frame).capture("window", []))


@pytest.fixture(autouse=True)
def enable(monkeypatch):
    tree_cache.clear()
    monkeypatch.setenv("COMPUTER_USE_TREE_CACHE", "1")
    monkeypatch.setenv("COMPUTER_USE_TREE_INCREMENTAL", "1")
    yield
    tree_cache.clear()


def value(capture, platform):
    key = PROVIDERS[platform][0]
    return capture.lookup_evidence([key])["nodes"][-1]["values"][key]


@pytest.mark.parametrize("platform", PROVIDERS)
def test_preserves_base_and_refreshes_lookup_and_rendering(native_read, platform):
    base = graph(native_read, platform, "before", 1).capture
    local = graph(native_read, platform, "after", 2, local=True).capture
    expected = graph(native_read, platform, "after", 2).capture
    result = base.refresh_leaf(local, "editor", [PROVIDERS[platform][0]])
    assert result is not None
    assert result.roots == base.roots and result.source_tokens == base.source_tokens
    assert value(result, platform) == "after"
    assert value(base, platform) == "before"
    assert result.node_view("editor") == expected.node_view("editor")
    assert result.interval_ns == (1000000, 3000000)
    assert result.id == "snapshot:2"
    moved = graph(native_read, platform, "after", 2, local=True, name="Other").capture
    assert base.refresh_leaf(moved, "editor", [PROVIDERS[platform][0]]) is None


@pytest.mark.parametrize("platform", ["windows", "linux"])
@pytest.mark.parametrize(
    "case",
    [
        "value",
        "property",
        "ambiguous",
        "structure",
        "racing",
        "unbound",
        "different_token",
        "invalidated",
        "mixed",
        "focus",
    ],
)
def test_window_refresh_requires_stable_single_source(native_read, platform, case):
    base = graph(native_read, platform, "before", 1)
    local = graph(native_read, platform, "after", 3 if case == "different_token" else 2, local=True)
    fallback = graph(native_read, platform, "fallback", 4)
    event = {"reason": "event", "events": ["text"], "sourceNode": "editor", "nextToken": "sub:2"}
    if case in {"property", "ambiguous"}:
        event["events"] = ["property"]
        event["valueSourceNode"] = "editor" if case == "property" else "other"
    if case == "mixed":
        event["events"] = ["text", "property"]
        event["valueSourceNode"] = "editor"
    if case == "focus":
        event["focusSourceNode"] = "another"
    if case == "structure":
        event["events"] = ["structure"]
    if case == "unbound":
        event.pop("sourceNode")
    unchanged = {"reason": "timeout", "events": []}

    async def nodes(operation, target, *args, **kwargs):
        if target.node == "editor":
            if case == "invalidated":
                tree_cache.forget_target(ROOT)
            return local
        return base if port.nodes.await_count == 1 else fallback

    port = SimpleNamespace(
        platform=platform,
        capabilities={"nativeReadEvents"},
        nodes=AsyncMock(side_effect=nodes),
        wait_for_change=AsyncMock(side_effect=[event, event if case == "racing" else unchanged, unchanged]),
    )
    collect(port)
    fresh = collect(port)
    if case in {"value", "property"}:
        assert value(fresh.reply.capture, platform) == "after"
        assert [call.args[1].node for call in port.nodes.await_args_list] == ["root", "editor"]
        assert collect(port).reply is fresh.reply
        assert port.wait_for_change.await_args.args[2] == "sub:2"
    else:
        assert fresh.reply is fallback


@pytest.mark.parametrize("racing", [False, True])
def test_app_refresh_uses_matching_directory_generation(native_read, racing):
    base = graph(native_read, "macos", "before", 1)
    local = graph(native_read, "macos", "after", 2, local=True)
    fallback = graph(native_read, "macos", "fallback", 4)
    old = {"incarnation": "sub", "session": "session", "application": "directory-app", "token": "sub:1"}
    new = {**old, "token": "sub:2"}
    event = {**new, "reason": "event", "events": ["AXValueChanged"], "sourceNode": "editor"}

    @asynccontextmanager
    async def operation(target, remaining):
        yield SimpleNamespace(target=target, token="lease", remaining=remaining)

    port = SimpleNamespace(
        platform="macos",
        capabilities={"nativeAppChangeEvents"},
        nodes=AsyncMock(side_effect=[base, local, fallback]),
        calls=SimpleNamespace(operation=operation),
        app_changes=AsyncMock(side_effect=[event, event if racing else {**new, "reason": "timeout", "events": []}]),
    )
    token = tree_cache.publish(old)
    try:
        collect(port)
        tree_cache.republish(new)
        request = SimpleNamespace(include_tree=True, target=ROOT, limits={})
        asyncio.run(prepare_application(port, request, lambda: 5000))
        fresh = collect(port)
        assert value(fresh.reply.capture, "macos") == ("fallback" if racing else "after")
        assert port.nodes.await_args_list[1].args[1].node == "editor"
    finally:
        tree_cache.release(token)


def test_overlap_and_missing_retained_evidence_are_rejected(native_read, monkeypatch):
    base = graph(native_read, "windows", "before", 2).capture
    overlapping = graph(native_read, "windows", "after", 2, local=True).capture
    assert base.refresh_leaf(overlapping, "editor", ["Value.Value"]) is None
    monkeypatch.setenv("COMPUTER_USE_TREE_INCREMENTAL", "0")
    ordinary = graph(native_read, "windows", "after", 3, local=True).capture
    assert base.refresh_leaf(ordinary, "editor", ["Value.Value"]) is None
