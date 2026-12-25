# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Single-object text reads through the transport, Rust capture and retained binding."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from types import SimpleNamespace

import pytest
from computer_use.errors import ComputerUseError
from computer_use.interaction.controller import SessionController
from computer_use.interaction.read.acquisition.facts.model import FactReadRequest
from computer_use.interaction.read.acquisition.reader import CapturedField
from computer_use.interaction.read.app import NativeAppReader
from computer_use.interaction.read.element.agent import AgentElementReadPipeline
from computer_use.interaction.read.pages import ContentPages
from computer_use.interaction.read.text.agent import AgentTextReadPipeline
from computer_use.native.contracts import Binding, HostPolicy
from computer_use.native.lifecycle import OperationLease
from computer_use.native.queries import write_result_observation
from computer_use.native.query.read_profile import read_fields
from computer_use.native.semantics import FIELDS
from computer_use.native.transport import ConnectionPort
from computer_use.protocol.execution import decode_inspect_query
from computer_use.session.bindings import SessionBindings
from computer_use.session.cursors import TextCursors
from computer_use.session.operations import cancellation_scope, operation_budget
from computer_use.session.state import AppState
from unit_tests.test_read_rust_transport import ReplyConnection, _observation

FEATURES = (
    "nativeQueryActionProfile",
    "nativeFocusedReadV1",
    "nativeNodePages",
    "nativeNodeDepthBudget",
    "nativeRelationPages",
    "nativeCapturedText",
    "nativeParameterizedText",
    "nativeRawNodeMetadata",
    "nativeAttributeCataloguePool",
    "nativeMenuShortcuts",
    "nativeActuators",
    "nativeTableFacts",
    "nativeBusyFacts",
    "nativeAdvertisedFields",
    "nativeFollowRelations",
    "nativeScroll",
)


def scalar(data):
    return {"nativeType": "nativeScalar", "data": data}


def record(**fields):
    return {"nativeType": "record", "data": {"fields": details(**fields)}}


def array(items):
    return {"nativeType": "CFArray", "data": {"items": items}}


def details(**fields):
    return [[name, scalar(value)] for name, value in fields.items()]


class TextReply(ReplyConnection):
    def __init__(self, variant):
        super().__init__({})
        self._hello["capabilities"] += FEATURES
        self.variant = variant

    def _write(self, value):
        query = value["params"]["query"]
        if query["kind"] == "capturedText":
            page = {"offset": 0, "text": "中😀ABC", "total": 6, "next": None}
            self.payload = {
                "result": {"kind": "capturedText", "session": "session", "textRef": "immutable", "page": page}
            }
            return super()._write(value)

        raw = _observation()
        raw["read"]["details"] = details(surface="surface", observation_id=f"capture-{len(self.sent) + 1}")
        fields = {
            "AXRole": "AXTextField",
            "AXSubrole": "AXSecureTextField" if self.variant == "secure" else "AXTextField",
            "AXIdentifier": "origin",
            "AXTitle": "Field",
            "AXDescription": "Description",
            "AXValue": "中😀ABC" if self.variant == "scalar" else "",
            "AXEditable": True,
            "AXSelectedText": "Different",
        }
        if self.variant == "missing":
            del fields["AXValue"]
        if self.variant == "paged":
            fields["AXValue"] = "中"
        if self.variant == "container":
            fields.update(AXRole="AXGroup", AXEditable=False, AXValue="中😀ABC", **{"settable.AXSelectedText": True})
        properties = [
            {"key": ["macos.ax", name], "value": scalar(fields[name])} for name in query["fields"] if name in fields
        ]
        if self.variant == "paged":
            source = next(row for row in properties if row["key"][1] == "AXValue")
            source["read"] = {
                "complete": False,
                "issues": [{"reason": "truncated", "continuation": record(textRef="immutable", totalUnits=6)}],
            }
        if self.variant in {"range", "secure", "changed"} and query.get("textContent"):
            properties.append(
                {
                    "key": ["macos.ax", "AXStringForRange"],
                    "value": scalar("中😀ABC"),
                    "arguments": [record(location=0, length=6)],
                    "read": {
                        "complete": True,
                        "api": "AXUIElementCopyParameterizedAttributeValue",
                        "details": details(
                            character_count_before=6,
                            character_count_after=2 if self.variant == "changed" else 6,
                            character_count_before_status=0,
                            character_count_after_status=0,
                            native_status=0,
                        ),
                    },
                }
            )
        full = query.get("actionDetail") != "none"
        properties.append(
            {
                "key": ["toolkit", "actions"],
                "value": array([record(name="AXPress")] if full else []),
                "read": {"complete": full, "details": details(state="complete" if full else "not_read")},
            }
        )
        for name in query.get("followRelations", []):
            properties.append(
                {
                    "key": ["macos.ax", name],
                    "value": array([]),
                    "read": {
                        "complete": True,
                        "details": details(relation=True, state="complete", certainty="confirmed", total=0),
                    },
                }
            )
        if self.variant == "container":
            properties.append(
                {
                    "key": ["macos.ax", "AXChildren"],
                    "value": array([]),
                    "read": {
                        "complete": False,
                        "details": details(
                            relation=True, state="partial", certainty="confirmed", total=3, cursor="children"
                        ),
                    },
                }
            )
        raw["nodes"][0]["properties"] = None if self.variant == "unconfirmed" else properties
        relations = [scalar(item) for item in query.get("followRelations", [])]
        raw["read"]["details"].append(["requested_relations", array(relations)])
        self.payload = {"result": raw}
        super()._write(value)


