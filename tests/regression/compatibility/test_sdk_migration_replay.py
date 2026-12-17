# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check the strict differential replay against a single source twice."""

import json
import subprocess
import sys
from pathlib import Path

import pytest


def test_sdk_and_mcp_replay_rejects_early_reuse_and_native_request_changes(tmp_path, native_read):
    source = Path(__file__).resolve().parents[3]
    runner = source / "tests/manual/sdk_migration_replay.py"
    output = tmp_path / "replay"
    completed = subprocess.run(
        [
            sys.executable,
            str(runner),
            "--baseline",
            str(source),
            "--candidate",
            str(source),
            "--output",
            str(output),
        ],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert completed.returncode == 0, completed.stderr
    report = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert report["sdk"] == report["mcp"] > 0
    assert set(report["negative_controls"]) == {"reorder", "skip", "duplicate", "early-reuse"}


def test_replay_checks_progress_ownership_before_normalizing_ids():
    from copy import deepcopy
    from uuid import uuid4

    from manual.sdk_migration_replay import canonical_progress

    session, operation = uuid4().hex, uuid4().hex
    step = {"number": 1, "sourceId": 7, "operationId": operation, "completion": "finished"}
    progress = {"sessionId": session, "executionId": 5, "stepCount": 1, "steps": [step]}
    metadata = {"executionId": 5, "progress": progress}
    events = [{"kind": "write_start", "executionId": 5, "step": 1, "sourceId": 7, "operationId": operation}]

    for record, key, value in (
        (progress, "sessionId", uuid4().hex),
        (progress, "executionId", 6),
        (step, "sourceId", 8),
        (step, "operationId", uuid4().hex),
    ):
        original = record[key]
        record[key] = value
        with pytest.raises(AssertionError):
            canonical_progress(deepcopy(metadata), session, events)
        record[key] = original

    canonical_progress(metadata, session, events)
    assert progress["sessionId"] != session and step["operationId"] != operation
    assert step["number"] == 1 and step["sourceId"] == 7 and step["completion"] == "finished"
