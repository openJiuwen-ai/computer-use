# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One private UITest program for multi-segment strokes, presses and contact matrices."""

import base64
import gzip
import json
import math
from contextlib import nullcontext
from functools import cache
from itertools import chain
from pathlib import Path
from uuid import uuid4

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.mobile.inputs import check_duration_ms

from .device import BUNDLE


def _interpolate(a, b, fraction):
    return tuple(round(x + (y - x) * fraction) for x, y in zip(a, b))


def single_events(track):
    point = None
    previous = 0
    moved = False
    for event in track:
        kind, at = event["kind"], event["at"]
        if kind == "down":
            point = tuple(map(int, event["point"]))
            moved = False
            yield at, 1, *point
        elif kind == "move":
            target = tuple(map(int, event["point"]))
            for t in range(previous + 10, at, 10):
                yield t, 2, *_interpolate(point, target, (t - previous) / (at - previous))
            point = target
            moved = True
            yield at, 2, *point
        else:
            # A pause after motion needs stationary samples, just as in uinput
            # -k. A delayed UP alone can preserve the previous fling velocity.
            if moved and at > previous:
                for t in range(previous + 10, min(at, previous + 130), 10):
                    yield t, 2, *point
                yield at, 2, *point
                moved = False
            if kind == "up":
                yield at, 3, *point
        previous = at


def _positions(track, times):
    # Include hold boundaries even when the finger hasn't moved yet.
    point = tuple(map(int, track[0]["point"]))
    previous = track[0]["at"]
    i = 0
    for event in track[1:]:
        end = event["at"]
        target = tuple(map(int, event["point"])) if event["kind"] == "move" else point
        while i < len(times) and times[i] <= end:
            yield _interpolate(point, target, (times[i] - previous) / (end - previous)) if end > previous else point
            i += 1
        point, previous = target, end


def _matrix_times(tracks):
    # PointerMatrix has a common contact interval and a common sample clock.
    # Preserve independent move durations and pauses inside that interval.
    start, end = tracks[0][0]["at"], tracks[0][-1]["at"]
    if len(tracks) > 10 or any(t[0]["at"] != start or t[-1]["at"] != end for t in tracks):
        raise local_failure(
            "This HarmonyOS UITest version requires simultaneous multi-finger down and up", "unsupported_operation"
        )
    keys = sorted({e["at"] for track in tracks for e in track})
    knots = list(zip(*(_positions(track, keys) for track in tracks)))
    times = [start]
    for a, b, left, right in zip(keys, keys[1:], knots, knots[1:]):
        # Non-final pointers should travel < 40px per sample so UITest's
        # integer distance/velocity delay is zero for those pointers.
        distance = max(math.dist(u, v) for u, v in zip(left, right))
        step = max(16, math.ceil((end - start) / 900))
        if distance:
            step = min(step, max(1, int(38 * (b - a) / distance)))
        n = math.ceil((b - a) / step)
        times.extend(a + round((b - a) * i / n) for i in range(1, n + 1))
    if len(times) > 1000:
        raise local_failure("UITest supports at most 1000 simultaneous touch samples", "unsupported_operation")
    return times


def matrix_events(tracks, times=None):
    if times is None:
        times = _matrix_times(tracks)
    positions = list(zip(*(_positions(track, times) for track in tracks)))
    for index, frame in enumerate(positions):
        interval = 0
        if index + 1 < len(times):
            # UITest serializes the dwell times of all fingers, with a
            # distance-derived default for the ones carrying zero dwell.
            interval = times[index + 1] - times[index]
            for point, target in zip(frame[:-1], positions[index + 1]):
                interval -= math.floor(math.dist(point, target) / 40)
            interval = max(1, interval)
        for finger, point in enumerate(frame):
            yield interval if finger == len(tracks) - 1 else 0, 2, *point


def _contacts(tracks):
    contacts = []
    for track in tracks:
        first = 0
        for i, event in enumerate(track):
            if event["kind"] == "up":
                stop = i + 1
                contacts.append(track[first:stop])
                first = stop
    return sorted(contacts, key=lambda t: t[0]["at"])


def _corrections(track, times, indices):
    """Which two live vertices contribute to each pre-sampled point? Zero is fixed."""
    previous = track[0]["at"]
    left = i = 0
    for event in track:
        end = event["at"]
        right = indices.get(id(event.get("node")), 0) if "point" in event else left
        while i < len(times) and times[i] <= end:
            if times[i] == end or left == right:
                yield right, right, 0
            else:
                yield left, right, round(10000 * (times[i] - previous) / (end - previous))
            i += 1
        left, previous = right, end