def text_session(variant):
    connection = TextReply(variant)
    port = ConnectionPort(connection, HostPolicy())

    @asynccontextmanager
    async def lease(target, timeout_ms):
        port._operations["operation"] = (connection.session_identity, None)
        try:
            yield OperationLease("operation", target, lambda: timeout_ms)
        finally:
            del port._operations["operation"]

    port.calls.open = lease
    state = AppState("test")
    target = Binding("session", "app", "window", "surface", "root")
    snapshot = {"binding": target, "scope_kind": "window", "window_identity": "original"}
    controller = SimpleNamespace(
        port=port,
        reader=NativeAppReader(port),
        transport=connection,
        pages=ContentPages(),
        bindings=SessionBindings(),
        state=lambda _: state,
        interfaces=SimpleNamespace(validate_snapshot=lambda *_: None),
        _native_snapshots=SessionController._native_snapshots,
    )
    controller.remember_observation = lambda *args: SessionController.remember_observation(controller, *args)
    return controller, snapshot, state


def test_only_a_paged_subtree_needs_the_explicit_descendant_depth(native_read):
    async def run():
        controller, snapshot, _ = text_session("container")
        pipeline = AgentElementReadPipeline(controller)
        await pipeline.collect(None, snapshot, max_nodes=1, text_page=True)
        await pipeline.collect(None, snapshot)
        text, subtree = [item["params"]["query"] for item in controller.transport.sent]
        assert text["maxNodes"] == 1 and text["maxDepth"] == 0
        assert subtree["childrenPage"]["limit"] > 0 and subtree["maxDepth"] == 12

    asyncio.run(run())


@pytest.mark.parametrize(
    "variant,expected",
    [
        ("scalar", "中😀ABC"),
        ("range", "中😀ABC"),
        ("secure", ""),
        ("changed", ""),
        ("paged", "中😀ABC"),
        ("container", "中😀ABC"),
    ],
)
def test_text_first_page_requests_only_needed_facts_and_retains_the_same_binding(native_read, variant, expected):
    async def run():
        controller, snapshot, state = text_session(variant)
        _, ordinary = await AgentElementReadPipeline(controller).collect(None, snapshot, max_nodes=1)
        text = AgentTextReadPipeline(controller, TextCursors())
        first = await text.run(None, snapshot, None, 2)
        fresh = state.refs[ordinary["source"]["ref"]]
        # A text-only page doesn't query commands. It must neither claim the
        # previous catalogue nor mutate the aliases retained by that element.
        assert ordinary["action_aliases"] == {"AXPress": "AXPress"}
        expected_snapshot = {**ordinary, "source": fresh["source"]}
        del expected_snapshot["action_aliases"]
        assert fresh == expected_snapshot
        assert fresh["source"]["observed"]["id"] == "capture-2"
        assert fresh["container"] is False
        assert fresh["window_identity"] == "original"
        assert first.text == expected[:2] and first.total == len(expected)
        assert 'observation="capture-2"' in repr(first)
        if expected:
            page = await text.run(None, snapshot, first.next, 10)
            assert (page.text, page.next, page.total) == (expected[2:], None, len(expected))
            assert 'observation="capture-2"' in repr(page)
        full, local, *pages = [item["params"]["query"] for item in controller.transport.sent]
        if variant == "paged":
            assert pages == [{"kind": "capturedText", "textRef": "immutable", "offset": 0, "length": 16384}]
        else:
            assert not pages
        if variant == "container":
            assert fresh["children"].cursor == "children"
            assert controller.pages.resolve("p1", fresh["binding"])["cursor"] == "children"
        assert decode_inspect_query(local) == local
        assert full["maxNodes"] == local["maxNodes"] == 1
        assert full["maxDepth"] == local["maxDepth"] == 0
        assert local["textContent"] and local["focusedElement"]
        assert local["followRelations"] == full["followRelations"]
        assert local.get("actionDetail") == "none" and "actionDetail" not in full
        assert "AXPosition" in full["fields"] and "AXPosition" not in local["fields"]
        assert len(local["fields"]) * 2 < len(full["fields"])

    asyncio.run(run())


