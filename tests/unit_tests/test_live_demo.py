# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Offline tests for the live panel controller. No GUI, virtual machine or model."""

import io
import json
from contextlib import nullcontext
from threading import Event, Thread, get_ident
from unittest.mock import Mock

import pytest

from computer_use_agent.cli import live as demo


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.delenv("QWEN_API_KEY", raising=False)
    monkeypatch.delenv("QWEN_BASE_URL", raising=False)
    for name in ("Cloud", "browser", "panel_executable", "LiveAgent"):
        monkeypatch.setattr(demo, name, Mock(side_effect=AssertionError(f"Unexpected {name}")))


def test_replacement_and_stop_are_serial_and_suppress_stale_results(monkeypatch):
    started, cancelled, release, stopped, complete = (Event() for _ in range(5))
    jobs, statuses, writers = [], [], set()
    window = Mock()

    def status(text, busy):
        writers.add(get_ident())
        statuses.append((text, busy))
        if not busy:
            (complete if text == "新结果" else stopped).set()

    class Agent:
        def __init__(self, cloud, win, cancel, trace, notify):
            assert win is window and win.refresh.call_count == len(jobs) + 1
            assert all(trace[key] == [] for key in ("calls", "actions", "reads", "replans"))
            self.cancel = cancel
            self.notify = notify

        def run(self, text):
            writers.add(get_ident())
            jobs.append(text)
            if len(jobs) == 1:
                started.set()
                assert self.cancel.wait(3)
                cancelled.set()
                assert release.wait(3)
                self.notify("过期进度")
                return "过期结果"
            return "新结果"

    monkeypatch.setattr(demo, "LiveAgent", Agent)
    inbox = demo.Inbox(status)
    thread = Thread(target=demo.process, args=(None, window, inbox))
    thread.start()
    try:
        inbox.submit("选日本产的车")
        assert started.wait(2)
        inbox.submit("改成美国")
        assert cancelled.wait(2)
        inbox.submit(None)
        release.set()
        assert stopped.wait(2)
        assert len(jobs) == 1
        inbox.submit("改成欧洲")
        assert complete.wait(2)
    finally:
        release.set()
        inbox.close()
        thread.join(3)
    assert not thread.is_alive()
    assert "选日本产的车" in jobs[1] and jobs[1].endswith("改成欧洲")
    assert not any("过期" in message for message, _ in statuses)
    assert statuses[-1] == ("新结果", False)
    assert writers == {thread.ident}


def test_eof_cancels_active_turn_and_drops_queued_text():
    started, release = Event(), Event()
    inbox = demo.Inbox(Mock())
    win = Mock()

    def refresh():
        started.set()
        assert release.wait(2)

    win.refresh.side_effect = refresh
    inbox.submit("查看")
    active = inbox.current
    thread = Thread(target=demo.process, args=(None, win, inbox))
    thread.start()
    try:
        assert started.wait(2)
        inbox.read(io.BytesIO(b'{"type":"text","text":"pending"}\n'))
        assert active.is_set() and inbox.closed and inbox.pending is None
    finally:
        inbox.close()
        release.set()
        thread.join(3)
    assert not thread.is_alive()
    win.refresh.assert_called_once_with()
    demo.LiveAgent.assert_not_called()


def test_late_notification_after_new_turn_and_failure_recovery(monkeypatch):
    statuses = []
    notifications = []

    def send(text, busy):
        statuses.append((text, busy))
        if not busy and text == "新结果":
            inbox.close()
        elif not busy:
            inbox.submit("重新核对")

    def run(cloud, window, task, cancel, notify):
        notifications.append(notify)
        if len(notifications) == 1:
            inbox.submit("改为红色")
            assert cancel.is_set()
            return "过期结果"
        notifications[0]("旧任务迟到的状态")
        if len(notifications) == 2:
            raise RuntimeError("internal details")
        assert task.endswith("重新核对")
        notify("新进度")
        return "新结果"

    monkeypatch.setattr(demo, "execute", run)
    inbox = demo.Inbox(send)
    inbox.submit("蓝色")
    demo.process(None, None, inbox)
    assert statuses == [(demo._UNCONFIRMED, False), ("新进度", True), ("新结果", False)]


