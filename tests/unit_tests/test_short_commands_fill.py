# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise the real Element contract against a controlled editor capture and input port."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from compat_application_fixtures import setup
from computer_use import Computer, Element
from computer_use.client.execution import execution_scope
from computer_use.diagnostics import local_failure
from computer_use.interaction.agent.requests import ActOnElement, ObserveElement
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.presentation.document import DisplayDocument, DisplayTree
from computer_use.native.contracts import Binding
from computer_use.session.observation import LazyObservation
from computer_use.session.results import display_read_results
from computer_use.short_commands import CommandExecutor, CommandSession

_BINDING = Binding("session", "instance", "window", "surface", "field")
_OLD = "条目🍐\n备注：\n"
_NEW = "条目🍐\n备注：新内容"


def _view(value=_OLD, *, selected="", end=0, token="field", status=None, facts=None, native=None, **extra):
    text = {
        "unit": "utf16_code_unit",
        "content_field": ["control_value", "value"],
        "selected_text": selected,
        "selections": [{"start": 0, "end": end, "collapsed": end == 0}],
    }
    text.update(facts or {})
    node = {"role": "text_area", "text": text, "control_value": {"value": value}, "states": {"focused": True}, **extra}
    capture = SimpleNamespace(
        session="session",
        surface="surface",
        node_view=lambda key, fields: node,
        lookup_evidence=lambda fields: {
            "nodes": [{"node": token, "fieldStatus": status or {}, "values": native or {}}]
        },
    )
    snapshot = NativeSnapshot(capture, None, {token: "3"})
    part = DisplayTree(SimpleNamespace(snapshot=snapshot, refs=("3",)), ("session", "instance", "window", "surface"))
    return LazyObservation(DisplayDocument((part,)))


