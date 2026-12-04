# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Verify windowless reads and explicit background reopen against the original AppKit receiver."""

import argparse
import json
import os
import platform
import subprocess
import uuid
import warnings
from pathlib import Path

from background_keyboard_workflow import build_fixture
from background_pointer_workflow import read_state
from computer_use import Computer
from computer_use_native_tools.evaluation.provenance import source_parent_runtime_snapshot
from maps_obsidian_background_workflow import verified_driver


def run(output):
    assert os.environ.get("COMPUTER_USE_MACOS_DRIVER") == "parent"
    output.mkdir(parents=True)
    identifier = "local.computer-use.reopen-" + uuid.uuid4().hex
    title = "Reopened document " + uuid.uuid4().hex
    bundle = build_fixture(output, "BackgroundReopenProbe", identifier, ui_element=False)
    expected = source_parent_runtime_snapshot(Path(__file__).resolve().parents[2])
    evidence = {"os": platform.platform(), "source": expected["source"]["source_sha256"]}
    subprocess.run(["open", "-gn", bundle, "--args", output, title], check=True)
    try:
        before = read_state(output, lambda _: True)
        assert before["window"] == -1 and before["reopens"] == 0
        evidence["initial"] = before
        with Computer(allow_global_input=False) as computer:
            app = computer.app(identifier)
            with warnings.catch_warnings(record=True) as notices:
                warnings.simplefilter("always")
                passive = app.read(view="tree", allow_foreground=True)
            assert any("background" in str(item.message) for item in notices)
            evidence["driver"] = verified_driver(computer, expected["driver"], None)
            evidence["passive_read"] = passive.text
            state = read_state(output, lambda _: True)
            assert state["window"] == -1 and state["reopens"] == 0
            result = app.reopen()
            evidence["first"] = {"status": result.status, "detail": result.detail,
                                 "observation": result.observation.text if result.observation else None}
            after = read_state(output, lambda row: row["visible"] and row["reopens"] == 1)
            assert result.status == "dispatched" and result.observation and title in result.observation.text
            assert after["pid"] == before["pid"] and after["window"] > 0 and after["title"] == title
            window, = [row for row in computer.list_windows(app_name=bundle.stem).windows if row.title == title]
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", FutureWarning)
                fixed = app.read(view="image", window=window.window_ref, allow_foreground=True)
            assert fixed.screenshot
            evidence["fixed_image_bytes"] = len(fixed.screenshot)
            second = app.reopen()
            evidence["second"] = {"status": second.status, "detail": second.detail}
            assert second.status == "verified"
            final = read_state(output, lambda _: True)
            assert final["pid"] == before["pid"] and final["window"] == after["window"] and final["reopens"] == 1
            evidence["final"] = final
            evidence["verified"] = True
    finally:
        path = output / "state.json"
        if path.exists():
            evidence["last_state"] = json.loads(path.read_text())
        (output / "result.json").write_text(json.dumps(evidence, indent=2, ensure_ascii=False))
        (output / "stop").touch()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for the fixture and evidence")
    run(parser.parse_args().output.resolve())
