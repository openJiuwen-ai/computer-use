# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
import io
import json
import os
import signal
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import Mock

from rich.console import Console

from computer_use_agent.cli.config import initialize, load
from computer_use_agent.cli.input import MessageInput
from computer_use_agent.cli.journal import Journal
from computer_use_agent.cli.main import main
from computer_use_agent.cli.terminal import Terminal

from .conftest import answer, tool_call


def test_cli_configuration_and_overrides(tmp_path, monkeypatch):
    monkeypatch.delenv("MODEL_NAME", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    monkeypatch.delenv("API_BASE", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("API_KEY", raising=False)
    path = tmp_path / "config.json"
    initialize(path)
    path.write_text(json.dumps({"model": "configured", "api_base": "http://127.0.0.1/v1", "api_key": "file-key"}))
    monkeypatch.setenv("OPENAI_API_KEY", "environment-key")
    value = load(path, overrides={"model": "override"})
    assert value["model"] == "override"
    assert value["api_base"] == "http://127.0.0.1/v1"
    assert value["api_key"] == "environment-key"


def test_cli_config_init_reports_once_and_preserves_existing_file(tmp_path, capsys):
    path = tmp_path / "config.json"
    args = ["--init-config", "--config", str(path)]
    assert asyncio.run(main(args)) == 0
    output = capsys.readouterr()
    assert output.out == f"模型配置：{path}\n"
    assert output.err == ""
    path.write_text("existing configuration", encoding="utf-8")
    assert asyncio.run(main(args)) == 0
    output = capsys.readouterr()
    assert output.out == f"模型配置已存在：{path}\n"
    assert output.err == ""
    assert path.read_text(encoding="utf-8") == "existing configuration"


def test_cli_startup_error_uses_stderr(tmp_path, capsys):
    path = tmp_path / "missing.json"
    assert asyncio.run(main(["--config", str(path)])) == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert str(path) in output.err


def test_journal_saves_images_and_redacts_secrets(tmp_path):
    import base64

    journal = Journal(tmp_path, secrets=["configured-secret"])
    journal.record(
        "test",
        {
            "api_key": "other-secret",
            "text": "configured-secret",
            "content": [
                {"type": "image", "mimeType": "image/png", "data": base64.b64encode(b"image-bytes").decode()},
            ],
        },
    )
    journal.close()
    text = (journal.directory / "events.jsonl").read_text()
    assert "configured-secret" not in text
    assert "other-secret" not in text
    assert (journal.directory / "image-0001.png").read_bytes() == b"image-bytes"


def test_terminal_titles_and_debug_do_not_duplicate_final_answer():
    from types import SimpleNamespace

    output = io.StringIO()
    terminal = Terminal(console=Console(file=output, color_system=None))
    terminal.event("tool_call", {"name": "computer_use", "arguments": {"title": "Open form", "code": "secret_code"}})
    terminal.chunk(SimpleNamespace(type="llm_output", payload={"content": "Done"}))
    terminal.chunk(SimpleNamespace(type="answer", payload={"content": "Done"}), already_streamed=True)
    terminal.finish()
    assert "Open form" in output.getvalue()
    assert "secret_code" not in output.getvalue()
    assert output.getvalue().count("Done") == 1


def test_redirected_multiturn_input():
    async def run():
        source = MessageInput(stream=io.StringIO("first\nsecond\n"), interactive=False)
        assert await source.read() == "first"
        assert await source.read() == "second"

    asyncio.run(run())


def test_cli_single_task(model_server, tmp_path, monkeypatch, capsys):
    server = model_server([answer('"CLI task complete"')])
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {"model": "test-model", "api_key": "test-only", "api_base": server.model().model_client_config.api_base}
        )
    )
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.delenv("API_BASE", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    assert asyncio.run(main([
        "--config", str(path), "--no-desktop-check", "--input-mode", "foreground", "Run the CLI test",
    ])) == 0
    output = capsys.readouterr().out
    assert "CLI task complete" in output
    assert "foreground" in output
    records = list((tmp_path / ".computer-use/agent/runs").glob("*/events.jsonl"))
    assert len(records) == 1
    assert "CLI task complete" in records[0].read_text()
    assert len(server.requests) == 1 and not server.requests[0].get("tools")
    start = json.loads(records[0].read_text().splitlines()[0])["data"]
    assert start["input_mode"] == "foreground" and start["pause_on_user_input"] is False


def test_cli_iteration_limit_reports_failure_after_streamed_output(model_server, tmp_path, monkeypatch, capsys):
    desktop = Mock()
    monkeypatch.setattr("computer_use_agent.ordinary.Computer", Mock(return_value=desktop))
    reply = answer("wait 1")
    server = model_server([reply])
    path = tmp_path / "model.json"
    path.write_text(
        json.dumps(
            {
                "model": "test-model",
                "api_key": "test-only",
                "api_base": server.model().model_client_config.api_base,
                "max_iterations": 1,
                "check_desktop": False,
            }
        )
    )
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    for key in ("API_BASE", "OPENAI_BASE_URL", "MODEL_NAME", "OPENAI_MODEL"):
        monkeypatch.delenv(key, raising=False)
    result = asyncio.run(main(["--config", str(path), "Execute a tool and report the result"]))
    output = capsys.readouterr().out
    assert "Max iterations reached without completion" in output
    assert result == 1
    assert len(server.requests) == 1
    desktop.read.assert_called_once()


def _wait_for_cli_start(process, home):
    # Journal creates an empty file before importing the framework. Only its
    # flushed start event means the CLI has finished building the model.
    runs = home / ".computer-use" / "agent" / "runs"
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        if process.poll() is not None:
            stdout, stderr = process.communicate(timeout=5)
            raise AssertionError(f"CLI exited during startup ({process.returncode}): {stdout}{stderr}")
        for journal in runs.glob("*/events.jsonl"):
            with journal.open(encoding="utf-8") as stream:
                first = stream.readline()
            if first.endswith("\n"):
                assert json.loads(first)["kind"] == "start", first
                return journal
        time.sleep(0.05)
    raise AssertionError("CLI did not record the start event within 120 seconds")


@contextmanager
def _running_cli(server, home, *args):
    path = home / "model.json"
    config = {"model": "test-model", "api_key": "test-only", "api_base": server.api_base, "check_desktop": False}
    config["mcp"] = {"command": sys.executable, "args": ["-m", "computer_use_mcp", "--no-allow-global-input"]}
    path.write_text(json.dumps(config), encoding="utf-8")
    # Isolate the child journal and model configuration without changing the parent.
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home))
    for key in (
        "API_BASE", "OPENAI_BASE_URL", "MODEL_NAME", "OPENAI_MODEL", "MODEL_PROVIDER", "API_KEY", "OPENAI_API_KEY"
    ):
        env.pop(key, None)
    process = subprocess.Popen(
        [sys.executable, "-m", "computer_use_agent.cli", "--config", str(path), *args],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    try:
        yield process, _wait_for_cli_start(process, home)
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate(timeout=5)


def test_custom_mcp_interactive_commands_preserve_execution_session(model_server, tmp_path):
    server = model_server(
        [
            tool_call("counter = 7; print(counter)"),
            answer("Counter initialized"),
            tool_call("counter += 1; print(counter)"),
            answer("Counter is 8"),
        ]
    )
    with _running_cli(server, tmp_path) as (process, journal):
        assert not server.requests
        stdout, stderr = process.communicate(
            input="/debug\nInitialize counter\n/normal\nIncrement counter\n/compact\n/new\n/exit\n",
            timeout=40,
        )
        assert process.returncode == 0, stdout + stderr
        assert "Counter is 8" in stdout
        assert "已开始新对话" in stdout
        assert "Python 会话保持" in stdout
        assert "default_trace_id" not in stdout
        assert not server.replies
        events = [json.loads(line) for line in journal.read_text(encoding="utf-8").splitlines()]
        assert [event["data"]["content"] for event in events if event["kind"] == "user"] == [
            "Initialize counter",
            "Increment counter",
        ]


def test_multiline_terminal_input_restores_key_sequences(monkeypatch):
    import prompt_toolkit
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.input.vt100_parser import ANSI_SEQUENCES
    from prompt_toolkit.output import DummyOutput

    original = prompt_toolkit.PromptSession
    previous = ANSI_SEQUENCES.get("\x1b[13;2u")

    async def run():
        with create_pipe_input() as pipe:
            monkeypatch.setattr(
                prompt_toolkit,
                "PromptSession",
                lambda **kwargs: original(
                    **kwargs,
                    input=pipe,
                    output=DummyOutput(),
                ),
            )
            async with MessageInput(interactive=True) as source:
                pending = asyncio.create_task(source.read())
                await asyncio.sleep(0)
                pipe.send_text("first\nsecond\r")
                assert await asyncio.wait_for(pending, 2) == "first\nsecond"

    asyncio.run(run())
    assert ANSI_SEQUENCES.get("\x1b[13;2u") == previous


def test_custom_mcp_cli_cancel_does_not_repeat_tool(model_server, tmp_path):
    import pytest

    if os.name != "posix":
        pytest.skip("This test sends POSIX process signals.")
    entered = tmp_path / "tool-entered"
    server = model_server([
        tool_call(f"import time\nfrom pathlib import Path\nPath({str(entered)!r}).touch()\ntime.sleep(3)")
    ])
    with _running_cli(server, tmp_path, "Wait until cancelled") as (process, journal):
        # A cold local model turn precedes MCP startup. Wait for the recorded
        # request before measuring entry into the real tool. Never resend it.
        request_deadline = time.monotonic() + 30
        while process.poll() is None and time.monotonic() < request_deadline:
            with journal.open(encoding="utf-8") as stream:
                if any(json.loads(line)["kind"] == "tool_call" for line in stream if line.endswith("\n")):
                    break
            time.sleep(0.05)
        else:
            raise AssertionError("CLI did not request a tool after startup")
        deadline = time.monotonic() + 30
        while not entered.is_file() and process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        assert entered.is_file(), "MCP did not enter the requested tool"
        process.send_signal(signal.SIGINT)
        stdout, stderr = process.communicate(timeout=20)
        assert process.returncode == 130, stdout + stderr
        events = [json.loads(line) for line in journal.read_text(encoding="utf-8").splitlines()]
        assert sum(event["kind"] == "tool_call" and event["data"]["name"] == "computer_use" for event in events) == 1
