# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise real foreground inputs in two disposable AppKit windows, using a local driver."""

import io
import logging
import subprocess
import tempfile
from pathlib import Path
from uuid import uuid4

from background_keyboard_workflow import build_fixture
from computer_use import Computer
from intent_execution_workflow import read_state
from PIL import Image


def run(root):
    name = "ForegroundInputProbe"
    title = uuid4().hex
    bundle = build_fixture(root, name, "local.computer-use.foreground-input-probe", ui_element=False)
    with subprocess.Popen(["open", "-gnW", bundle, "--args", root, title]) as process:
        try:
            read_state(root, lambda state: not state["active"])
            with Computer(input_mode="foreground") as computer:
                windows = computer.list_windows(app_name=name).windows
                target = next(row for row in windows if row.title == f"{title} target")
                sibling = next(row for row in windows if row.title == f"{title} sibling")
                app = computer.app(target.app_id)
                ref = target.window_ref
                initial = app.read(window=ref, view="both")
                with Image.open(io.BytesIO(initial.screenshot)) as image:
                    start = app.point((image.width // 3, image.height * 3 // 4), window=ref)
                    end = app.point((image.width * 2 // 3, image.height * 3 // 4), window=ref)
                editor = app.element("Probe editor", window=ref)
                assert not read_state(root, lambda state: True)["active"]

                def verify(receipt, **expected):
                    assert receipt.status in ("dispatched", "verified"), receipt
                    state = read_state(root, lambda s: s["active"] and s["target"]["key"] and
                                       all(s["target"][k] == v for k, v in expected.items()))
                    assert state["sibling"]["text"] == "sibling" and not state["sibling"]["presses"]
                    logging.getLogger(__name__).info("%s %s", receipt.status, state["target"])

                verify(editor.focus(), text="target")
                verify(editor.type_text("first", replace=True), text="first")
                verify(editor.press_key("Left"), text="first")
                verify(app.type_text("X", window=ref), text="firsXt")
                verify(editor.type_text("", replace=True), text="")
                verify(editor.type_text("drag here"), text="drag here")
                app.press_key("Left", window=sibling.window_ref)
                read_state(root, lambda s: s["sibling"]["key"])
                # Move the window after capture. Its old start point now falls outside the target.
                move = root / "move"
                move.touch()
                read_state(root, lambda _: not move.exists())
                verify(editor.click(), presses=1)
                app.scroll("down", at=start, window=ref)
                read_state(root, lambda s: s["target"]["wheels"] > 0)
                app.drag(start, end, window=ref)
                before = read_state(root, lambda s: s["target"]["drags"] > 0 and s["target"]["releases"] >= 1)
                drag = app.begin_drag(start, window=ref)
                try:
                    drag.move_to(end)
                finally:
                    drag.release()
                read_state(root, lambda s: s["target"]["drags"] > before["target"]["drags"] and
                           s["target"]["releases"] > before["target"]["releases"])
                verify(app.press_key("Left", at=start, window=ref), presses=3)
        finally:
            (root / "stop").touch()
            try:
                process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                process.terminate()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    with tempfile.TemporaryDirectory() as directory:
        run(Path(directory))
