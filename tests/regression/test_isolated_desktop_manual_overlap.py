# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import json
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="The macOS acceptance harness imports POSIX user data")


def test_physical_round_waits_for_a_new_key_in_the_focused_receiver(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "manual"))
    import macos_isolated_desktop as acceptance

    log = tmp_path / "events.jsonl"
    log.touch()

    def append(at, **updates):
        event = {"kind": "key", "down": True, "active": True, "fixtureGenerated": False, "characters": "1", "uptime": at}
        event.update(updates)
        with log.open("a") as file:
            file.write(json.dumps(event) + "\n")

    def wait_for_sample(folder, matches, timeout):
        assert folder == tmp_path and timeout == 15
        append(9.9)
        append(10.1, fixtureGenerated=True)
        append(10.2, active=False)
        append(10.3, down=False)
        append(10.4, characters="x")
        assert not matches({"key": True})
        append(11.0)
        assert not matches({"key": False})
        assert matches({"key": True})

    monkeypatch.setattr(acceptance, "state", wait_for_sample)
    clock = iter((10.5, 11.1))
    monkeypatch.setattr(acceptance.time, "monotonic", lambda: next(clock))
    assert acceptance.wait_for_physical_key(tmp_path, clicked_at=10.0) == (10.5, 11.1)


def test_physical_round_reports_expired_wait(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "manual"))
    import macos_isolated_desktop as acceptance

    def timeout(*args, **kwargs):
        raise TimeoutError("waiting for physical input")

    monkeypatch.setattr(acceptance, "state", timeout)
    with pytest.raises(TimeoutError, match="waiting for physical input"):
        acceptance.wait_for_physical_key(tmp_path, clicked_at=10.0)
