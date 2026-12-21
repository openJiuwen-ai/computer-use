# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Measure first discovery through verified effect in a fresh SDK session on macOS."""

import argparse
import json
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

from background_keyboard_workflow import build_fixture
from computer_use import Computer
from macos_activity_transitions import observe, settled_after_close


def trial(path, bundle, identifier, *, optimized, warm):
    path.mkdir()
    process = subprocess.Popen(["open", "-gnW", bundle, "--args", path, "--activity-button", "--count-actions"])
    try:
        observe(path, lambda state: state["actions"] == [])
        with redirect_stdout(None), Computer(allow_global_input=False) as computer:
            def find():
                if not optimized:
                    (item,) = [app for app in computer.list_apps() if app.identifier == identifier and app.is_running]
                    return item.id, None
                catalogue = computer.list_windows(app_name=bundle.stem)
                # The fixture has one window. A catalogue can omit titles without screen capture.
                # The scoped tree must still show this run's unique identifier before the click.
                (row,) = catalogue.windows
                return row.app_id, row.window_ref

            if warm:
                find()
            start = perf_counter()
            app_id, window = find()
            app = computer.app(app_id)
            before = app.read(view="tree", window=window, full=True)
            assert path.name in before.text and "Completed 0 runs" in before.text
            result = app.element("Run once", window=window).click()
            after = result.observation
            reused = optimized and after is not None and "Completed 1 run." in after.text
            if not reused:
                after = app.read(view="tree", window=window, full=True)
            assert "Completed 1 run." in after.text
            elapsed = perf_counter() - start

        # The independent receiver catches duplicate writes and foreground changes
        # even when a snapshot happened to contain the desired intermediate count.
        state = settled_after_close(path)
        assert state["actions"] == ["button"], state
        return {
            "optimized": optimized, "warm": warm, "ms": round(elapsed * 1000, 2), "reused": reused,
            "local_activations": state["activations"], "frontmost_seen": state["frontmostSeen"],
        }
    finally:
        (path / "stop").touch()
        process.wait(timeout=10)


def run(directory, rounds):
    identifier = f"local.computer-use.verify-{uuid4().hex}"
    bundle = build_fixture(directory, "ApplicationActivityProbe", identifier, ui_element=False)
    for index in range(rounds):
        for warm in (False, True):
            for optimized in (False, True) if index % 2 == 0 else (True, False):
                result = trial(directory / uuid4().hex, bundle, identifier, optimized=optimized, warm=warm)
                sys.stdout.write(json.dumps({"round": index + 1, **result}) + "\n")
                sys.stdout.flush()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=3)
    with TemporaryDirectory() as folder:
        run(Path(folder).resolve(), parser.parse_args().rounds)
