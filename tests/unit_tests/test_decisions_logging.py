# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise Agent Core's first log handler in a new Decisions host process."""

import os
import subprocess
import sys
from textwrap import dedent

import pytest
from decisions_http_fixture import response


@pytest.mark.parametrize(
    ("provider", "host_configured"),
    [(name, False) for name in ("chat", "responses", "decisions", "systemone", "anthropic")] + [("chat", True)],
)
def test_first_request_from_read_only_directory(tmp_path, decision_server, provider, host_configured):
    cwd = tmp_path / "readonly"
    cwd.mkdir()
    cwd.chmod(0o555)
    host_logs = tmp_path / "host-logs"
    config = decision_server(provider, lambda _: response(provider, {"next": "a"}))
    try:
        if os.access(cwd, os.W_OK):
            # Root and some Windows filesystems ignore mode bits. Block the same default log destination.
            (cwd / "logs").touch()
        initial = list(cwd.iterdir())
        probe = dedent("""
            import sys
            from computer_use.decisions import DecisionQuestion, DecisionsConfig, connect

            provider, endpoint, log_path = sys.argv[1:]
            if log_path:
                from openjiuwen.core.common.logging.log_config import configure_log_config, get_log_config_snapshot
                configure_log_config({"log_path": log_path, "output": ["file"], "level": "WARNING"})
                prior = get_log_config_snapshot()
            config = DecisionsConfig(provider=provider, model="fixture", endpoint=endpoint)
            with connect(config) as model:
                assert model.choose(DecisionQuestion("pick", "Which?", {}, {"a": "Notes"})) == "a"
            if log_path:
                from openjiuwen.core.common.logging import logger
                assert get_log_config_snapshot() == prior
                logger.warning("host Decisions log marker")
        """)
        run = subprocess.run(
            [sys.executable, "-I", "-c", probe, provider, config.endpoint, str(host_logs) if host_configured else ""],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert run.returncode == 0, run.stderr
        assert len(decision_server.requests) == 1
        assert list(cwd.iterdir()) == initial
        if host_configured:
            assert "host Decisions log marker" in (host_logs / "run" / "jiuwen.log").read_text(encoding="utf-8")
    finally:
        cwd.chmod(0o755)