def _full():
    return _view(selected=_OLD, end=len(_OLD.encode("utf-16-le")) // 2)


@pytest.fixture
def editor():
    controller, app = setup()
    element = Element(controller, app, {"binding": _BINDING}, _internal=True)
    computer = Mock(spec=Computer)
    computer.app.return_value.element.return_value = element
    computer.app.return_value.read.return_value = SimpleNamespace(text="editor", screenshot=None)
    task = CommandSession(CommandExecutor(computer, app="editor", view="tree", window=3))
    captures, seen, actions = [], [], []
    port = SimpleNamespace(transport=controller.transport, captures=captures, actions=actions, failure=None, task=task)

    async def run(request):
        assert request.snapshot["binding"] == _BINDING
        if isinstance(request, ObserveElement):
            return captures.pop(0)
        assert isinstance(request, ActOnElement)
        actions.append((request.intent, request.parameters))
        if port.failure and request.intent == "paste":
            raise port.failure
        return SimpleNamespace(status="dispatched", target="field", detail=request.intent)

    controller.run = run
    with execution_scope(app._executor), display_read_results(seen.append):
        yield port
    assert not seen
    computer.paste.assert_not_called()
    computer.press_key.assert_not_called()
    computer.app.return_value.paste.assert_not_called()


@pytest.mark.parametrize("line_break", ["\n", r"\n"])
def test_terminal_lf_fill_commits_on_pipe_before_next_delta_without_replaying_after_disconnect(editor, line_break):
    editor.captures.extend([_view(), _full()])
    expected = [("key", {"key": "super+a"}), ("paste", {"text": "短稿\n"})]

    def deltas():
        yield 'fill[3]"短稿'
        yield from line_break
        yield '" '
        assert not editor.actions
        yield "|"
        assert editor.actions == expected
        yield "key{Enter}"  # Even a complete-looking tail needs another separator or a clean stop.
        raise ConnectionError("disconnected")

    receipts = editor.task.run(deltas())
    first = next(receipts)
    assert first["ok"] and first["op"] == "fill", first
    assert first["selection"]["status"] == "dispatched"
    with pytest.raises(ConnectionError, match="disconnected"):
        next(receipts)
    assert editor.actions == expected


@pytest.mark.parametrize("payload", [json.dumps(_NEW), f'"{_NEW}"'])
def test_fill_multiline_replaces_template_once_without_exposing_internal_reads(editor, payload):
    editor.captures.extend([_view(), _full()])
    rows = list(editor.task.run(iter("fill[3]" + payload)))
    assert [r["op"] for r in rows if r["ok"]] == ["fill", "observe"], rows
    assert editor.actions == [("key", {"key": "super+a"}), ("paste", {"text": _NEW})]
    assert rows[0]["selection"]["status"] == "dispatched"
    assert not editor.captures


@pytest.mark.parametrize("view", [_view(""), _full()])
def test_empty_and_already_selected_fields_skip_select_all_and_resolve_task_data(editor, view):
    editor.captures.append(view)
    text = "A\tB\n|click[7]"
    editor.task.executor.bind_text(text)
    assert all(r["ok"] for r in editor.task.run(["fill[3]$1"]))
    assert editor.actions == [("paste", {"text": text})]


@pytest.mark.parametrize("platform", ["windows", "linux"])
def test_tab_replacement_uses_the_receiving_platform(editor, platform):
    editor.transport.platform = platform
    editor.captures.extend([_view(), _full()])
    assert all(r["ok"] for r in editor.task.run([r'fill[3]"A\tB"']))
    assert editor.actions == [("key", {"key": "ctrl+a"}), ("paste", {"text": "A\tB"})]


@pytest.mark.parametrize("full", [True, False])
def test_truncated_preview_alone_is_not_a_full_selection(editor, full):
    prefix = "甲" * 4096
    limited = {"state": "truncated", "totalUnits": 20000, "textRef": "first"}
    partial = _view(prefix, selected=prefix, end=len(prefix), status={"AXValue": limited})
    # Another long attribute can replace the latest continuation between reads.
    renewed = {**limited, "textRef": "second"}
    selected = _view(prefix, selected=prefix, end=20000, status={"AXValue": renewed, "AXSelectedText": renewed})
    editor.captures.extend([partial, selected if full else partial])
    rows = list(editor.task.run([r'fill[3]"A\nB"']))
    assert rows[0]["ok"] is full
    assert [op for op, _ in editor.actions] == (["key", "paste"] if full else ["key"])


def test_direct_replacement_and_insertion_keep_their_original_sdk_contracts(editor):
    editor.transport.platform = "windows"
    source = r'fill[3]"A\nB"|fill[3]"single"|type[3]"A\nB"|paste[3]"abc"'
    assert all(r["ok"] for r in editor.task.run([source]))
    assert editor.actions == [
        ("replace", {"text": "A\rB"}),
        ("replace", {"text": "single"}),
        ("paste", {"text": "A\nB"}),
        ("paste", {"text": "abc"}),
    ]


@pytest.mark.parametrize(
    "after",
    [
        _view(),
        _view(selected=_OLD, end=len(_OLD)),
        _view(token="foreign"),
        _view("新内容", selected="新内容", end=3),
        _view(facts={"selections": [{"start": 0, "end": 1}, {"start": 1, "end": 9}]}),
    ],
)
def test_unproven_or_changed_selection_keeps_key_receipt_and_stops_batch(editor, after):
    editor.captures.extend([_view(), after])
    (error,) = editor.task.run([r'fill[3]"A\nB"|click[7]'])
    assert error["effect"] == "partial" and error["action_receipt"]["detail"] == "key"
    assert editor.actions == [("key", {"key": "super+a"})]


@pytest.mark.parametrize("payload", [r"A\nB", "A\nB"])
def test_paste_error_keeps_the_prior_selection_and_never_replays(editor, payload):
    editor.captures.extend([_view(), _full()])
    editor.failure = local_failure("lost target", "stale_target")
    (error,) = editor.task.run([f'fill[3]"{payload}"|click[7]'])
    assert error["code"] == "stale_target" and error["effect"] == "partial"
    assert error["action_receipt"]["detail"] == "key"
    assert [op for op, _ in editor.actions] == ["key", "paste"]


def test_invalid_paste_payload_never_prepares_a_selection(editor):
    (error,) = editor.task.run([r'fill[3]"A\nB\u0000"|click[7]'])
    assert error["code"] == "invalid_request" and error["effect"] == "none"
    assert not editor.actions


@pytest.mark.parametrize(
    "before",
    [
        _view(token="foreign"),
        _view(text={}),
        _view(states={"protected": True}),
        _view(states={"editable": False}),
        _view(states={"enabled": False}),
        _view(control_value={"value": "", "read_only": True}),
        _view(facts={"read_only": True}),
        _view("", selected="原文", end=2),
        _view("", selected="原文"),
        _view("", facts={"character_count": 8}),
        _view("", status={"AXValue": {"state": "truncated"}}),
    ],
)
def test_unavailable_or_protected_text_is_not_selected(editor, before):
    editor.captures.append(before)
    (error,) = editor.task.run([r'fill[3]"A\nB"|click[7]'])
    assert error["effect"] == "none" and error["code"] in (
        "stale_target",
        "observation_incomplete",
        "input_unavailable",
    )
    assert not editor.actions


@pytest.mark.parametrize(
    "view",
    [
        _view("", supplements=[{"key": "provider.macos.text_capture_count", "value": {"result": 5000}}]),
        _view("", facts={"caret": {"start": 2, "end": 2}}),
        _view("", facts={"selections": [{"text": "原文"}]}),
        _view("", facts={"selections": [{"collapsed": True, "attributes": {"read_only": True}}]}),
        _view("", facts={"selections": [{"collapsed": True, "attributes": {"read_only": "mixed"}}]}),
        _view("", text={"unit": "provider", "content": "旧稿", "character_count": 0}),
        _view("原文", facts={"content_field": None, "content": ""}),
        _view(role="static_text", states={}),
    ],
)
def test_conflicting_editor_evidence_never_starts_a_replacement(editor, view):
    editor.captures.append(view)
    (error,) = editor.task.run([r'fill[3]"A\nB"|key{Enter}'])
    assert error["effect"] == "none"
    assert not editor.actions


def _uia_view(selected, *, status=None, coverage=1, native=None):
    # TextPattern ranges provide selected text even when they have no integer offsets.
    text = {
        "unit": "utf16_code_unit",
        "content": "旧稿",
        "selections": [{"text": selected, "collapsed": not selected, "attributes": {"read_only": False}}],
    }
    supplements = [{"key": "text.selections.coverage", "value": {"total": coverage}}]
    return _view("旧稿", text=text, supplements=supplements, status=status, native=native)


@pytest.mark.parametrize("initial", ["", "旧", "旧稿"])
def test_windows_full_range_without_offsets_uses_complete_text(editor, initial):
    editor.transport.platform = "windows"
    editor.captures.extend([_uia_view(initial), _uia_view("旧稿")])
    rows = list(editor.task.run([r'fill[3]"A\tB"']))
    assert rows[0]["ok"]
    keys = [] if initial == "旧稿" else [("key", {"key": "ctrl+a"})]
    assert editor.actions == [*keys, ("paste", {"text": "A\tB"})]


@pytest.mark.parametrize(
    "after",
    [
        _uia_view("旧稿", coverage=2),
        _uia_view("旧稿", native={"Text.Selection": {"state": "partial"}}),
        _uia_view("旧稿", native={"Text.Selection": {"ranges": [{"fieldStatus": {"text": {"state": "truncated"}}}]}}),
        _uia_view(
            "旧稿", native={"Text.SelectionBounds": {"ranges": [{"fieldStatus": {"text": {"state": "partial"}}}]}}
        ),
        _uia_view("旧稿", status={"Text.Selection": {"state": "partial"}}),
        _uia_view("旧稿", status={"Text.DocumentRange": {"state": "truncated", "totalUnits": 24}}),
    ],
)
def test_windows_incomplete_range_never_proves_full_selection(editor, after):
    editor.transport.platform = "windows"
    editor.captures.extend([_uia_view(""), after])
    (error,) = editor.task.run([r'fill[3]"A\tB"'])
    assert error["effect"] == "partial"
    assert editor.actions == [("key", {"key": "ctrl+a"})]


def test_linux_sensitive_editable_text_accepts_selection(editor):
    editor.transport.platform = "linux"
    editor.captures.append(
        _view(
            "旧稿",
            text={"content": "旧稿", "unit": "provider", "character_count": 2, "selections": [{"start": 0, "end": 2}]},
            states={"editable": True, "enabled": False},
            supplements=[{"key": "linux.sensitive", "value": True}],
        )
    )
    assert all(r["ok"] for r in editor.task.run([r'fill[3]"A\nB"']))
    assert editor.actions == [("paste", {"text": "A\nB"})]


def test_linux_oversize_paste_does_not_change_the_selection(editor):
    editor.transport.platform = "linux"
    editor.captures.extend([_view(), _full()])
    payload = "字" * 21845 + "\nA"
    (error,) = editor.task.run(["fill[3]" + json.dumps(payload, ensure_ascii=False)])
    assert error["effect"] == "none" and error["code"] == "input_unavailable"
    assert not editor.actions


def test_cancel_after_selection_retains_the_key_without_replaying(editor):
    editor.captures.extend([_view(), _full()])
    editor.failure = asyncio.CancelledError()
    with pytest.raises(asyncio.CancelledError) as exc:
        list(editor.task.run([r'fill[3]"A\nB"|key{Enter}']))
    assert exc.value.input_failure.effect == "partial"
    assert exc.value.input_failure.action_receipt["op"] == "key"
    assert [op for op, _ in editor.actions] == ["key", "paste"]


def test_disconnection_after_selection_retains_progress(editor):
    editor.captures.extend([_view(), _full()])
    editor.failure = RuntimeError("Computer session is closed")
    (error,) = editor.task.run([r'fill[3]"A\nB"|key{Enter}'])
    assert "session is closed" in error["error"]
    assert error["effect"] == "partial" and error["action_receipt"]["op"] == "key"
