# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Offline checks for paired scoring and the synthetic protocol probe."""

import asyncio
import json
import sys
from types import SimpleNamespace

import pytest
from manual import qwen_overlap
from manual.live import lab, realtime_pairs


def test_only_effective_actions_count_and_no_timing_credit_for_silence():
    timeline = [
        {"event": "output_started", "ms": 1000},
        {"event": "response_done", "ms": 1700},
        {"event": "revision", "ms": 1710, "retired": 1},
    ]
    row = {
        "total_ms": 3400,
        "tools": [{"start": 100, "end": 200, "statuses": []}, {"start": 900, "end": 1400, "statuses": ["verified"]}],
        "metrics": {"timeline": timeline},
    }
    marks = {"end_ms": 2000, "first_clear_ms": 800, "correction_ms": 1510}
    values = realtime_pairs.measurements(row, marks)
    assert values == {
        "remaining_ms": 1400,
        "lead_ms": 1100,
        "early": True,
        "first_step_latency_ms": 100,
        "output_overlap_ms": 400,
        "retire_latency_ms": 200,
    }
    rows = [{**row, **values, "pair": 0, "arm": key, "ok": key != "A"} for key in "AC"]
    assert realtime_pairs.summarize(rows)["C"]["remaining_ms"] is None
    rows[0]["ok"] = True
    assert realtime_pairs.summarize(rows)["C"]["remaining_ms"] == 1400


def test_archived_extra_arm_does_not_change_pair_scores():
    row = {"case": "cars", "pair": 0, "ok": True, "remaining_ms": 100}
    paired = [{**row, "arm": arm} for arm in "AC"]
    expected = realtime_pairs.summarize(paired)
    assert set(expected) == {"A", "C"}
    assert expected["C"]["paired_passes"] == 1
    for passed in (True, False):
        old = {**row, "arm": "B", "ok": passed, "remaining_ms": 9999}
        assert realtime_pairs.summarize([*paired, old]) == expected


def test_pair_scheduler_alternates_two_checkouts(monkeypatch, tmp_path):
    recording = tmp_path / "cars.wav"
    recording.write_bytes(b"fixture")
    options = SimpleNamespace(
        baseline=tmp_path / "base",
        output=tmp_path / "out.jsonl",
        recordings=tmp_path,
        cases=["cars"],
        tree_only=False,
        max_calls=8,
        pairs=2,
    )
    launches = []

    def run(command, *, cwd, **kwargs):
        launches.append((cwd, command[4]))
        return SimpleNamespace(stdout='{"ok":true}')

    monkeypatch.setattr(realtime_pairs, "recording", lambda *_: (recording, {}))
    monkeypatch.setattr(
        realtime_pairs.subprocess, "check_output", lambda cmd, **kw: realtime_pairs.BASE if "HEAD" in cmd else ""
    )
    monkeypatch.setattr(realtime_pairs.subprocess, "run", run)
    realtime_pairs.run(options)
    baseline = (options.baseline, "A")
    current = (realtime_pairs.ROOT, "C")
    assert launches == [baseline, current, current, baseline]
    trials = [json.loads(line) for line in options.output.read_text().splitlines()]
    assert [(row["pair"], row["arm"]) for row in trials] == [(0, "A"), (0, "C"), (1, "C"), (1, "A")]