def test_text_mode_uses_same_agent(monkeypatch, capsys):
    window = Mock()
    agent = Mock()
    agent.run.return_value = "湖畔光影"
    remote = Mock(return_value=nullcontext(window))
    monkeypatch.setattr(demo, "Cloud", lambda: nullcontext(object()))
    monkeypatch.setattr(demo, "browser", remote)
    monkeypatch.setattr(demo, "LiveAgent", Mock(return_value=agent))
    assert demo.main(["--case", "studio", "--text", "预览作品"]) == 0
    remote.assert_called_once_with("studio")
    window.refresh.assert_called_once_with()
    agent.run.assert_called_once_with("预览作品")
    assert capsys.readouterr().out.strip() == "湖畔光影"


def test_panel_protocol_and_default_window(monkeypatch):
    finished = Event()
    received = []

    def send(data):
        received.append(json.loads(data))
        if received[-1]["text"] == "结果":
            finished.set()

    def lines():
        yield b'{"type":"text","text":"query"}\n'
        assert finished.wait(2)
        yield b""

    proc = Mock()
    proc.stdout.readline.side_effect = lines()
    proc.stdin.write.side_effect = send
    proc.wait.return_value = 0
    launch = Mock(return_value=nullcontext(proc))
    browser = Mock(return_value=nullcontext(Mock()))
    agent = Mock()
    agent.run.return_value = "结果"
    monkeypatch.setenv("QWEN_API_KEY", "not-for-panel")
    monkeypatch.setattr(demo, "Cloud", lambda: nullcontext(object()))
    monkeypatch.setattr(demo, "browser", browser)
    monkeypatch.setattr(demo, "panel_executable", lambda: "/fake/panel")
    monkeypatch.setattr(demo, "LiveAgent", Mock(return_value=agent))
    monkeypatch.setattr(demo.subprocess, "Popen", launch)
    assert demo.main([]) == 0
    browser.assert_called_once_with("cars")
    assert launch.call_args.args[0] == ["/fake/panel"]
    assert not any(key.startswith("QWEN_") for key in launch.call_args.kwargs["env"])
    assert all(set(msg) == {"type", "text", "busy"} and msg["type"] == "status" for msg in received)
    assert any(msg["busy"] for msg in received)
    assert received[-1] == {"type": "status", "busy": False, "text": "结果"}
    proc.stdin.close.assert_called_once()


def test_model_error_does_not_disclose_details(monkeypatch, capsys):
    monkeypatch.setenv("QWEN_BASE_URL", "explicit")
    monkeypatch.setattr(demo, "Cloud", Mock(side_effect=ValueError("do-not-show")))
    assert demo.main(["--text", "任务"]) == 1
    message = capsys.readouterr().err
    assert "QWEN_BASE_URL" in message and "do-not-show" not in message


def test_panel_reads_only_complete_messages(monkeypatch):
    commands = []
    inbox = demo.Inbox(Mock())
    monkeypatch.setattr(inbox, "submit", commands.append)
    incoming = (
        b'invalid\n[]\n{"type":"text","text":"  "}\n'
        b'{"type":"text","text":"a"}\n{"type":"stop"}\n'
        b'{"type":"audio","text":"ignore"}\n{"type":"text","text":"partial"}'
    )
    inbox.read(io.BytesIO(incoming))
    assert commands == ["a", None] and inbox.closed


def test_missing_connection_does_not_launch_any_process(monkeypatch, capsys):
    from computer_use_agent.live.cloud import Cloud

    monkeypatch.setattr(demo, "Cloud", Cloud)
    assert demo.main([]) == 1
    assert "QWEN_API_KEY" in capsys.readouterr().err


def test_stable_window_reuses_verified_catalogue(monkeypatch):
    agent = Mock()
    window = Mock()
    window.frames.current.return_value.digest = window.origin.digest = "same"
    monkeypatch.setattr(demo, "LiveAgent", agent)
    demo.execute(None, window, "测试", Event(), Mock())
    window.refresh.assert_not_called()
    agent.return_value.run.assert_called_once_with("测试")


def test_model_environment_is_not_forwarded_to_the_window(monkeypatch):
    from computer_use_agent.live.lab import child_environment

    monkeypatch.setenv("QWEN_API_KEY", "private")
    assert "HOME" in child_environment()
    assert not any(key.startswith("QWEN_") for key in child_environment())
