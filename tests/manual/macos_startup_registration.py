# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Read a newly launched app's window without receiving AppKit's startup-complete notification."""

import argparse
import hashlib
import io
import json
import time
from pathlib import Path
from uuid import uuid4

from background_keyboard_workflow import build_fixture
from computer_use import Computer
from computer_use.paths import native_driver
from PIL import Image


def run(output):
    output.mkdir(parents=True)
    bundle = build_fixture(output, "StartupRegistrationProbe", f"local.computer-use.startup-{uuid4().hex}")
    evidence = {"driverSha256": hashlib.sha256(Path(native_driver()["command"]).read_bytes()).hexdigest()}
    try:
        with Computer(allow_global_input=False) as computer:
            app = computer.app(str(bundle))
            started = time.monotonic()
            try:
                observation = app.read(allow_foreground=False)
            finally:
                evidence["readSeconds"] = round(time.monotonic() - started, 3)
            assert "Startup registration fixture" in observation.text, observation.text
            windows = computer.list_windows(app_name=bundle.stem).windows
            (target,) = [row for row in windows if row.title == "Startup registration fixture"]
            image = app.read(view="image", window=target.window_ref, allow_foreground=False).screenshot
            with Image.open(io.BytesIO(image)) as frame:
                color = frame.convert("RGB").getpixel((frame.width // 2, frame.height * 3 // 4))
                evidence.update(imageSize=frame.size, sampledRGB=color)
            red, green, blue = color
            assert green > red + 70 and green > blue + 70, color
    finally:
        (output / "stop").touch()
        state_path = output / "state.json"
        if state_path.exists():
            evidence["receiver"] = json.loads(state_path.read_bytes())
        (output / "evidence.json").write_text(json.dumps(evidence, indent=2))
    state = evidence["receiver"]
    assert state["visible"] and not state["finishedLaunching"] and not state["observedForeground"], state


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output.resolve())