@pytest.mark.parametrize("variant", ["missing", "unconfirmed"])
def test_text_page_does_not_substitute_title_or_old_text(native_read, variant):
    controller, snapshot, _ = text_session(variant)
    snapshot["text"] = CapturedField("session", value="old text")
    text = AgentTextReadPipeline(controller, TextCursors())
    with pytest.raises(ComputerUseError) as absent:
        asyncio.run(text.run(None, snapshot, None, 2))
    assert absent.value.code == "observation_incomplete"
    assert len(controller.transport.sent) == 1


def test_text_page_keeps_native_session_check_on_immutable_capture(native_read):
    controller, snapshot, _ = text_session("paged")
    remember = controller.remember_observation

    def retire(*args):
        remember(*args)
        controller.transport._hello["session"] = "other"

    controller.remember_observation = retire
    with pytest.raises(RuntimeError, match="driver session ended"):
        asyncio.run(AgentTextReadPipeline(controller, TextCursors()).run(None, snapshot, None, 2))
    assert len(controller.transport.sent) == 1


@pytest.mark.parametrize("event", ["disconnect", "reconnect", "cancel"])
def test_native_text_completion_cannot_issue_a_cursor_after_interruption(native_read, event):
    controller, snapshot, _ = text_session("paged")
    opened = controller.port.calls.open
    stopped = False

    @asynccontextmanager
    async def lease(*args, **kwargs):
        nonlocal stopped
        async with opened(*args, **kwargs) as read:
            yield read
        if controller.transport.sent[-1]["params"]["query"]["kind"] == "capturedText":
            if event == "cancel":
                stopped = True
            else:
                controller.transport._generation += 1
                if event == "disconnect":
                    controller.transport._hello = None

    controller.port.calls.open = lease
    cursors = TextCursors()
    text = AgentTextReadPipeline(controller, cursors)

    async def first_page():
        with cancellation_scope(lambda: stopped), operation_budget():
            return await text.run(None, snapshot, None, 2)

    with pytest.raises(asyncio.CancelledError if event == "cancel" else ComputerUseError) as caught:
        asyncio.run(first_page())
    if event != "cancel":
        assert caught.value.code == "stale_target"
    assert len(controller.transport.sent) == 2 and not cursors._entries


def profile(request, platform="macos", features=FEATURES):
    options = {}
    return read_fields(request, platform, features, options), options


def test_text_profile_keeps_identity_new_evidence_and_selected_ranges(monkeypatch):
    target = Binding("session", "app", "window", "surface", "root")
    request = FactReadRequest(OperationLease("read", target, lambda: 1000), max_nodes=1, text_page=True)
    monkeypatch.setitem(FIELDS["macos"], "AXFutureEvidence", "unknown")
    fields, options = profile(request)
    assert {
        "AXFutureEvidence",
        "AXRole",
        "AXSubrole",
        "AXIdentifier",
        "AXURL",
        "AXDocument",
        "AXRowIndexRange",
        "AXColumnIndexRange",
        "AXSelectedText",
        "AXSelectedTextRange",
        "AXValue",
        "AXEditable",
        "settable.AXValue",
        "settable.AXSelectedText",
    } <= set(fields)
    assert options["advertised_fields"] == ["AXRowIndexRange", "AXColumnIndexRange"]
    assert "focused_element" not in options
    with write_result_observation():
        assert "AXSelectedTextRange" not in profile(request)[0]
        assert profile(replace(request, fields=["AXSelectedTextRange"])) == (["AXSelectedTextRange"], {})


def test_text_profile_preserves_legacy_and_unrelated_reads():
    target = Binding("session", "app", "window", "surface", "root")
    request = FactReadRequest(OperationLease("read", target, lambda: 1000), max_nodes=1, scope_kind="window")
    page = replace(request, text_page=True)
    for platform in ("windows", "linux"):
        assert profile(page, platform) == profile(request, platform)
    for feature in ("nativeQueryActionProfile", "nativeParameterizedText"):
        legacy = set(FEATURES) - {feature}
        assert profile(page, features=legacy) == profile(request, features=legacy)
    for extra in (
        {"max_nodes": 2},
        {"children_page": {"limit": 1}},
        {"relation_page": {"property": "AXRows", "limit": 1}},
    ):
        assert profile(replace(page, **extra)) == profile(replace(request, **extra))
