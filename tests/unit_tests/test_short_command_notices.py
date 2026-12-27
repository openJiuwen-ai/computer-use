# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""AX event text can outlive an intermediate SDK view, but only for this decision."""

import asyncio
from contextvars import copy_context
from types import SimpleNamespace
from unittest.mock import Mock

from compat_application_fixtures import directory, surface
from computer_use import App, Computer
from computer_use.interaction.read.views import notices
from computer_use.session.observation import CapturedTextDocument, LazyObservation
from computer_use.session.observation_data import observation_data, retain_observation_data
from computer_use.short_commands import CommandSession
from computer_use.short_commands.executor import CommandExecutor
from computer_use.short_commands.protocol import Command


def view(epoch, *events, app="editor", session="session"):
    state = LazyObservation(CapturedTextDocument("controls"))
    facts = directory(surface("a"), application=app)
    facts["session"] = session
    facts["appChange"] = {"session": session, "application": app, "incarnation": "ax", "token": f"ax:{epoch}"}
    facts["appNotices"] = [{"token": token, "text": text} for token, text in events]
    retain_observation_data(state, (), (), directory=facts)
    return state


def task(*views):
    computer, editor = Mock(spec=Computer), Mock(spec=App)
    other = Mock(spec=App)
    computer.app.side_effect = {"editor": editor, "other": other}.__getitem__
    editor.read.side_effect = views
    editor.press_key.return_value = SimpleNamespace(status="dispatched", target="field", detail="sent")
    other.read.return_value = view(5, ("ax:4", "其他应用"), app="other")
    executor = CommandExecutor(computer, app="editor", window=3, view="tree")
    executor.observe()
    return CommandSession(executor), editor, other


def test_batch_keeps_intermediate_event_across_app_switch_without_reading_another_window():
    session, editor, other = task(view(1), view(3, ("ax:1", "旧事件"), ("ax:2", "需要\n重试")))
    emitted = []
    with notices.notice_batch(emitted.append):
        assert all(step["ok"] for step in session.run(['key{Enter}|read@w3|open@"other"']))
    assert emitted == ["App notice (AX event, observed after input) 需要 重试"]
    assert editor.read.call_count == 2 and all(c.kwargs["window"] == 3 for c in editor.read.call_args_list)
    other.read.assert_called_once_with(window=None, view="tree")


def test_delayed_notice_only_from_the_input_application_and_current_batch():
    session, editor, _ = task(
        view(2),
        view(3, ("ax:3", "其他会话"), session="changed"),
        view(4, ("old:3", "旧观察器"), ("ax:5", "超前")),
        view(5, ("ax:3", "已更新"), ("ax:4", "已更新")),
        view(6, ("ax:6", "下一轮")),
    )
    emitted = []
    with notices.notice_batch(emitted.append):
        assert all(step["ok"] for step in session.run(['key{Tab}|read@w3|read@"other"|read@w3|read@w3']))
    assert emitted == ["App notice (AX event, observed after input) 已更新"]
    with notices.notice_batch(emitted.append):
        assert all(step["ok"] for step in session.run(["read@w3"]))
    assert len(emitted) == 1 and editor.read.call_count == 5


def test_private_window_sample_retains_only_text_without_probing_or_leaking_late_results():
    session, _, _ = task(view(1))
    emitted = []

    def sample(message, mode="tree"):
        facts = observation_data(view(2, ("ax:2", message)))["directory"]
        request = SimpleNamespace(view=mode, explicit_window=True)
        # There is no controller here. Passive events cannot initiate AX or OCR reads.
        return asyncio.run(notices.collect_notices(None, None, facts, request, None))

    with notices.notice_batch(emitted.append):
        assert session.execute(Command("key", value="Enter"))["ok"]
        assert not sample("纯截图", "image")
        assert not sample("保存成功")
        assert not sample("保存成功")
        late = copy_context()
    with notices.notice_batch(emitted.append):
        assert not late.run(sample, "迟到")
    assert emitted == ["App notice (AX event, observed after input) 保存成功"]