def encode_tracks(tracks):
    contacts = _contacts(tracks)
    blocks = []
    for contact in contacts:
        if not blocks or contact[0]["at"] >= blocks[-1][0][-1]["at"]:
            blocks.append([])
        blocks[-1].append(contact)
    lines = [f"{len(blocks)}\n"]
    for block in blocks:
        fingers = len(block)
        # Only overlapping contacts require the native PointerMatrix.
        if fingers == 1:
            events = list(single_events(block[0]))
            times = [e[0] for e in events]
        else:
            times = _matrix_times(block)
            events = list(matrix_events(block, times))
        start = block[0][0]["at"]
        targets = (e["node"] for e in chain.from_iterable(block) if "node" in e)
        nodes = {id(node): node for node in targets}
        image = any(e.get("image") for t in block for e in t)
        lines.append(f"{start} {fingers} {len(times)} {len(nodes)} {int(image)}\n")
        if not nodes:
            lines.extend(f"{at} {state} {x} {y}\n" for at, state, x, y in events)
            continue
        for node in nodes.values():
            aid = str(node.attrs.get("accessibilityId", ""))
            if not aid.isascii() or not aid.isdecimal() or int(aid) > 0x7FFFFFFF:
                raise local_failure("Cannot track this delayed HarmonyOS contact", "unsupported_operation")
            x, y = node.center
            lines.append(f"{aid} {x} {y} {int(node.slot)}\n")
        indices = {key: i for i, key in enumerate(nodes, 1)}
        columns = zip(*(_corrections(track, times, indices) for track in block), strict=True)
        changes = (item for column in columns for item in column)
        for event, correction in zip(events, changes, strict=True):
            lines.append(" ".join(map(str, event + correction)) + "\n")
    return "".join(lines).encode("ascii")


@cache
def touch_extension():
    try:
        return Path(__file__).with_name("touch.arm64.so").read_bytes()
    except OSError:
        raise local_failure(
            "Install the HarmonyOS touch extension or run native/build.py", "input_unavailable"
        ) from None


@cache
def _compressed_extension():
    return gzip.compress(touch_extension(), mtime=0)


async def _active_ime(device):
    """Use the selected keyboard's window, independent of its vendor or locale."""
    try:
        report = await device.shell("inputMethod", "hidumper -s InputMethodService -a '-a'")
    except ComputerUseError as error:
        if error.code != "execution_failed":
            raise
        return "-"
    for line in report.splitlines():
        if not line.lstrip().startswith("{"):
            continue
        try:
            entries = json.loads(line).get("imeList", ())
            for entry in entries:
                bundle = entry["ime"].partition("/")[0]
                if entry.get("isCurrentIme") in (True, "true") and BUNDLE.fullmatch(bundle) and len(bundle) <= 128:
                    return bundle
        except (AttributeError, ValueError, KeyError, TypeError):
            continue
    return "-"


async def execute(inputs, screen, guards, tracks, *, intent="gesture"):
    device = inputs.device
    program = encode_tracks(tracks)
    ime = await _active_ime(device) if any(e.get("image") for t in tracks for e in t) else "-"
    data = f"{screen.bundle} {ime} ".encode("ascii") + program
    token = uuid4().hex
    name = f"cua_{token}.touch"
    path = f"/data/local/tmp/{name}"
    binary = touch_extension()
    try:
        # A long path can exceed the HDC command limit. The upload is
        # preparation only: it cannot execute, and the final foreground check
        # still follows it. Use private, no-clobber files for the daemon.
        # Fit ordinary strokes into one preparation round trip over Wi-Fi.
        # Larger paths use one staging file, independent of codec availability.
        compressed = getattr(device, "gzip", False)
        payload = _compressed_extension() if compressed else binary
        bulk = (
            device.hdc.staged_file("Touch", "dat", binary + data)
            if len(payload) + len(data) > 11_200
            else nullcontext(None)
        )
        async with bulk as remote:
            if remote:
                module = f"head -c {len(binary)} {remote}"
                load = f"tail -c {len(data)} {remote}"
            else:
                module = f"echo {base64.b64encode(payload).decode()} | base64 -d"
                if compressed:
                    module += " | gzip -dc"
                load = f"echo {base64.b64encode(data).decode()} | base64 -d"
            setup = (
                f"umask 077; p={path}; "
                f'(set -C; : > "$p.done" && {module} > "$p.so" '
                f'&& {load} > "$p") || exit 1; '
                f'chmod 700 "$p.so" && [ "$(wc -c < "$p.so")" -eq {len(binary)} ] '
                f'&& [ "$(wc -c < "$p")" -eq {len(data)} ]'
            )
            await device.shell("prepareTouch", setup, standalone=True)
        check_duration_ms(max(t[-1]["at"] for t in tracks), 20_000)
        limit = max(t[-1]["at"] for t in tracks) // 10 + 300
        command = (
            f"p={path}; "
            """trap 'rm -f "$p" "$p.done" "$p.so"' EXIT HUP INT TERM; """
            f"uitest start-daemon singleness --extension-name {name}.so {token} >/dev/null || exit 2; "
            f'i=0; while [ ! -s "$p.done" ] && [ "$i" -lt {limit} ]; do sleep .01; i=$((i+1)); done; '
            'cat "$p.done"'
        )
        out = (await inputs.send_guarded(screen, guards, False, "gesture", "", command)).strip()
        if out == "changed":
            raise local_failure("The HarmonyOS foreground changed before contact", "stale_target")
        if out == "refused":
            raise local_failure("HarmonyOS UITest could not prepare the touch program", "unsupported_operation")
        if out == "partial":
            raise ComputerUseError(
                {
                    "code": "execution_failed",
                    "detail": "Only part of the gesture was dispatched",
                    "effect": "partial",
                    "target": screen.bundle,
                }
            )
        if out != "complete":
            raise device.hdc.failure("gesture", "touch completion or lift unconfirmed", write=True)
        inputs.steps.append(intent)
    finally:
        await device.hdc.remove_temporary("removeTouch", path, path + ".done", path + ".so")
