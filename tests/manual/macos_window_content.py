# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check native window ownership, blind AX discovery, and delivery to a disposable control."""

import argparse
import subprocess
from pathlib import Path
from uuid import uuid4

from background_keyboard_workflow import build_fixture
from computer_use import Computer
from intent_execution_workflow import read_state


def run(output):
    output.mkdir(parents=True, exist_ok=True)
    title = uuid4().hex
    bundle = build_fixture(output, "WindowContentProbe", "local.computer-use.content-" + title)
    process = subprocess.Popen(["open", "-gnW", bundle, "--args", output, title])
    mode = output / "mode"
    try:
        before = read_state(output, lambda state: state["mode"] == "sparse")
        assert before["front"] != before["pid"]
        with Computer(allow_global_input=False) as computer:
            (window,) = [w for w in computer.list_windows(app_name=bundle.stem).windows if w.title == title]
            app = computer.app(window.app_id)
            for state in (
                "sparse",
                "covered",
                "nested",
                "empty",
                "separate",
                "flattened",
                "foreign-child",
                "anonymous",
                "ordinary",
                "partial-web",
            ):
                mode.write_text(state)
                read_state(output, lambda observed, state=state: observed["mode"] == state)
                tree = app.read(view="tree", window=window.window_ref, full=True).text
                (output / f"{state}.txt").write_text(tree)
                if state == "covered":
                    assert title + " sibling icon" not in tree and title + " sibling poster" not in tree, tree
                    assert title + " icon" not in tree and title + " poster" not in tree, tree
                    sibling = next(
                        w for w in computer.list_windows(app_name=bundle.stem).windows if w.title.endswith(" sibling")
                    )
                    sibling_tree = app.read(view="tree", window=sibling.window_ref, full=True).text
                    assert title + " sibling icon" in sibling_tree and title + " sibling poster" in sibling_tree, (
                        sibling_tree
                    )
                    continue
                if state in ("nested", "empty"):
                    assert title + " icon" not in tree and title + " poster" not in tree, tree
                    continue
                if state == "anonymous":
                    assert tree.count("Window bounds") == 2, tree
                    continue
                assert title + " icon" in tree and title + " poster" in tree, tree
                if state == "partial-web":
                    assert title + " sibling poster" not in tree, tree
                    app.element(title + " poster", window=window.window_ref, fresh=True)
                if state == "foreign-child":
                    assert title + " sibling icon" not in tree, tree
                if state == "ordinary":
                    assert "window_content_branch" not in tree
                if state == "sparse":
                    for fresh in (False, True):
                        icon = app.element(title + " icon", window=window.window_ref, fresh=fresh)
                        assert title + " icon" in icon.read().text
            mode.write_text("dismiss")
            ready = read_state(output, lambda state: state["mode"] == "dismiss" and state["attached"])
            assert ready["front"] == before["front"] and ready["target"] == [0, 0]
            sheet = next(
                w for w in computer.list_windows(app_name=bundle.stem).windows if not w.title or w.title == title
            )
            tree = app.read(view="tree", window=sheet.window_ref, full=True).text
            (output / "dismiss.txt").write_text(tree)
            icon_row = next(line for line in tree.splitlines() if "Window bounds" in line and ", 24, 24)" in line)
            receipt = app.element(int(icon_row.split()[0]), window=sheet.window_ref).click()
            assert receipt.status in ("dispatched", "verified"), receipt
            final = read_state(output, lambda state: state["dismissals"] == 1 and not state["attached"])
            assert final["ownerVisible"] and not final["targetVisible"]
            assert final["target"] == [1, 1] and final["poster"] == [0, 0] and final["sibling"] == [0, 0, 0, 0]
            assert final["front"] == before["front"] and final["targetFrontAtEvent"] == [
                before["front"],
                before["front"],
            ]
    finally:
        mode.write_text("stop")
        process.wait(timeout=10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output.resolve())
