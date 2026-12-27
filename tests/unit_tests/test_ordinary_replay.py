# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Replay data must stay offline, with no contents or paths in the report."""

import json
from pathlib import Path
from unittest.mock import Mock

import pytest


@pytest.fixture
def replay(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "manual/live"))
    import ordinary_replay

    desktop = Mock(side_effect=AssertionError("Live desktop access"))
    monkeypatch.setattr("computer_use_agent.ordinary.Computer", desktop)
    yield ordinary_replay
    desktop.assert_not_called()


def _trace(path):
    with path.open("w", encoding="utf-8") as f:

        def event(kind, number, **data):
            row = {"kind": kind, "data": {"task": 3, "round": number, **data}}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

        event("turn", 0, query="私有任务")
        for n in range(1, 15):
            if n > 1:
                direction = "up" if n % 2 else "down"
                event("output", n, value=f"scroll[4] {direction} 5")
                receipt = {"op": "scroll", "ok": True, "status": "dispatched", "target": "Window 1 / Element 4"}
                event("result", n, name="scroll", value=receipt)
            event("observation", n, blocks=[{"type": "text", "text": f"私有内容{n % 2}"}])
            event("result", n, name="observe", value={"op": "observe", "ok": True, "observed": True})


def test_replay_reports_skips_separately_from_unreached_rounds(replay, tmp_path, capsys):
    path = tmp_path / "私有路径.jsonl"
    _trace(path)
    before = path.read_bytes()
    assert replay.main([str(path), "--task", "3", "--start", "2", "--end", "14"]) == 0
    result = capsys.readouterr()
    assert "私有" not in result.out + result.err and path.read_bytes() == before
    report = json.loads(result.out)
    assert report["recorded_scrolls"] == 13
    assert report["first_warning_input"] == 6
    assert report["first_skipped_round"] == 8 and report["skipped_batches"] == 3
    assert report["max_scroll_history"] < 6
    assert report["unplayed_rounds"] > 0
    assert report["dispatched_scrolls"] + report["skipped_scrolls"] + report["unplayed_scrolls"] == 13


def test_missing_task_and_malformed_trace_hide_payload(replay, tmp_path, capsys):
    path = tmp_path / "私有路径.jsonl"
    _trace(path)
    argv = [str(path), "--start", "2", "--end", "3"]
    assert replay.main(argv) != 0
    path.write_text("私有错误", encoding="utf-8")
    assert replay.main(argv) != 0
    result = capsys.readouterr()
    assert not result.out and "私有" not in result.err


def test_mismatched_receipt_must_not_be_replayed_as_an_sdk_error(replay, tmp_path, capsys):
    path = tmp_path / "events.jsonl"
    _trace(path)
    path.write_text(path.read_text(encoding="utf-8").replace("scroll[4] down 5", "click 2"), encoding="utf-8")
    assert replay.main([str(path), "--task", "3", "--start", "2", "--end", "3"]) != 0
    assert not capsys.readouterr().out
