# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Check the public image, current AX value and native point input against independent browser receipts."""

import argparse
import json
import time
from io import BytesIO
from pathlib import Path

from computer_use import Computer
from computer_use.session.results import display_read_results
from PIL import Image, ImageChops, ImageFilter
from sdk_real import browser_page, measure, percentile

PAGE = """<!doctype html><meta charset=utf-8><title>__TITLE__</title>
<style>
body {margin: 48px}
button {width:220px; height:100px; border:none; background:#fa1598; color:white}
</style>
<button>Switch color</button><h2>Frame 0 end</h2>
<script>
let i = 0;
document.querySelector('button').onclick = event => {
    i++;
    event.currentTarget.style.background = i % 2 ? '#02b8f4' : '#fa1598';
    document.querySelector('h2').textContent = 'Frame '+i+' end';
    fetch('/__TOKEN__/' + (event.isTrusted ? i : 'synthetic'));
};
</script>"""


# Compare channel dominance. A wide-gamut display can change the
# numeric RGB triplets by over 70 levels for saturated CSS colors.
def is_state(rgb, step):
    r, g, b = rgb[:3]
    if step % 2:
        return b > 190 and g > 130 and r < 130
    return r > 185 and g < 110 and 100 <= b <= 195


def target(image):
    preview = image.convert("RGB").reduce(4)
    red, green, blue = preview.split()
    mask = ImageChops.multiply(red.point(lambda r: 255 if r > 185 else 0), green.point(lambda g: 255 if g < 110 else 0))
    mask = ImageChops.multiply(mask, blue.point(lambda b: 255 if 100 <= b <= 195 else 0))
    # Ignore small browser icons. Require a large, solid patch on the fixture.
    box = mask.filter(ImageFilter.MinFilter(5)).getbbox()
    if box is None:
        raise ValueError("No colored button on first frame")
    left, top, right, bottom = (value * 4 for value in box)
    if not 150 <= right - left <= 330 or not 65 <= bottom - top <= 150:
        raise ValueError(f"Ambiguous colored button {box}")
    return (left + (right - left) // 5, (top + bottom) // 2)


def exercise(computer, title, events, args, report):
    def matches():
        return [w for w in computer.list_windows(app_name=args.browser).windows if title in (w.title or "")]

    (window,) = matches()
    app = computer.app(window.app_id)
    scope = {"window": window.window_ref}

    def read():
        obs = app.read(view="both", full=True, **scope)
        return obs.text, obs.screenshot

    def verify(data, number, point=None):
        text, raw = data
        if f"Frame {number} end" not in text or "Switch color" not in text or title not in text:
            raise ValueError(f"Wrong AX state at step {number}")
        with Image.open(BytesIO(raw)) as image:
            point = point or target(image)
            color = image.getpixel(point)[:3]
            if not is_state(color, number):
                raise ValueError(f"Wrong displayed pixels at step {number}, color {color}")
            return point

    try:
        initial, report["first_read_ms"] = measure(read)
        xy = verify(initial, 0)
        for i in range(1, args.samples + 1):
            row = {}
            point, row["point"] = measure(app.point, xy, **scope)
            started = time.perf_counter()
            action, row["click"] = measure(app.click, at=point, observe=args.observe)
            # Start reading immediately. Receipt polling and pixel inspection
            # must not give the compositor any extra time before collection.
            data, row["both"] = measure(read)
            row["click_and_read"] = round((time.perf_counter() - started) * 1000, 3)
            if not action.impact or not any(
                effect.transport == "globalHID"
                for attempt in action.impact.attempts
                if attempt.actual
                for effect in attempt.actual.effects
            ):
                raise ValueError(f"No HID evidence at step {i}")
            if events.get(timeout=2) != str(i) or not events.empty():
                raise ValueError(f"Wrong browser receipt at step {i}")
            verify(data, i, xy)
            report["samples"].append(row)
    finally:
        current = matches()
        if len(current) == 1 and current[0].window_ref == window.window_ref:
            app.press_key("cmd+w", **scope)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", choices=("Safari", "Google Chrome"), required=True)
    parser.add_argument("--samples", type=int, default=50)
    parser.add_argument("--observe", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.samples < 1:
        parser.error("Choose a positive sample count")
    report = {"browser": args.browser, "requested": args.samples, "observe": args.observe, "samples": []}
    try:
        with (
            browser_page(args.browser, 1, "static", page=PAGE) as (title, events),
            Computer(input_mode="foreground") as computer,
            display_read_results(lambda _: None),
        ):
            exercise(computer, title, events, args, report)
    finally:
        rows = report["samples"]
        report["ms"] = {name: percentile([row[name] for row in rows]) for name in rows[0]} if rows else {}
        report["verified"] = len(rows)
        print({k: v for k, v in report.items() if k != "samples"}, flush=True)  # noqa: T201
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
