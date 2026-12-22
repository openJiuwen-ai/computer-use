# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Opt-in macOS smoke test. Open the scheduling form once, without filling or submitting it."""

import logging
import re
import time
from io import BytesIO

from computer_use import Computer
from computer_use.session.results import display_read_results
from PIL import Image

logger = logging.getLogger(__name__)


def check_form(computer, windows):
    for item in windows:
        if item.title == "腾讯会议":
            continue
        app = computer.app(item.app_id)
        text = app.read(window=item.window_ref, view="tree", full=True).text
        if "请输入会议主题" in text and "选择会议时长" in text:
            return True
    return False


def run(computer):
    name = "腾讯会议"
    start = time.monotonic()
    windows = computer.list_windows(app_name=name).windows
    if check_form(computer, windows):
        raise RuntimeError("A form was already open. No click was sent.")
    if not windows:
        app = computer.app(name)
        tree = app.read(view="tree", full=True).text
        if "call app.reopen()" in tree:
            tree = app.reopen().observation.text
        refs = re.findall(r'^Window (\d+)(?:: "腾讯会议"|, App: "腾讯会议")', tree, re.MULTILINE)
        if len(refs) != 1 or "请输入会议主题" in tree:
            raise RuntimeError("Cannot establish a unique scheduling home window.")
        ref = int(refs[0])
    else:
        (main,) = [item for item in windows if item.title == name]
        app = computer.app(main.app_id)
        ref = main.window_ref
    observation = app.read(window=ref, view="both", full=True, visual="always")
    if not observation.visual:
        raise RuntimeError("No OCR evidence for a scheduling control.")
    labels = observation.visual.elements
    if not any("加入会议" in item.label for item in labels) or "请输入会议主题" in observation.text:
        raise RuntimeError("Not on the meeting home screen.")
    (label,) = [item for item in labels if re.fullmatch(r"预[定订]会议[～~、∨]?", item.label)]
    # This fixture uses split buttons. The label opens a dropdown. Verify the blue primary tile above it.
    x, y = label.center
    with Image.open(BytesIO(observation.screenshot)) as image:
        tile = image.convert("RGB")
    column = round(x) - 21
    if column < 0 or round(y) < 110 or round(x) >= tile.width or round(y) > tile.height:
        raise RuntimeError("Scheduling tile falls outside the observed image.")
    blue = []
    for row in range(round(y) - 110, round(y) - 15):
        red, green, value = tile.getpixel((column, row))
        if value > 195 and value > red + 90 and value > green + 60:
            blue.append(row)
    if len(blue) < 55 or blue[-1] - blue[0] > 85:
        raise RuntimeError("No primary action tile matched the scheduling label.")
    point = app.point((round(x), (blue[0] + blue[-1]) // 2), window=ref)
    result = computer.click(target=point)
    logger.info("Window-bound click %s", result.status)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        current = computer.list_windows(app_name=name).windows
        if check_form(computer, current):
            logger.info("Form verified in %.2fs. No submission.", time.monotonic() - start)
            return
        time.sleep(0.2)
    raise RuntimeError("Form unconfirmed after one click. Inspect the current window before proceeding.")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    with Computer() as desktop, display_read_results(lambda *_: None):
        run(desktop)