def test_retired_trial_cannot_start_a_paid_session(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(sys, "argv", ["pairs", "--recordings", str(tmp_path), "--trial", "cars", "B"])
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    with pytest.raises(SystemExit):
        realtime_pairs.main()
    assert "--trial" in capsys.readouterr().err.split("error:")[-1]


def test_revision_fixture_and_isolated_form(monkeypatch, tmp_path):
    import hashlib

    data = json.dumps([{"Origin": "Europe"}]).encode()
    monkeypatch.setattr(lab, "HOME", tmp_path)
    monkeypatch.setattr(lab, "DIGEST", hashlib.sha256(data).hexdigest())
    (tmp_path / "cars.json").write_bytes(data)
    assert "德国" not in lab.prepare("cars").read_text()
    variant = lab.prepare("revision").read_text()
    assert "德国" in variant and "Germany" in variant and "fixture 105" in variant
    assert realtime_pairs.score("revision", "德国 · 4 缸 · 马力最高 匹配 2 辆 首位 · fixture 105", "")["state"]
    assert not realtime_pairs.score("revision", "欧洲 · 4 缸 · 马力最高 匹配 2 辆 首位 · fixture 105", "")["state"]
    assert realtime_pairs.score("form", "提交次数 1", "")["state"]
    for count in ("0", "2", "11"):
        assert not realtime_pairs.score("form", "提交次数 " + count, "")["state"]


def test_probe_separates_accepted_media_from_real_understanding(monkeypatch):
    monkeypatch.setenv("DASHSCOPE_API_KEY", "local")
    monkeypatch.setenv("DASHSCOPE_WORKSPACE_ID", "fixture")

    async def run():
        probe = qwen_overlap.Probe("incremental")
        probe._state = "input"
        events = []

        async def send(kind, **fields):
            events.append(kind)
            if kind == "input_audio_buffer.commit":
                probe.commits += 1
                if probe.commits == 1:
                    from computer_use_agent.realtime.session import FunctionCall

                    probe._pending = ("test",)
                    probe.calls.put_nowait((90, FunctionCall("test", "reserve", {"word": "青松"})))

        monkeypatch.setattr(probe, "_send", send)
        options = SimpleNamespace(split_ms=100, end_ms=200, old="青松", new="白鹭", hold=0.01)

        async def late(name, timeout):
            if name == "reserve":
                return await probe.calls.get()
            raise TimeoutError

        monkeypatch.setattr(probe, "expect", late)
        await probe.experiment(bytes(6400), bytes(3200), options)
        assert probe.trace["early_decision"] and probe.trace["commit_observed_during_hold"]
        assert not probe.trace["response_before_receipt"] and "frame_understood" not in probe.trace
        assert events.index("input_image_buffer.append") < events.index("conversation.item.create")

    asyncio.run(run())


def test_cleanup_receipt_cannot_be_the_first_action():
    row = {
        "metrics": {},
        "total_ms": 3000,
        "tools": [{"tool": "computer_use_reset", "start": 500, "statuses": ["dispatched"]}],
    }
    assert realtime_pairs.measurements(row, {"end_ms": 1500, "first_clear_ms": 300})["lead_ms"] is None


def test_window_loss_preserves_cost_and_stops_invalid_pairs():
    row = {"arm": "C", "pair": 0, "metrics": {"input_tokens": 1200}, "tools": []}

    def missing_tree():
        raise RuntimeError("Lost the original Use Case window")

    realtime_pairs.verify_trial(row, "cars", missing_tree, "")
    assert row["failure"] == "verification_unavailable" and not row["ok"]
    unavailable = {"ok": False, "arm": "C", "pair": 1, "failure": "fixture_unavailable"}
    stats = realtime_pairs.summarize([row, unavailable])["C"]
    assert stats["attempts"] == 1 and stats["fixture_failures"] == 1
    assert stats["input_tokens"] == 1200 and stats["lead_ms"] is None


@pytest.mark.parametrize("typed", [True, False])
def test_offline_probe_uses_one_confirmed_call_and_no_desktop(monkeypatch, typed):
    from manual import qwen_realtime
    from peer import Peer

    peer = Peer(monkeypatch)
    requests = []

    def answer():
        requests.append(len(peer.outgoing))
        if len(requests) == 1:
            arguments = {} if typed else {"first": "red", "second": "blue"}
            peer.complete(("advance" if typed else "report_colors", "probe", arguments))
        else:
            result = json.dumps({"initial": "red", "middle": "purple", "final": "green"}) if typed else "OK-47"
            peer.reply("response.text.delta", delta=result)
            peer.complete()

    peer.on_request = answer
    if typed:
        asyncio.run(qwen_realtime.check_text())
    else:

        async def no_pacing(_delay):
            return None

        monkeypatch.setattr(qwen_realtime.asyncio, "sleep", no_pacing)
        wav = SimpleNamespace(getnframes=lambda: 51200, readframes=lambda count: bytes(2 * count))
        asyncio.run(qwen_realtime.check(wav))
    assert len(requests) == 2 and peer.closed
    assert peer.outputs() == {"probe": {"completed": True} if typed else {"receipt": "OK-47"}}
    assert sum(item["type"] == "input_image_buffer.append" for item in peer.outgoing) == (3 if typed else 2)
