# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Verify the warm-window Maps → Obsidian flow through published SDK calls.

Use the Chinese UI and disposable, already running Maps/Obsidian windows.
Start Maps at the map or route overview, with no open route editor. Use an
Obsidian window in the supplied test vault with no open modal. Keep an
independent window in front, overlapping the target windows, with stable focus.
This harness preserves evidence and app state at the first unverified action.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import re
import subprocess
import sys
import traceback
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, is_dataclass
from hashlib import sha256
from io import BytesIO
from itertools import pairwise
from math import isclose, isfinite
from os import environ, fsdecode, link
from pathlib import Path
from statistics import StatisticsError, correlation
from tempfile import TemporaryDirectory
from time import monotonic, sleep, time
from typing import TypeVar
from unicodedata import normalize
from urllib.parse import unquote

from computer_use import App, Computer, ComputerUseError, Observation, WindowChoice
from computer_use.diagnostics import set_diagnostic_handler
from computer_use.native.macos_app import prepare_window_sharing
from computer_use.paths import MACOS_PARENT_DRIVER
from computer_use.protocol.captures import capture_metadata
from computer_use.session.images import image_metadata
from computer_use_native_tools.evaluation.provenance import (
    read_engine_snapshot,
    runtime_snapshot,
    source_parent_runtime_snapshot,
    verify_source_parent_proof,
)
from PIL import Image, ImageFilter

T = TypeVar("T")
ROOT = Path(__file__).resolve().parents[2]
OBSERVER = Path(__file__).with_name("fixtures") / "BackgroundDesktopObserver.swift"
MEDIA_BUTTON = "添加媒体文件（点击或拖动）"
MAPS_DETAIL_CLICK = "maps-open-detail-hotspot"
SHARING_TEARDOWN_EVENTS = {
    "window_sharing_started", "window_sharing_stopped", "window_sharing_stop_failed", "window_sharing_interrupted",
    "driver_shutdown",
}
ROW = re.compile(r"^\s*(?:Region[^:]*:\s*)?(\d+)\s+(.+)$")
ROW_INDENT = 4
PROPERTY = re.compile(r'(?:^|, |\) )(Value|Selected text): ("(?:[^"\\]|\\.)*"|[^,]+)')
GEOMETRY = re.compile(r'^\s*"geometry.bounds": (\{.*})$', re.MULTILINE)
WINDOW_ROOT = re.compile(r"(?m)^\s*(\d+) standard window(?:\s|$)")
FILE_PROMPT = "输入以切换或创建文件"
PALETTE_PROMPT = "选择命令"
MAX_DESKTOP_SAMPLE_GAP_MS = 250
PICKER_POST_EXIT_SECONDS = 5


def observer_time_ns() -> int:
    # The Swift desktop observer stamps events with this same macOS clock.
    from time import CLOCK_MONOTONIC_RAW, clock_gettime_ns

    return clock_gettime_ns(CLOCK_MONOTONIC_RAW)


def wait_for(check: Callable[[], T], detail: str, timeout: float = 8.0) -> T:
    deadline = monotonic() + timeout
    while True:
        value = check()
        if value:
            return value
        if monotonic() >= deadline:
            raise RuntimeError(detail)
        sleep(0.2)


def json_default(value):
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, Mapping):
        return dict(value)
    return str(value)


def emit_json(path: Path, value: object):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=json_default) + "\n", encoding="utf-8")


def image_suffix(image: bytes) -> str:
    if image.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if image.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    raise ValueError("The SDK did not deliver recognizable PNG or JPEG bytes")


def save_attachment(image: bytes, vault: Path) -> tuple[Path, str]:
    digest = sha256(image).hexdigest()
    dest = vault / ("路线总览-" + digest + image_suffix(image))
    with TemporaryDirectory(dir=vault, prefix=".cua-") as path:
        temporary = Path(path) / "image.tmp"
        temporary.write_bytes(image)
        try:
            link(temporary, dest)
        except FileExistsError:
            if dest.is_symlink() or not dest.is_file() or dest.read_bytes() != image:
                raise ValueError(f"Existing attachment does not match this screenshot: {dest}") from None
    return dest, digest


def read_board(path: Path) -> dict | None:
    try:
        content = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    # A named new Obsidian canvas can stay zero bytes until its first edit.
    if not content:
        return {"nodes": [], "edges": []}
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        return None


def board_attachment(board: dict, vault: Path, attachment: Path) -> dict | None:
    files = [node for node in board["nodes"] if node["type"] == "file"]
    expected = attachment.resolve()
    matches = [node for node in files if (vault / node["file"]).resolve() == expected]
    if len(matches) > 1:
        raise RuntimeError("One requested import produced multiple file nodes")
    if matches:
        return matches[0]
    return None


def added_attachment(before: dict, after: dict, vault: Path, attachment: Path) -> dict | None:
    inserted = board_attachment(after, vault, attachment)
    if inserted is None:
        return None
    original_nodes = sorted(before["nodes"], key=lambda node: node["id"])
    other_nodes = sorted((node for node in after["nodes"] if node is not inserted), key=lambda node: node["id"])
    original_edges = sorted(before["edges"], key=lambda edge: edge["id"])
    current_edges = sorted(after["edges"], key=lambda edge: edge["id"])
    if other_nodes != original_nodes or current_edges != original_edges:
        raise RuntimeError("Import modified an existing canvas node or connection, or added an unrelated node")
    return inserted


def events(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.endswith("}")]


def window_samples_at_press(rows: list[dict], wid: int, pressed: int, returned: int) -> list[tuple[int, list[float]]] | None:
    """Find fresh independent window geometry on both sides of the native press."""
    frames = []
    state = None
    for row in rows:
        if row.get("event") == "state":
            state = row["state"]
        if row.get("event") in ("state", "sample") and state is not None:
            sampled = row.get("sampledAtNs")
            if type(sampled) is not int or sampled <= 0 or (frames and sampled <= frames[-1][0]):
                return None
            frames.append((sampled, state.get("overlappingTargetFrames", {}).get(str(wid))))
    first = next((index for index in range(len(frames) - 1, -1, -1) if frames[index][0] <= pressed), None)
    last = next((index for index, (sampled, _) in enumerate(frames) if sampled >= returned), None)
    if first is None or last is None:
        return None
    bracket = frames[first : last + 1]
    if max(
        pressed - bracket[0][0], bracket[-1][0] - returned,
        max((right[0] - left[0] for left, right in pairwise(bracket)), default=0),
    ) > MAX_DESKTOP_SAMPLE_GAP_MS * 1_000_000:
        return None
    rectangles = [frame for _, frame in bracket]
    if any(
        not isinstance(frame, list) or len(frame) != 4 or any(
            type(value) not in (int, float) or not isfinite(value) for value in frame
        ) for frame in rectangles
    ):
        return None
    return bracket


class DesktopMonitor:
    def __init__(self, directory: Path, *, target_bundles: tuple[str, ...] = ()):
        self.directory = directory
        self.target_bundles = target_bundles
        self.stop = directory / "desktop.stop"
        self.processes: list[subprocess.Popen] = []
        self._observer: Path | None = None
        self.picker_driver_closed_ns: int | None = None

    def window_identity(
        self, wid: int, bundle_id: str, app_name: str, *, unique_frame: bool = True,
    ) -> tuple[int, float, tuple[float, ...]]:
        observer = self.directory / "observer"
        mode = "window-identity" if unique_frame else "window-frame"
        record = json.loads(subprocess.check_output([str(observer), mode, str(wid), bundle_id], timeout=5))
        if (
            record.get("event") != "identity" or record.get("window") != wid
            or record.get("bundle") != bundle_id or record.get("name") != app_name
        ):
            raise RuntimeError("The independent observer could not bind the requested application window")
        return record["pid"], record["launched"], tuple(record["frame"])

    def observer_executable(self) -> Path:
        if self._observer is None:
            observer = self.directory / "observer"
            subprocess.run(["swiftc", str(OBSERVER), "-o", str(observer)], check=True, timeout=45)
            self._observer = observer
        return self._observer

    def require_picker_admission(self) -> dict:
        command = [str(self.observer_executable()), "picker-admission"]
        snapshot = json.loads(subprocess.check_output(command, timeout=5))
        emit_json(self.directory / "picker-admission.json", snapshot)
        if isinstance(snapshot, dict) and snapshot.get("event") == "error":
            raise RuntimeError(snapshot.get("detail") or "The desktop blocked picker setup")
        sampled = snapshot.get("sampledAtNs") if isinstance(snapshot, dict) else None
        pid = snapshot.get("pid") if isinstance(snapshot, dict) else None
        if (
            not isinstance(snapshot, dict) or snapshot.get("event") != "clear" or snapshot.get("systemWindowIDs") != []
            or type(pid) is not int or pid <= 0 or type(sampled) is not int or sampled <= 0
            or not 0 <= observer_time_ns() - sampled
            <= MAX_DESKTOP_SAMPLE_GAP_MS * 1_000_000
        ):
            raise RuntimeError("No recent clear desktop observation was available before picker setup")
        return snapshot

    def start(self):
        observer = self.observer_executable()
        path = self.start_process(observer, "windows", *self.target_bundles)
        initial = wait_for(lambda: next(iter(events(path)), None), "Window observer did not start")
        if initial.get("event") != "start":
            raise RuntimeError(initial.get("detail", "Window observer startup failed"))
        focus = self.start_process(observer, "focus", str(initial["pid"]))
        wait_for(lambda: next(iter(events(focus)), None), "Focus observer did not start")

    def start_process(self, observer: Path, name: str, *args: str) -> Path:
        path = self.directory / f"{name}.jsonl"
        with path.open("w", encoding="utf-8") as stream:
            self.processes.append(subprocess.Popen([str(observer), name, str(self.stop), *args], stdout=stream))
        return path

    @staticmethod
    def system_window_ids(windows: list[dict]) -> list[int]:
        return sorted({
            window for row in windows if row["event"] == "state"
            for window in row["state"].get("systemWindowIDs", ())
        })

    @staticmethod
    def window_interference(windows, states):
        initially = windows[0].get("pid") if windows and windows[0]["event"] == "start" else None
        activations = [row["pid"] for row in windows if row["event"] == "activation"]
        foreground_changed = bool(activations) or (
            initially is not None and any(state["pid"] > 0 and state["pid"] != initially for state in states)
        )
        return activations, foreground_changed, any(state["overlapAbove"] for state in states)

    def require_no_interference(self):
        window_log, focus_log = (self.directory / name for name in ("windows.jsonl", "focus.jsonl"))
        windows = events(window_log) if window_log.is_file() else []
        if self.system_window_ids(windows):
            raise RuntimeError("A system permission window was observed during the workflow")
        states = [row["state"] for row in windows if row["event"] == "state"]
        _, foreground_changed, target_on_top = self.window_interference(windows, states)
        if foreground_changed:
            raise RuntimeError("The foreground changed during the workflow")
        if target_on_top:
            raise RuntimeError("A target window rose above the original foreground window during the workflow")
        if focus_log.is_file() and any(row["event"] == "focus" and row["state"] == "changed" for row in events(focus_log)):
            raise RuntimeError("The original focus changed during the workflow")

    def finish(self, target_windows=()):
        closed_at = self.picker_driver_closed_ns
        if closed_at is not None and len(self.processes) == 2:
            until = closed_at + PICKER_POST_EXIT_SECONDS * 1_000_000_000
            remaining = until - observer_time_ns()
            if remaining > 0:
                sleep(remaining / 1_000_000_000)
            # Wait for both observer records to reach the end of the tail.
            # Stop at one ordinary sampling interval past the required duration.
            deadline = until + MAX_DESKTOP_SAMPLE_GAP_MS * 1_000_000
            while (remaining := deadline - observer_time_ns()) > 0:
                if any(process.poll() is not None for process in self.processes):
                    break
                durations = [
                    self.post_exit_duration(events(self.directory / name), closed_at)[0]
                    for name in ("windows.jsonl", "focus.jsonl")
                ]
                if min(durations) >= PICKER_POST_EXIT_SECONDS * 1000:
                    break
                sleep(min(0.025, remaining / 1_000_000_000))
        self.stop.touch()
        for process in self.processes:
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        path = self.directory / "windows.jsonl"
        windows = events(path) if path.is_file() else []
        if windows and windows[0].get("event") == "error":
            return {"status": "inconclusive", "detail": windows[0]["detail"], "startup_error": windows[0]}
        if len(self.processes) != 2 or any(p.returncode for p in self.processes):
            return {"status": "inconclusive", "detail": "Independent observer did not finish normally"}
        focus = events(self.directory / "focus.jsonl")
        result = self.summary(windows, focus, target_windows)
        if closed_at is not None:
            window_ms, window_bounded = self.post_exit_duration(windows, closed_at)
            focus_ms, focus_bounded = self.post_exit_duration(focus, closed_at)
            complete = window_bounded and focus_bounded and min(window_ms, focus_ms) >= PICKER_POST_EXIT_SECONDS * 1000
            result["post_exit"] = {
                "status": "pass" if complete else "inconclusive", "driver_closed_ns": closed_at,
                "window_duration_ms": window_ms, "focus_duration_ms": focus_ms,
            }
        return result

    @staticmethod
    def post_exit_duration(records: list[dict], closed_at: int) -> tuple[float, bool]:
        stamps = [
            row.get("sampledAtNs") for row in records if row.get("event") in ("state", "focus", "sample")
        ]
        if not stamps or any(type(stamp) is not int or stamp <= 0 for stamp in stamps) or any(
            right <= left for left, right in pairwise(stamps)
        ):
            return 0.0, False
        first = next((index for index in range(len(stamps) - 1, -1, -1) if stamps[index] <= closed_at), None)
        elapsed = max(0.0, (stamps[-1] - closed_at) / 1_000_000)
        if first is None:
            return elapsed, False
        max_gap = max(
            closed_at - stamps[first], max((right - left for left, right in pairwise(stamps[first:])), default=0),
        )
        return elapsed, max_gap <= MAX_DESKTOP_SAMPLE_GAP_MS * 1_000_000

    @classmethod
    def summary(cls, windows: list[dict], focus: list[dict], target_windows=()) -> dict:
        if not all(rows and rows[0]["event"] == "start" and rows[-1]["event"] == "end" for rows in (windows, focus)):
            return {"status": "inconclusive", "detail": "Desktop sample interval was not fully recorded"}
        states = [row["state"] for row in windows if row["event"] == "state"]
        end, focused = windows[-1], focus[-1]
        activations, foreground_changed, target_on_top = cls.window_interference(windows, states)
        system_window_ids = cls.system_window_ids(windows)
        pointer_moved = end["cursorMovedSamples"] > 0
        focus_complete = focus[0]["known"] and focused["samples"] > 0 and focused["known"] == focused["samples"]
        # Older recordings reported missing AX objects in the same count as changes.
        focus_changes = focused.get(
            "confirmedChangedSamples", focused.get("changedSamples", 0) if focus_complete else 0
        )
        bounded_samples = all(
            type(gap) in (int, float) and isfinite(gap) and 0 <= gap <= MAX_DESKTOP_SAMPLE_GAP_MS
            for report in (end, focused)
            for gap in (report.get("firstSampleGapMs"), report.get("maxGapMs"), report.get("lastSampleGapMs"))
        )
        requested_targets = tuple(target_windows)
        exact_targets = {window for window in requested_targets if type(window) is int and window > 0}
        exact_target_coverage = bool(states) and len(exact_targets) == len(requested_targets) > 0 and all(
            exact_targets.issubset(state.get("overlappingTargetWindowIDs") or ()) for state in states
        )
        if foreground_changed or target_on_top or system_window_ids or pointer_moved or focus_changes:
            status = "interference"
        elif (
            not states
            or any(s["pid"] <= 0 or not s["guardPresent"] for s in states)
            or not focus_complete
            or not exact_target_coverage
            or not bounded_samples
        ):
            status = "inconclusive"
        else:
            status = "pass"
        return {
            "status": status,
            "foreground_changed": foreground_changed,
            "activation_pids": activations,
            "target_above_overlapping_original": target_on_top,
            "system_window_ids": system_window_ids,
            "initially_overlapping_target_pids": states[0]["overlappingTargetPids"] if states else [],
            "expected_target_window_ids": sorted(exact_targets),
            "exact_target_coverage": exact_target_coverage,
            "pointer_moved_samples": end["cursorMovedSamples"],
            "window_samples": end["samples"],
            "sample_intervals_bounded": bounded_samples,
            "max_window_sample_gap_ms": end.get("maxGapMs"),
            "max_focus_sample_gap_ms": focused.get("maxGapMs"),
            "focus_samples": focused["samples"],
            "focus_known_samples": focused["known"],
            "focus_differs_samples": focus_changes,
            "clipboard_first_last": [windows[0]["clipboard"], states[-1]["clipboard"]] if states else None,
        }


@dataclass(frozen=True)
class Row:
    ref: int
    text: str
    depth: int

    def attribute(self, name: str) -> str:
        match = next((item for item in PROPERTY.finditer(self.text) if item[1] == name), None)
        if not match:
            return ""
        value = match[2]
        return json.loads(value) if value.startswith('"') else value.strip()

    @property
    def value(self) -> str:
        return self.attribute("Value")

    @property
    def focused(self) -> bool:
        return "reports focus" in self.text or "focused" in self.text.partition("Value:")[0]


def rows(text: str) -> list[Row]:
    items = []
    for line in text.splitlines():
        depth = len(line[: len(line) - len(line.lstrip())].expandtabs(ROW_INDENT))
        for part in line.split(" | "):
            if match := ROW.match(part):
                items.append(Row(int(match[1]), match[2], depth))
    return items


def unique(items: list[Row], match: Callable[[Row], bool]) -> Row | None:
    selected = {r.ref: r for r in items if match(r)}
    return next(iter(selected.values())) if len(selected) == 1 else None


def board_title(observation: Observation, title: str, vault: Path) -> bool:
    return any(
        item.text.startswith(f"standard window {title} - {vault.name} - Obsidian") for item in rows(observation.text)
    )


def bounds(observation: Observation, reference: int) -> dict:
    page = observation.read_details(element=reference, length=16384)
    if not (match := GEOMETRY.search(page.text)):
        raise RuntimeError(f"Observation lacked native geometry for element {reference}")
    geometry = json.loads(match[1])
    if geometry["space"] != "macos:screen" or not geometry.get("valid"):
        raise RuntimeError(f"Element {reference} did not report a valid macOS screen rectangle")
    return geometry


def composed_window_root(observation: Observation, metadata: Mapping, binding: Mapping[str, str]) -> dict | None:
    """Read the exact original window piece from the delivered observation's frozen canvas."""
    page = observation.read_details(length=16384)
    pages = [page.text]
    while page.next is not None:
        page = observation.read_details(cursor=page.next, length=16384)
        pages.append(page.text)
    records = re.findall(r"(?m)^Captured image metadata: (.+)$", "".join(pages))
    if len(records) != 1:
        return None
    header = json.loads(records[0])
    canvas = header.get("canvas") or {}
    if (
        header.get("kind") != "composite" or header.get("mapping_available") is not True
        or any(canvas.get(field) != metadata.get(field)
               for field in ("id", "kind", "scope", "width", "height", "startedAt", "completedAt"))
    ):
        return None

    window = binding["rootWindow"]
    roots = [
        source for source in header.get("captures", ())
        if source.get("window") == window and source.get("displayed") is True
    ]
    if len(roots) != 1 or roots[0].get("scopeConfirmed") is not True:
        return None
    root = roots[0]
    target, native = root.get("target") or {}, root.get("capture") or {}
    window_ref = root.get("ref")
    shown_roots = set(WINDOW_ROOT.findall(observation.text))
    if (
        (target.get("session"), target.get("instance"), target.get("root_window"), target.get("surface"))
        != tuple(binding[field] for field in WINDOW_BINDING_FIELDS)
        or type(window_ref) is not int or window_ref not in header.get("windows", ())
        or len(shown_roots) != 1
        or not native.get("id") or native.get("id") != target.get("capture")
        or (native.get("kind"), native.get("scope")) != ("window", binding["surface"])
    ):
        return None
    # Image headers refer to catalogue windows. The tree uses separate element
    # references, so verify the root's own captured scope instead of comparing numbers.
    reference = int(next(iter(shown_roots)))
    try:
        detail = observation.read_details(element=reference, length=4096).text
        sources = re.findall(r"(?m)^Source: (.+)$", detail)
        source = json.loads(sources[0]) if len(sources) == 1 else {}
    except (ComputerUseError, ValueError):
        return None
    if not isinstance(source, dict) or source.get("backend") != "macos" or source.get("session") != binding["session"]:
        return None
    scope = source.get("scope")
    if not isinstance(scope, list) or scope[:4] != [binding[field] for field in WINDOW_BINDING_FIELDS]:
        return None
    native_pixels = native.get("width"), native.get("height")
    if any(type(dimension) is not int or dimension <= 0 for dimension in native_pixels):
        return None

    pieces = header.get("pieces") or []
    for piece in pieces:
        if not isinstance(piece, list) or len(piece) != 2:
            return None
        box = piece[1]
        if not isinstance(box, list) or len(box) != 4 or any(
            type(value) not in (int, float) or not isfinite(value) for value in box
        ):
            return None
        x, y, width, height = box
        if not (0 <= x < x + width <= canvas["width"] and 0 <= y < y + height <= canvas["height"]):
            return None
    root_pieces = [index for index, piece in enumerate(pieces) if piece[0] == window]
    if len(root_pieces) != 1:
        return None
    index = root_pieces[0]
    return {
        "native_capture": native["id"], "native_pixels": native_pixels, "coordinates": root.get("coordinates"),
        "root_ref": reference, "root_piece": pieces[index][1], "covering_pieces": [box for _, box in pieces[index + 1 :]],
    }


def require_original_window_point(point: tuple[float, float], capture: Mapping | None) -> tuple[float, float]:
    root = (capture or {}).get("root_piece")
    if root is None:
        return point

    def contains(box):
        x, y, width, height = box
        return x <= point[0] < x + width and y <= point[1] < y + height

    if not contains(root):
        raise RuntimeError("The point is outside the original window's delivered piece")
    if any(contains(box) for box in capture["covering_pieces"]):
        raise RuntimeError("A later delivered image piece covers the point")
    return point


def screenshot_point(
    observation: Observation, node: Row, *, detail: bool = False, pixel: tuple | None = None,
    capture: Mapping | None = None, live_window_frame: Callable[[int], tuple[float, ...]] | None = None,
    point_evidence: dict | None = None,
) -> tuple[float, float]:
    image_bytes = bytes(observation.screenshot or b"")
    if not image_bytes:
        raise RuntimeError("Current observation did not deliver an image")
    window_refs = list(dict.fromkeys(WINDOW_ROOT.findall(observation.text)))
    if len(window_refs) != 1:
        raise RuntimeError("Current observation does not identify a unique window root")
    with Image.open(BytesIO(image_bytes)) as image:
        width, height = image.size
    if pixel is not None:
        if not 0 <= pixel[0] < width or not 0 <= pixel[1] < height:
            raise RuntimeError("The supplied detail anchor is outside the current image")
        return require_original_window_point(pixel, capture)
    metadata = capture_metadata(observation.screenshot) or image_metadata(observation.screenshot) or {}
    capture_id = metadata.get("id")
    coordinates = (capture or {}).get("coordinates") or {}
    transform = coordinates.get("toNative")
    if not (
        capture_id and capture and capture.get("capture") == capture_id
        and (coordinates.get("space"), coordinates.get("origin"), coordinates.get("nativeSpace"))
        == ("window-pixels", "top-left", "screen-points")
        and isinstance(transform, (list, tuple)) and len(transform) == 6
        and all(type(value) in (int, float) and isfinite(value) for value in transform)
    ):
        raise RuntimeError("The delivered Maps image has no original native coordinates")
    scale_x, skew_y, skew_x, scale_y, _, _ = transform
    native_width, native_height = capture.get("native_pixels", (width, height))
    target = bounds(observation, node.ref)
    window = bounds(observation, int(window_refs[0]))
    wid = capture.get("windowID")
    frame = live_window_frame(wid) if live_window_frame and type(wid) is int and wid > 0 else None
    if frame is None or len(frame) != 4 or not all(
        isclose(ax, native, rel_tol=0, abs_tol=0.5)
        for ax, native in zip((window["x"], window["y"], window["width"], window["height"]), frame, strict=True)
    ):
        raise RuntimeError("The bound Maps window geometry was not independently confirmed")
    if not (
        scale_x > 0 and scale_y > 0 and skew_x == 0 and skew_y == 0
        and isclose(native_width * scale_x, frame[2], rel_tol=0, abs_tol=1e-6)
        and isclose(native_height * scale_y, frame[3], rel_tol=0, abs_tol=1e-6)
    ):
        raise RuntimeError("The native coordinate extent does not match the bound Maps window")
    x = target["x"] + (target["width"] - 32 if detail else target["width"] / 2)
    y = target["y"] + target["height"] / 2
    # AX target and window share one origin. Native input rebases translations of the same window.
    point = ((x - window["x"]) / scale_x, (y - window["y"]) / scale_y)
    if not 0 <= point[0] < native_width or not 0 <= point[1] < native_height:
        raise RuntimeError("Clickable target is outside the delivered window image")
    if point_evidence is not None:
        point_evidence.update({
            "capture": capture_id, "windowID": wid, "window_point": (point[0] * scale_x, point[1] * scale_y),
            "window_extent": tuple(frame[2:]),
        })
    if root := capture.get("root_piece"):
        left, top, piece_width, piece_height = root
        point = (left + point[0] * piece_width / native_width, top + point[1] * piece_height / native_height)
    return require_original_window_point(point, capture)


WINDOW_BINDING_FIELDS = ("session", "instance", "rootWindow", "surface")


def observed_binding(computer: Computer, choice: WindowChoice) -> dict:
    """Read the harness's current opaque reference without issuing a native request."""
    controller = computer._controller
    references = controller.interfaces
    session = controller.transport.session
    app = references.references.resolve(choice.app_id, session)
    window = references.windows.resolve(choice.window_ref, session, application=app.selector)
    return dict(zip(WINDOW_BINDING_FIELDS, (
        session, window.identity.instance, window.identity.window, window.identity.surface,
    ), strict=True))


def driver_process_path(pid: int) -> Path:
    path = ctypes.create_string_buffer(4096)
    libproc = ctypes.CDLL("/usr/lib/libproc.dylib")
    if libproc.proc_pidpath(pid, path, len(path)) <= 0:
        raise RuntimeError("The SDK's connected native driver process could not be identified")
    return Path(fsdecode(path.value)).resolve(strict=True)


def verified_driver(computer: Computer, expected: dict, installation: dict | None) -> dict:
    # Both launch routes retain the PID of the process speaking the native protocol.
    # pylint: disable-next=protected-access
    child = computer._controller.transport._child
    pid = getattr(child, "pid", None)
    if type(pid) is not int or pid <= 0:
        raise RuntimeError("The SDK has no identified native driver process")
    actual = driver_process_path(pid)
    if not Path(expected["command"]).samefile(actual):
        raise RuntimeError("The running native driver path differs from the resolved SDK driver")
    digest = sha256(actual.read_bytes()).hexdigest()
    if digest != expected["sha256"]:
        raise RuntimeError("The running native driver differs from the prelaunch SDK fingerprint")
    if installation is not None and digest != installation.get("driver_sha256"):
        raise RuntimeError("The running native driver does not match the installation proof")
    return {"pid": pid, "path": str(actual), "sha256": digest}


class Journal:
    def __init__(self, directory: Path, *, before_action: Callable[[], None] | None = None):
        self.directory = directory
        self.before_action = before_action
        self.capture_starts: set[tuple[int, str]] = set()
        self.capture_replies: dict[tuple[int, str], tuple] = {}
        self.capture_ids: dict[tuple[int, str], str] = {}
        self.capture_coordinates: dict[tuple[int, str], dict] = {}
        self.joined_windows: dict[tuple[int, str], set[int]] = {}
        self.picker_scope: tuple[int, Mapping[int, int]] | None = None
        self.picker_captures: dict[tuple[int, str], set[tuple[str, int, int, int]]] = {}
        self.legacy_capture_requests: set[tuple[int, str]] = set()
        self.sharing_events: list[dict] = []
        self.delivered_captures: dict[str, dict] = {}
        self.detail_requests: set[tuple[int, str]] = set()
        self.detail_calls = 0
        self.detail_anchor: dict | None = None
        self.detail_interval_ns: tuple[int, int] | None = None
        self._detail_call_active = False

    def picker_capture(self, request: tuple[int, str]) -> dict | None:
        if self.picker_scope is None or request in self.legacy_capture_requests:
            return None
        driver, owners = self.picker_scope
        capture = self.capture_ids.get(request)
        matches = [item for item in self.picker_captures.get(request, ()) if item[0] == capture]
        if len(matches) != 1:
            return None
        _, wid, owner, sender = matches[0]
        if sender != driver or owner != owners.get(wid):
            return None
        return {"windowID": wid, "ownerPID": owner, "driverPID": sender, "capture": capture}

    def picker_cleanup(self) -> dict:
        if self.picker_scope is None:
            return {"status": "inconclusive", "reason": "The picker driver was not verified"}
        driver, owners = self.picker_scope
        records = [row for row in self.sharing_events if row["driverPID"] == driver]
        proof = {"status": "inconclusive", "driverPID": driver, "events": records}
        if any(row["kind"] == "driver_forced_exit" for row in records):
            return {**proof, "reason": "The picker driver was forcibly terminated"}
        shutdown = [row for row in records if row["kind"] == "driver_shutdown"]
        if (
            len(shutdown) != 1 or type(shutdown[0].get("code")) is not int or shutdown[0]["code"] != 0
            or records[-1] is not shutdown[0]
        ):
            return {**proof, "reason": "The picker driver did not confirm normal shutdown"}

        started = [row for row in records if row["kind"] == "window_sharing_started"]
        if len(started) != len(owners) or {row.get("window"): row.get("pid") for row in started} != owners:
            return {**proof, "reason": "Picker stream startup did not match the authorized windows"}
        stopped = {}
        for wid in owners:
            history = [row for row in records if row.get("window") == wid]
            final = history[-1]
            if history[0]["kind"] != "window_sharing_started" or not (
                final["kind"] == "window_sharing_stopped"
                or (final["kind"] == "window_sharing_interrupted" and final.get("userStopped") is True)
            ):
                continue
            stopped[wid] = "user" if final["kind"] == "window_sharing_interrupted" else "host"
        if stopped.keys() != owners.keys():
            return {**proof, "reason": "Picker stream stop was not confirmed for all authorized windows",
                    "unconfirmedWindows": sorted(owners.keys() - stopped.keys())}
        return {**proof, "status": "pass", "stoppedWindows": stopped}

    def require_delivered_capture(
        self, name: str, observation: Observation, binding: Mapping[str, str],
        earlier: frozenset[tuple[int, str]], expected_wid: int | None,
    ) -> None:
        """Identify the exact image delivered by the current public window read."""
        image = observation.screenshot
        metadata = (capture_metadata(image) or image_metadata(image) or {}) if image is not None else {}
        capture = metadata.get("id")
        is_composed = isinstance(capture, str) and capture.startswith("canvas:")
        composed = None
        if metadata.get("kind") == "window" and is_composed:
            composed = composed_window_root(observation, metadata, binding)
        native_capture = composed["native_capture"] if composed else capture
        expected = tuple(binding[key] for key in WINDOW_BINDING_FIELDS)
        single_bound = not is_composed and metadata.get("scope") == binding["surface"]
        matches = [
            request for request in self.capture_starts - earlier
            if self.capture_ids.get(request) == native_capture and self.capture_replies.get(request) == expected
        ] if capture and metadata.get("kind") == "window" and (composed or single_bound) else []
        if len(matches) != 1:
            raise RuntimeError(f"{name}: delivered screenshot lacked an exact current capture for the bound window")
        request, = matches
        picker = self.picker_capture(request)
        if self.picker_scope is not None:
            if picker is None or (expected_wid is not None and expected_wid != picker["windowID"]):
                raise RuntimeError(f"{name}: delivered screenshot lacked an authorized picker capture for the bound window")
            window = picker["windowID"]
        else:
            windows = self.joined_windows.get(request, ())
            if len(windows) != 1 or (expected_wid is not None and expected_wid not in windows):
                raise RuntimeError(f"{name}: delivered screenshot did not identify the requested physical window")
            window, = windows
        coordinates = self.capture_coordinates.get(request)
        if composed and (
            not coordinates or json.dumps(composed["coordinates"], sort_keys=True) != json.dumps(coordinates, sort_keys=True)
        ):
            raise RuntimeError(f"{name}: delivered screenshot lacked original capture coordinates for the bound window")
        self.delivered_captures[name] = {
            "id": request[0], "traceId": request[1], "capture": capture, "windowID": window,
            "binding": binding, "sha256": sha256(image).hexdigest(),
        }
        if composed:
            self.delivered_captures[name].update(composed)
        if picker is not None:
            self.delivered_captures[name]["picker"] = picker
        if coordinates:
            self.delivered_captures[name]["coordinates"] = coordinates

    def physical_windows(self, bindings: Mapping[str, dict]) -> tuple[dict[str, int | None], dict]:
        results, evidence = {}, {}
        for label, binding in bindings.items():
            expected = tuple(binding[key] for key in WINDOW_BINDING_FIELDS)
            requests = []
            for request, actual in self.capture_replies.items():
                if actual != expected:
                    continue
                item = {"id": request[0], "traceId": request[1]}
                if self.picker_scope is None:
                    item["windowIDs"] = sorted(self.joined_windows.get(request, ()))
                else:
                    picker = self.picker_capture(request)
                    item.update(picker=picker, windowIDs=[picker["windowID"]] if picker is not None else [])
                requests.append(item)
            windows = {wid for request in requests for wid in request["windowIDs"]}
            complete = len(windows) == 1 and all(len(request["windowIDs"]) == 1 for request in requests)
            results[label] = next(iter(windows)) if complete else None
            evidence[label] = {"binding": binding, "captures": requests}
        return results, evidence

    def record(self, **row):
        with (self.directory / "steps.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row, ensure_ascii=False, default=json_default) + "\n")

    def perform(self, label: str, operation: Callable[[], T]) -> T:
        if self.before_action is not None:
            self.before_action()
        self.record(step=label, event="start", at=time())
        self._detail_call_active = label == MAPS_DETAIL_CLICK
        began = None
        if self._detail_call_active:
            self.detail_calls += 1
            began = observer_time_ns()
        try:
            result = operation()
        except Exception as error:
            self.record(
                step=label,
                event="exception",
                at=time(),
                error=str(error),
                code=getattr(error, "code", None),
                effect=getattr(error, "effect", None),
                impact=self.impact(error),
            )
            raise
        finally:
            if began is not None:
                self.detail_interval_ns = began, observer_time_ns()
            self._detail_call_active = False
        self.record(
            step=label,
            event="return",
            at=time(),
            status=getattr(result, "status", None),
            detail=getattr(result, "detail", None),
            impact=self.impact(result),
        )
        return result

    @staticmethod
    def impact(result):
        impact = getattr(result, "impact", None)
        return impact

    def diagnostic(self, record):
        kind = record.get("kind")
        trace = record.get("traceId")
        event = record.get("value") if kind == "backend_diagnostic" else None
        if kind == "driver_forced_exit":
            self.sharing_events.append({"kind": kind, "driverPID": record.get("pid")})
        elif isinstance(event, dict) and not record.get("partial") and event.get("kind") in SHARING_TEARDOWN_EVENTS:
            self.sharing_events.append({**event, "driverPID": record.get("pid")})
        if self._detail_call_active and kind == "command_start" and record.get("method") == "execute":
            request = record.get("id")
            if type(request) is int and isinstance(trace, str) and trace:
                self.detail_requests.add((request, trace))
        if kind == "command_start" and record.get("method") == "capture":
            request = record.get("id")
            if type(request) is int and isinstance(trace, str) and trace:
                self.capture_starts.add((request, trace))
        if kind == "command_end" and record.get("method") == "capture" and record.get("status") == "ok":
            request, result = record.get("id"), record.get("result") or {}
            if type(request) is int and isinstance(trace, str) and trace and result.get("kind") == "capture":
                binding = result.get("binding") or {}
                values = tuple(binding.get(key) for key in WINDOW_BINDING_FIELDS)
                if all(isinstance(value, str) and value for value in values):
                    self.capture_replies[(request, trace)] = values
                    capture = (result.get("image") or {}).get("id")
                    if isinstance(capture, str) and capture:
                        self.capture_ids[(request, trace)] = capture
                        if isinstance(coordinates := result.get("coordinates"), dict):
                            self.capture_coordinates[(request, trace)] = coordinates
        if isinstance(event, dict) and not record.get("partial"):
            request, window = record.get("requestId"), event.get("window")
            if type(request) is int and isinstance(trace, str) and trace and type(window) is int and window > 0:
                key = (request, trace)
                source, phase = event.get("kind"), event.get("phase")
                if source == "window_capture_join":
                    self.legacy_capture_requests.add(key)
                    if (phase, event.get("outcome")) == ("joined", "ok"):
                        self.joined_windows.setdefault(key, set()).add(window)
                elif source == "window_picker_capture":
                    if phase in ("pixelsReady", "deliveryValidated"):
                        self.joined_windows.setdefault(key, set()).add(window)
                    if phase == "deliveryValidated":
                        capture, owner, sender = event.get("captureID"), event.get("pid"), record.get("pid")
                        if (
                            isinstance(capture, str) and capture
                            and type(owner) is int and owner > 0 and type(sender) is int and sender > 0
                        ):
                            self.picker_captures.setdefault(key, set()).add((capture, window, owner, sender))
        if isinstance(event, dict) and event.get("kind") == "input_activity":
            # Native input effects contain timings, event geometry, and key
            # metadata. Skip unrelated envelopes and the operation target.
            safe = {key: value for key, value in event.items() if key != "target"}
            with (self.directory / "input-activity.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps({**record, "value": safe}, ensure_ascii=False) + "\n")

    def snapshot(self, name: str, observation: Observation):
        (self.directory / f"{name}.txt").write_text(observation.text, encoding="utf-8")
        if image := observation.screenshot:
            (self.directory / (name + image_suffix(image))).write_bytes(image)

    def detail_click_evidence(self, driver_pid: int, wid: int, owner_pid: int) -> dict:
        """Bind the one ordinary Info click's native press and release to the delivered Maps window."""
        incomplete = {"status": "inconclusive", "reason": "The ordinary Info click lacks a complete native pair"}
        log = self.directory / "input-activity.jsonl"
        if (
            any(type(value) is not int or value <= 0 for value in (driver_pid, wid, owner_pid))
            or self.detail_calls != 1 or not self.detail_requests or not log.is_file()
        ):
            return incomplete
        activities = {request: [] for request in self.detail_requests}
        for row in events(log):
            request = row.get("requestId"), row.get("traceId")
            if request in activities:
                if row.get("partial") or row.get("pid") != driver_pid:
                    return incomplete
                activities[request].append(row["value"])
        completed = []
        for request, activity in activities.items():
            if not activity or activity[0].get("phase") != "begin" or activity[-1].get("phase") != "end":
                return incomplete
            identity = activity[0].get("activityId")
            if not identity or any(
                (value.get("activityId"), value.get("sequence"), value.get("intent"), value.get("globalInputAllowed"))
                != (identity, sequence, "click", False)
                for sequence, value in enumerate(activity, start=1)
            ):
                return incomplete
            end = activity[-1]
            if end.get("foregroundChanged") == "yes" or any(
                value.get("targetWindowRaisedOverForeground") == "yes"
                or value.get("processWindowRaisedOverForeground") == "yes"
                or value.get("transport") in ("activation", "globalHID") for value in activity
            ):
                return {"status": "interference", "reason": "Native effects disturbed the original desktop"}
            if end.get("cleanup") != "complete" or end.get("pendingEffects") != [] or end.get("foregroundChanged") != "no":
                return incomplete
            if end.get("dispatch") == "dispatched":
                completed.append((request, activity))
            elif end.get("dispatch") != "notDispatched" or any(
                value.get("stage") == "input" and value.get("phase") == "willCall" for value in activity
            ):
                return incomplete
        if len(completed) != 1:
            return incomplete
        (request, trace), activity = completed[0]
        pairs = [
            value for value in activity
            if value.get("stage") == "input"
            or (value.get("stage") == "cleanup" and value.get("eventType") == 2)
        ]
        if [value.get("eventType") for value in pairs] != [1, 1, 2, 2] or any(
            value.get("command") != "pointer_sequence" or (
                value.get("device"), value.get("mechanism"), value.get("transport"), value.get("window"),
                value.get("targetPID"), value.get("recipientPID"), value.get("presenterPID")
            ) != ("mouse", "CGEvent.postToPid", "process", wid, owner_pid, owner_pid, owner_pid)
            or value.get("targetWindowRaisedOverForeground") != "no"
            or not isinstance(packet := value.get("pointerEvent"), dict)
            or (packet.get("button"), packet.get("clickCount"), packet.get("flags"), packet.get("addressedPID"),
                packet.get("handlingWindow")) != (0, 1, 0, owner_pid, wid)
            for value in pairs
        ):
            return incomplete
        for sent, returned in zip(pairs[::2], pairs[1::2], strict=True):
            if (
                (sent.get("phase"), returned.get("phase"), returned.get("nativeInvoked")) != ("willCall", "didReturn", True)
                or sent.get("effectId") != returned.get("effectId") or sent["pointerEvent"] != returned["pointerEvent"]
            ):
                return incomplete
        point = pairs[0].get("point")
        if (
            not isinstance(point, dict) or any(
                type(point.get(axis)) not in (int, float) or not isfinite(point[axis]) for axis in ("x", "y")
            )
            or any(value.get("point") != point for value in pairs[1:])
        ):
            return incomplete
        if activity[-1].get("targetWindowRaisedOverForeground") != "no":
            return incomplete
        pressed, returned = (value.get("monotonicNs") for value in pairs[:2])
        anchor = self.detail_anchor
        capture = self.delivered_captures.get("maps-overview-image") or {}
        unverified = {"status": "inconclusive", "reason": "The Info point lacks current original window geometry evidence"}
        if (
            not anchor or not anchor.get("capture") or (anchor["capture"], anchor["windowID"]) != (capture.get("capture"), wid)
            or not self.detail_interval_ns or type(pressed) is not int or type(returned) is not int
            or not self.detail_interval_ns[0] <= pressed <= returned <= self.detail_interval_ns[1]
        ):
            return unverified
        window_log = self.directory / "windows.jsonl"
        samples = window_samples_at_press(events(window_log), wid, pressed, returned) if window_log.is_file() else None
        if not samples:
            return unverified
        expected_frame = (
            point["x"] - anchor["window_point"][0], point["y"] - anchor["window_point"][1], *anchor["window_extent"],
        )
        result = {
            "requestId": request, "traceId": trace, "windowID": wid, "pid": owner_pid, "anchor": anchor,
            "screen_point": point, "press_interval_ns": (pressed, returned), "window_samples_at_press": samples,
        }
        if not all(
            isclose(actual, expected, rel_tol=0, abs_tol=0.5)
            for _, frame in samples for actual, expected in zip(frame, expected_frame, strict=True)
        ):
            return {
                **result, "status": "inconclusive",
                "reason": "The observed original window at press did not establish the mapped Info point",
            }
        return {**result, "status": "pass"}


@dataclass(frozen=True)
class TargetWindow:
    app: App
    ref: int
    journal: Journal
    capture_binding: Mapping[str, str] | None = None
    expected_wid: int | None = None
    live_window_frame: Callable[[int], tuple[float, ...]] | None = None

    def read(self, name: str, *, view: str = "tree") -> Observation:
        binding = self.capture_binding if view != "tree" else None
        earlier = frozenset(self.journal.capture_starts) if binding is not None else None
        observation = self.app.read(view=view, window=self.ref, full=True)
        self.journal.snapshot(name, observation)
        if binding is not None and earlier is not None:
            self.journal.require_delivered_capture(name, observation, binding, earlier, self.expected_wid)
        return observation

    def until(
        self,
        label: str,
        check: Callable[[Observation], T],
        *,
        timeout: float = 8.0,
    ) -> T:
        return wait_for(lambda: check(self.read(label)), f"{label}: expected UI effect was not observed", timeout)

    def key(self, label: str, key: str):
        return self.journal.perform(label, lambda: self.app.press_key(key, window=self.ref))

    def paste(self, label: str, text: str):
        return self.journal.perform(label, lambda: self.app.paste(text, window=self.ref))

    def click(self, label: str, row: Row):
        return self.journal.perform(label, lambda: self.app.element(row.ref, window=self.ref).click())

    def action(self, label: str, row: Row, action: str):
        return self.journal.perform(label, lambda: self.app.element(row.ref, window=self.ref).perform_action(action))

    def click_image(self, label: str, point: tuple[float, float], *, force_pointer: bool = False):
        self.journal.record(step=label, image_point=point)
        target = self.app.point(point, window=self.ref)
        return self.journal.perform(label, lambda: self.app.click(at=target, force_pointer=force_pointer))


def find_window(choices: tuple[WindowChoice, ...], title: str | None) -> WindowChoice:
    if not title:
        raise RuntimeError("Use the exact window title from the catalogue. References are local to each SDK session.")
    matches = [window for window in choices if window.title == title]
    if len(matches) != 1:
        raise RuntimeError(f"Need one window for {title}. Catalogue: {choices}")
    if matches[0].app_is_foreground is not False:
        raise RuntimeError(f"Target window is not confirmed background: {matches[0]}")
    return matches[0]


def find_maps_window(
    computer: Computer,
    choices: tuple[WindowChoice, ...],
    title: str,
    physical_identity: Callable[[], tuple[int, float, tuple[float, ...]]],
) -> WindowChoice:
    """Join an explicit, independently observed WID to a scoped SDK root."""
    before = physical_identity()
    matches = []
    for choice in choices:
        if choice.title != title or choice.app_is_foreground is not False:
            continue
        retained = observed_binding(computer, choice)
        current = computer.app(choice.app_id).read(view="tree", full=True, window=choice.window_ref, allow_foreground=False)
        roots = WINDOW_ROOT.findall(current.text)
        if (
            current.screenshot is not None or current.preparation is not None
            or len(roots) != 1 or observed_binding(computer, choice) != retained
        ):
            raise RuntimeError("A window choice did not produce one stable original SDK window root")
        frame = bounds(current, int(roots[0]))
        if tuple(frame[key] for key in ("x", "y", "width", "height")) == before[2]:
            matches.append(choice)
    if len(matches) != 1 or physical_identity() != before:
        raise RuntimeError("The requested WID could not be joined to one current SDK window")
    return matches[0]


def route_field(items: list[Row], label: str) -> Row | None:
    return unique(
        items, lambda row: row.text.startswith(("文本栏", "搜索文本栏")) and f"Placeholder: {label}" in row.text
    )


def maps_editor(observation: Observation, label: str) -> Row | None:
    items = rows(observation.text)
    editor = route_field(items, "Apple地图")
    labelled = unique(items, lambda row: row.text.startswith("text (clickable) " + label))
    return editor if editor and editor.focused and labelled else None


def choose_place(maps: TargetWindow, label: str, query: str, name: str, address: str):
    editor = maps.until(f"maps-{label}-editor", lambda observation: maps_editor(observation, label))
    if editor.value:
        maps.key(f"maps-{label}-select-existing", "super+a")
        maps.until(
            f"maps-{label}-selected",
            lambda observation: bool(
                (focused := maps_editor(observation, label)) and focused.attribute("Selected text") == editor.value
            ),
        )
        if editor.value == query:
            # Warm repeat runs may already display the same text. Clear the
            # selected value so Maps actually issues a fresh lookup on paste.
            maps.key(f"maps-{label}-clear-identical-query", "BackSpace")
            maps.until(
                f"maps-{label}-clear-confirmed",
                lambda observation: (focused := maps_editor(observation, label)) and not focused.value,
            )
    maps.paste(f"maps-{label}-paste", query)

    def candidate(observation):
        editor = maps_editor(observation, label)
        return (
            unique(rows(observation.text), lambda row: row.text.startswith(f"button {name}、") and address in row.text)
            if editor and editor.value == query
            else None
        )

    result = maps.until(f"maps-{label}-candidate", candidate)
    maps.click(f"maps-confirm-{label}", result)


def transit_options(observation: Observation) -> list[Row]:
    return [row for row in rows(observation.text) if "¥" in row.text and "分钟" in row.text]


def itinerary_candidate(observation: Observation, route_label: str | None = None) -> Row | None:
    options = transit_options(observation)
    if route_label:
        return unique(options, lambda row: route_label in row.text)
    return next(iter(options), None)


def confirmed_transit(observation: Observation) -> Row | None:
    items = rows(observation.text)
    origin = route_field(items, "起点")
    destination = route_field(items, "终点")
    if not origin or origin.value != "天安门" or not destination or destination.value != "中国国家图书馆":
        return None
    mode_label = r"\([ *]\) (?:标签 (?:\(selected\) )?)?公共交通(?:,|$)"
    return unique(items, lambda row: re.match(mode_label, row.text) is not None)


def transit_overview(observation: Observation) -> Row | None:
    mode = confirmed_transit(observation)
    if mode and mode.text.startswith("(*)"):
        return itinerary_candidate(observation)
    return None


def open_directions_for_library(maps: TargetWindow, initial: Observation):
    prompt = "搜索地点或地址"
    query = "国家图书馆"
    search = focused_field(initial, prompt)
    if not search:
        field = route_field(rows(initial.text), prompt)
        if not field:
            maps.key("maps-show-place-search", "super+f")
            field = maps.until("maps-place-search-visible", lambda o: route_field(rows(o.text), prompt))
        maps.action("maps-focus-place-search", field, "AXPress")
        search = maps.until("maps-place-search-focused", lambda o: focused_field(o, prompt))
    def descendants(items, parent):
        for row in items[items.index(parent) + 1:]:
            if row.depth <= parent.depth:
                break
            yield row

    def ready_to_submit(observation):
        field = focused_field(observation, prompt)
        if not field or field.value != query:
            return None
        items = rows(observation.text)
        exact = unique(
            items,
            lambda row: row.text.startswith("button 中国国家图书馆、") and "中关村南大街33号" in row.text,
        )
        if exact:
            return exact
        table = unique(items, lambda row: row.text.startswith("表格") and "搜索结果" in row.text.partition(",")[0])
        return field if table and not any(descendants(items, table)) else None

    if not ready_to_submit(maps.read("maps-current-library-candidates")):
        if search.value:
            if search.attribute("Selected text") != search.value:
                maps.key("maps-select-prior-search", "super+a")
                maps.until(
                    "maps-prior-search-selected",
                    lambda o: (field := focused_field(o, prompt)) and field.attribute("Selected text") == search.value,
                )
            if search.value == query:
                maps.key("maps-reissue-library-search", "BackSpace")
                maps.until("maps-library-search-cleared", lambda o: (field := focused_field(o, prompt)) and not field.value)
        maps.paste("maps-library-search", query)
    maps.until("maps-library-query-ready", ready_to_submit)
    maps.key("maps-submit-library-search", "Return")

    def directions(observation):
        items = rows(observation.text)
        heading = unique(items, lambda row: row.text.startswith("标题")
                         and "中国国家图书馆, 图书馆 · 北京市海淀区" in row.text)
        if not heading:
            return None
        return unique(list(descendants(items, heading)),
                      lambda row: re.match(r"button (?:路线|开车(?:\d+分钟|\d+小时(?:\d+分钟)?))(?:,|$)", row.text) is not None)

    maps.click("maps-open-directions-from-library-card", maps.until("maps-library-directions", directions))


def find_route(maps: TargetWindow, *, route_label: str | None = None) -> Observation:
    initial = maps.read("maps-initial")
    if any(maps_editor(initial, label) for label in ("起点", "终点")) or visible_route_details(initial):
        raise RuntimeError("Use a warm Maps window at the map or unexpanded route overview")
    open_directions_for_library(maps, initial)

    def origin_for_library(observation):
        items = rows(observation.text)
        destination = route_field(items, "终点")
        return route_field(items, "起点") if destination and destination.value == "中国国家图书馆" else None

    origin = maps.until("maps-library-destination-committed", origin_for_library)
    if origin.value != "天安门":
        try:
            maps.click("maps-open-origin-proxy", origin)
        except ComputerUseError as error:
            if error.code != "stale_target" or error.effect != "none":
                raise
            # New route content can replace the display field after its first
            # appearance. Reacquire the task's field in the confirmed form.
            origin = maps.until("maps-library-origin-reobserved", origin_for_library)
            maps.click("maps-open-current-origin-proxy", origin)
        choose_place(maps, "起点", "天安门", "天安门", "长安街北侧")

    mode = maps.until("maps-endpoints-confirmed", confirmed_transit)
    if not mode.text.startswith("(*)"):
        maps.click("maps-select-public-transport", mode)
    top = maps.until("maps-route-overview", transit_overview, timeout=15.0)
    if route_label:
        route = maps.until("maps-metro-candidate", lambda o: itinerary_candidate(o, route_label))
        if route.ref != top.ref:
            maps.click("maps-select-metro-route", route)
    frame = maps.read("maps-overview-image", view="both")
    if not transit_overview(frame) or not itinerary_candidate(frame, route_label):
        raise RuntimeError("The screenshot and refreshed tree did not show the expected transit route overview")
    return frame


def open_details(
    maps: TargetWindow, frame: Observation, pixel: tuple | None, *, route_label: str | None = None,
) -> list[str]:
    route = itinerary_candidate(frame, route_label)
    if route is None:
        raise RuntimeError("The delivered frame does not show a subway candidate")
    capture = maps.journal.delivered_captures.get("maps-overview-image")
    point_evidence = {}
    point = screenshot_point(frame, route, detail=True, pixel=pixel, capture=capture,
                             live_window_frame=maps.live_window_frame, point_evidence=point_evidence)
    if point_evidence:
        maps.journal.detail_anchor = {**point_evidence, "image_point": point}
    maps.click_image(MAPS_DETAIL_CLICK, point)

    return maps.until("maps-route-details", visible_route_details)


def visible_route_details(observation: Observation) -> list[str] | None:
    items = rows(observation.text)
    labels = [row.text.partition(") ")[2] for row in items]
    headings = [index for index, label in enumerate(labels) if label.partition(",")[0] == "详细信息"]
    if len(headings) != 1:
        return None
    heading = headings[0]
    depth = items[heading].depth
    start, end = heading + 1, len(items)
    # Maps exposes the header and the directions as sibling containers, in
    # either order. Only read the directions in the header's own panel.
    for index in range(heading - 1, -1, -1):
        ancestor = items[index]
        if ancestor.depth >= depth:
            continue
        depth = ancestor.depth
        if ancestor.text.split()[0] == "群组":
            start = index + 1
            end = next((i for i in range(heading + 1, len(items)) if items[i].depth <= depth), len(items))
            break
    steps = []
    for label in labels[start:end]:
        if match := re.match(r'^"((?:出发|步行至|乘坐|在[^"]*下车|到达)[^"]*)"', label):
            steps.append(match[1])
    if len(steps) < 6 or len(steps) % 2:
        return None
    depart, walk_to_rail, *legs, walk_to_destination, arrive = steps
    if not (
        re.match(r"出发[,，].*长安街北侧", depart)
        and re.match(r"步行至[^,，]+地铁站", walk_to_rail)
        and legs[-1].startswith("在国家图书馆下车")
        and walk_to_destination.startswith("步行至目的地")
        and re.match(r"到达[,，].*中关村南大街\s*33\s*号", arrive)
    ):
        return None
    if any(
        not re.match(r"乘坐\d+\s*号线[^,，]*地铁", board) or not re.match(r"在[^,，]+下车", alight)
        for board, alight in zip(legs[::2], legs[1::2], strict=True)
    ):
        return None
    return steps


def printed_details(pages: str) -> list[str]:
    # PDFKit extracts some glyphs as CJK radicals, which NFKC leaves in
    # place. Match the equivalent characters displayed on the page.
    radicals = str.maketrans("⻔⻄⻋⻓", "门西车长")
    normalized = normalize("NFKC", pages).translate(radicals)
    addresses = re.search(r"长安街北侧\s+北京市\s+中关村南大街\s*33\s*号", normalized)
    page_lines = [line.strip() for line in normalized.splitlines() if line.strip()]
    positions = [
        index for index, line in enumerate(page_lines) if re.match(r"步行至|乘坐|在.*下车|到达$", line)
    ]
    failure = "Maps' PDF did not contain the complete expected subway itinerary in order"
    if not addresses or len(positions) < 5 or len(positions) % 2 != 1:
        raise RuntimeError(failure)
    steps = [page_lines[index] for index in positions]
    walk_to_rail, *legs, walk_to_destination, arrive = steps
    destination = page_lines[positions[-1] + 1 : positions[-1] + 2]
    if not (
        re.fullmatch(r"步行至[^,，]+地铁站", walk_to_rail)
        and legs[-1] == "在国家图书馆下车"
        and walk_to_destination == "步行至目的地"
        and arrive == "到达"
        and destination == ["中国国家图书馆"]
        and all(
            re.fullmatch(r"乘坐[^,，]+线地铁", board) and re.fullmatch(r"在[^,，]+下车", alight)
            for board, alight in zip(legs[::2], legs[1::2], strict=True)
        )
    ):
        raise RuntimeError(failure)
    return [*steps, *destination]


def details_from_print_preview(computer: Computer, maps: TargetWindow, app_name: str, app_id: int, directory: Path):
    """Read the native print rendering of Maps' current route without printing."""
    title = "到“中国国家图书馆”的路线"
    temporary = Path.home() / "Documents" / (title + ".pdf")
    output = directory / "selected-route.pdf"
    if temporary.exists() or temporary.is_symlink() or output.exists():
        raise RuntimeError("The local test PDF path must be available for a new export")

    def modal(label, *markers):
        for choice in computer.list_windows(app_name=app_name).windows:
            if choice.app_id != app_id or choice.title not in (None, "", "保存"):
                continue
            target = TargetWindow(maps.app, choice.window_ref, maps.journal)
            state = target.read(f"{label}-{choice.window_ref}")
            if "Window relation: modal" in state.text and all(marker in state.text for marker in markers):
                return target, state
        return None

    def press_once(target, label, row):
        try:
            target.action(label, row, "AXPress")
        except ComputerUseError as error:
            # The app may have already opened or closed a sheet. Only the next
            # scoped observation or the new output file can settle this step.
            if error.effect != "possible":
                raise

    maps.key("maps-preview-current-route", "super+p")
    preview, frame = wait_for(
        lambda: modal("maps-current-print-preview", "打印机", "纸张大小"),
        "Maps did not open a preview for the current route",
        timeout=15,
    )
    pdf = unique(rows(frame.text), lambda row: row.text == "按钮 PDF")
    if not pdf:
        raise RuntimeError("The preview does not contain a unique PDF save control")
    press_once(preview, "maps-open-local-pdf-save", pdf)
    saver, save = wait_for(
        lambda: modal("maps-current-pdf-save", "保存为：", "button 保存", title),
        "The selected route's PDF save sheet was not observed",
        timeout=15,
    )
    items = rows(save.text)
    field = unique(items, lambda row: "保存为：" in row.text and row.focused and row.value == title)
    button = unique(items, lambda row: row.text == "button 保存")
    if not field or not button or not any("位置：" in row.text and "Value: 文稿" in row.text for row in items):
        raise RuntimeError("The selected route's local file name and location were not confirmed")
    if temporary.exists() or temporary.is_symlink():
        raise RuntimeError("The exact preview path is already occupied")
    press_once(saver, "maps-save-local-route-pdf", button)
    wait_for(
        lambda: temporary.is_file() and temporary.read_bytes().startswith(b"%PDF-"),
        "The new route PDF did not arrive at the verified location",
        timeout=15,
    )
    temporary.rename(output)
    read_pdf = Path(__file__).with_name("fixtures") / "ReadPrintPDF.swift"
    pages = subprocess.run(
        ["xcrun", "swift", str(read_pdf), str(output)], capture_output=True, check=True, text=True, timeout=40
    ).stdout
    (directory / "maps-printed-route.txt").write_text(pages, encoding="utf-8")
    return printed_details(pages)


def focused_field(observation: Observation, prompt: str | None) -> Row | None:
    return unique(
        rows(observation.text),
        lambda row: (
            row.focused
            and row.text.startswith(("文本栏", "搜索文本栏"))
            and "Placeholder:" in row.text
            and (prompt is None or f"Placeholder: {prompt}" in row.text)
        ),
    )


def media_fields(observation: Observation) -> list[Row]:
    return [
        row for row in rows(observation.text)
        if row.text.startswith(("文本栏", "搜索文本栏")) and "Placeholder: 搜索…" in row.text
    ]


def chooser_candidate(items: list[Row], field: Row, prompt: str | None, expected_name: str) -> Row | None:
    first = next(index for index, row in enumerate(items) if row.ref == field.ref)
    file = Path(expected_name)
    names = (expected_name, file.stem, f"{file.stem}, {file.suffix}")
    spellings = {spelling for name in names for spelling in (name, json.dumps(name, ensure_ascii=False))}
    suffixes = tuple(" " + spelling for spelling in spellings)
    # The switcher publishes highlighted filename fragments in the clickable
    # label and a space-separated rendering in its child. Preserve literal
    # whitespace runs in both; an adjacent option may differ by one space.
    fragments = [*re.split("( +)", file.stem), file.suffix]
    highlighted = json.dumps(", ".join(dict.fromkeys(fragments)), ensure_ascii=False)
    rendered = "container " + " ".join(fragments)
    owner = None
    named_options = set()
    candidates = {}
    for index in range(first + 1, len(items)):
        row = items[index]
        if row.depth < field.depth:
            break
        label = row.text.partition(", Value:")[0]
        if owner is not None and row.depth <= owner.depth:
            owner = None
        if "(clickable)" in label:
            owner = row
            title = label.partition("(clickable)")[2].strip()
            if row.depth == field.depth and title and not title.startswith("Value:"):
                named_options.add(row.ref)
        if prompt == PALETTE_PROMPT:
            matched = re.search(r"白板\s*:\s*新建白板\s*$", label) is not None
        else:
            title = label.partition("(clickable) ")[2] or label.removeprefix("container ")
            matched = title in spellings or (title == label and label.endswith(suffixes)) or (
                " " in file.stem and owner is not None and owner == items[index - 1]
                and row.depth == owner.depth + ROW_INDENT
                and owner.text.partition(", Value:")[0] == f"container (clickable) {highlighted}"
                and label == rendered
            )
        if matched:
            candidate = owner or row
            candidates[candidate.ref] = candidate
    return next(iter(candidates.values())) if len(candidates) == 1 and not named_options - candidates.keys() else None


def choose_named_result(
    window: TargetWindow, label: str, prompt: str | None, query: str, expected_name: str,
    *, before_submit: Callable[[], None] | None = None,
):
    initial = window.until(f"{label}-chooser", lambda observation: focused_field(observation, prompt))
    if initial.value:
        raise RuntimeError(f"{label}: chooser started with existing text")
    window.paste(f"{label}-filter", query)

    def ready(observation):
        field = focused_field(observation, prompt)
        if not field or field.ref != initial.ref or field.value != query:
            return None
        return chooser_candidate(rows(observation.text), field, prompt, expected_name)

    window.until(f"{label}-unique-result", ready, timeout=12.0)
    if before_submit is not None:
        before_submit()
    window.key(f"{label}-submit-once", "Return")


def make_board(obsidian: TargetWindow, vault: Path, title: str) -> Path:
    initial = obsidian.read("obsidian-initial")
    if not any(f" - {vault.name} - Obsidian" in row.text for row in rows(initial.text)):
        raise RuntimeError("Obsidian window does not show the requested test vault")
    if focused_field(initial, None):
        raise RuntimeError("Close the Obsidian chooser before starting the acceptance case")
    obsidian.key("obsidian-open-command-palette", "super+p")
    choose_named_result(obsidian, "obsidian-new-canvas", PALETTE_PROMPT, "新建白板", "新建白板")
    obsidian.until(
        "obsidian-untitled-selection",
        lambda observation: unique(
            rows(observation.text),
            lambda row: (
                row.focused
                and row.text.startswith("文本输入区")
                and row.value.startswith("未命名")
                and row.attribute("Selected text") == row.value
            ),
        ),
    )
    obsidian.paste("obsidian-name-new-canvas", title)
    obsidian.until(
        "obsidian-new-title",
        lambda observation: unique(
            rows(observation.text), lambda row: row.focused and row.text.startswith("文本输入区") and row.value == title
        ),
    )
    obsidian.key("obsidian-commit-new-title", "Return")
    path = vault / (title + ".canvas")
    obsidian.until(
        "obsidian-named-canvas", lambda observation: board_title(observation, title, vault) and path.is_file()
    )
    return path


def select_board(
    obsidian: TargetWindow, vault: Path, title: str, label: str,
    *, before_submit: Callable[[], None] | None = None,
):
    obsidian.key(f"obsidian-{label}-open-switcher", "super+o")
    options = {"before_submit": before_submit} if before_submit is not None else {}
    choose_named_result(
        obsidian, f"obsidian-{label}", FILE_PROMPT, title, title + ".canvas", **options,
    )
    obsidian.until(
        f"obsidian-{label}-confirmed",
        lambda observation: board_title(observation, title, vault) and not focused_field(observation, FILE_PROMPT),
    )


def attachment_luminance(image: Image.Image) -> tuple[int, ...]:
    width, height = image.size
    dx, dy = round(width * 0.04), round(height * 0.04)
    # Omit the rounded card border and suppress renderer resampling differences.
    interior = image.crop((dx, dy, width - dx, height - dy)).convert("L")
    return interior.resize((64, 48), Image.Resampling.BILINEAR).filter(
        ImageFilter.GaussianBlur(1),
    ).get_flattened_data()


def delivered_window_pixel_rect(
    image_size: tuple[int, int], capture: Mapping, window_rect: tuple[float, ...],
    target_rect: tuple[float, ...] | None = None,
) -> tuple[int, int, int, int]:
    """Map the original window or one of its screen rectangles to the delivered pixels."""
    coordinates = capture.get("coordinates") or {}
    transform = coordinates.get("toNative")
    if not (
        (coordinates.get("space"), coordinates.get("origin"), coordinates.get("nativeSpace"))
        == ("window-pixels", "top-left", "screen-points")
        and isinstance(transform, (tuple, list)) and len(transform) == 6
        and all(type(number) in (float, int) and isfinite(number) for number in transform)
    ):
        raise RuntimeError("The delivered capture had no supported window pixel coordinates")
    sx, skew_y, skew_x, sy, _, _ = transform
    if sx <= 0 or sy <= 0 or skew_x != 0 or skew_y != 0:
        raise RuntimeError("The delivered capture had no supported window pixel scale")

    image_width, image_height = image_size
    piece = capture.get("root_piece")
    native_width, native_height = capture["native_pixels"] if piece is not None else image_size
    left, top, width, height = piece if piece is not None else (0, 0, image_width, image_height)
    wx, wy, ww, wh = window_rect
    if not (
        0 <= left < left + width <= image_width and 0 <= top < top + height <= image_height
        and min(native_width, native_height) > 0
        and all(type(number) in (float, int) and isfinite(number) for number in window_rect)
        and isclose(native_width * sx, ww, abs_tol=0.5, rel_tol=0)
        and isclose(native_height * sy, wh, abs_tol=0.5, rel_tol=0)
    ):
        raise RuntimeError("The capture size did not match the original window")
    root = (round(left), round(top), round(left + width), round(top + height))
    if target_rect is None:
        return root

    x, y, w, h = target_rect
    if not all(type(number) in (float, int) and isfinite(number) for number in target_rect) or min(w, h) <= 0:
        raise RuntimeError("The reopened tree did not supply valid target geometry")
    scale_x, scale_y = width / (native_width * sx), height / (native_height * sy)
    crop = (
        round(left + (x - wx) * scale_x), round(top + (y - wy) * scale_y),
        round(left + (x + w - wx) * scale_x), round(top + (y + h - wy) * scale_y),
    )
    x0, y0, x1, y1 = crop
    if not (root[0] <= x0 < x1 <= root[2] and root[1] <= y0 < y1 <= root[3]):
        raise RuntimeError("The target was outside the original window's delivered image piece")
    if any(x0 < px + pw and x1 > px and y0 < py + ph and y1 > py
           for px, py, pw, ph in capture.get("covering_pieces", ())):
        raise RuntimeError("A later delivered image piece covers the target pixel region")
    return crop


def reopened_attachment_render(observation: Observation, attachment: Path, capture: Mapping | None) -> dict:
    """Compare the delivered window pixels at the exact attachment's AX bounds."""
    proof = {"status": "inconclusive", "attachment": attachment.name}
    row = unique(rows(observation.text), lambda item: f"/{attachment.name}?" in unquote(item.text))
    roots = list(dict.fromkeys(WINDOW_ROOT.findall(observation.text)))
    if row is None or len(roots) != 1:
        return {**proof, "reason": "The reopened tree did not identify one original window and attachment resource"}
    data = bytes(observation.screenshot or b"")
    if not capture or not capture.get("capture") or capture.get("sha256") != sha256(data).hexdigest():
        return {**proof, "reason": "No exact delivered window capture was available"}
    proof.update(capture=capture["capture"], windowID=capture["windowID"])
    try:
        window = bounds(observation, int(roots[0]))
        media = bounds(observation, row.ref)
        keys = ("x", "y", "width", "height")
        with Image.open(BytesIO(data)) as screen, Image.open(attachment) as source:
            pixel_rect = delivered_window_pixel_rect(
                screen.size, capture, tuple(window.get(key) for key in keys), tuple(media.get(key) for key in keys),
            )
            x, y, right, bottom = pixel_rect
            if right - x < 64 or bottom - y < 48:
                return {**proof, "reason": "The attachment was too small to compare"}
            proof["pixel_rect"] = pixel_rect
            expected = attachment_luminance(source)
            actual = attachment_luminance(screen.crop(pixel_rect))
    except (ComputerUseError, RuntimeError, OSError, ValueError) as error:
        return {**proof, "reason": str(error)}
    if all(value == expected[0] for value in expected):
        return {**proof, "reason": "The attachment has insufficient contrast for a render comparison"}
    try:
        similarity = correlation(expected, actual)
    except StatisticsError:
        similarity = None
    # The archived real render stays above this similarity across tested display scales.
    status = "pass" if similarity is not None and similarity >= 0.95 else "mismatch"
    return {**proof, "status": status, "luma_correlation": similarity}


def import_and_reopen(obsidian: TargetWindow, vault: Path, path: Path, attachment: Path, switch_away: str) -> dict:
    initial = wait_for(lambda: read_board(path), "Target canvas file was not readable")
    if board_attachment(initial, vault, attachment):
        raise RuntimeError("The target canvas already references the requested test attachment")
    frame = obsidian.read("obsidian-media-button")
    if not board_title(frame, path.stem, vault):
        raise RuntimeError("The target canvas is not open in the bound Obsidian window")
    button = unique(rows(frame.text), lambda row: row.text.partition(", Value:")[0].endswith(") " + MEDIA_BUTTON))
    if not button:
        raise RuntimeError("Could not identify one Add media control in the canvas")
    obsidian.click("obsidian-open-media-picker", button)
    fields = obsidian.until("obsidian-media-picker-opened", media_fields)
    if len(fields) != 1 or not fields[0].focused:
        raise RuntimeError("The media action did not open exactly one focused picker")
    choose_named_result(obsidian, "obsidian-media-picker", "搜索…", attachment.stem, attachment.name)

    def saved_attachment():
        board = read_board(path)
        return added_attachment(initial, board, vault, attachment) if board else None

    inserted = wait_for(saved_attachment, "The selected image did not appear as a persisted file node")
    obsidian.until(
        "obsidian-media-picker-closed",
        lambda observation: not media_fields(observation),
    )

    def record_node_before_leaving():
        nonlocal inserted
        # Obsidian can persist a placeholder size while it loads the image on the original canvas.
        current = wait_for(saved_attachment, "The imported file node was missing before switching canvases")
        if current["id"] != inserted["id"]:
            raise RuntimeError("The imported file node was replaced before switching canvases")
        inserted = current

    select_board(obsidian, vault, switch_away, "away", before_submit=record_node_before_leaving)
    select_board(obsidian, vault, path.stem, "reopen")
    reopened_image = obsidian.read("obsidian-reopened-image", view="both")
    if not board_title(reopened_image, path.stem, vault):
        raise RuntimeError("The delivered reopened image did not show the target canvas")
    if not any(
        "/" + attachment.name + "?" in unquote(item.text)
        or ("图像" in item.text and attachment.name in unquote(item.text))
        for item in rows(reopened_image.text)
    ):
        raise RuntimeError("Reopened canvas did not expose the matching attachment image")
    reopened = read_board(path)
    if not reopened or added_attachment(initial, reopened, vault, attachment) != inserted:
        raise RuntimeError("File node did not persist unchanged through reopen")
    capture = obsidian.journal.delivered_captures.get("obsidian-reopened-image")
    obsidian.journal.reopened_attachment_render = reopened_attachment_render(reopened_image, attachment, capture)
    return inserted


def run(args) -> dict:
    vault = args.vault.resolve(strict=True)
    if not (vault / ".obsidian").is_dir():
        raise RuntimeError("Use an existing Obsidian test vault")
    target_title = args.existing_board or args.title
    for name in (target_title, args.switch_away):
        if not name or Path(name).name != name or name in (".", "..") or name.endswith(".canvas"):
            raise ValueError("Specify canvas basenames without extensions")
    target_path = vault / (target_title + ".canvas")
    switch_path = vault / (args.switch_away + ".canvas")
    if target_path == switch_path or not switch_path.is_file():
        raise RuntimeError("Choose a different, existing canvas to switch away")
    if args.existing_board:
        fixture = read_board(target_path)
        if not fixture or not fixture["edges"] or not any(node["type"] == "text" for node in fixture["nodes"]):
            raise RuntimeError("The existing test canvas must contain a text card and a connection")
    elif target_path.exists():
        raise RuntimeError("Choose an unused name for the new test canvas")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    summary = {"task": "maps-to-obsidian", "started": time()}
    observer = DesktopMonitor(output)
    journal = Journal(output, before_action=observer.require_no_interference)
    maps_wid = getattr(args, "maps_wid", None)
    picker_pairs = getattr(args, "picker_window", None) or ()
    picker_windows = dict(picker_pairs)
    if picker_pairs and (len(picker_pairs) != 2 or len(picker_windows) != 2 or maps_wid not in picker_windows):
        raise ValueError("Prepare exactly the Maps WID and the original Obsidian WID for this picker trial")
    obsidian_wid = next((wid for wid in picker_windows if wid != maps_wid), None)
    proof_path = getattr(args, "installation_proof", None)
    source_proof_path = getattr(args, "source_parent_proof", None)
    if source_proof_path is not None and (proof_path is not None or picker_windows):
        raise ValueError("Choose the source parent driver independently of wheel and picker testing")
    selected_bindings = {}
    bound_windows = {"maps": None, "obsidian": None}
    picker_driver_closed_ns = None
    environ.setdefault("COMPUTER_USE_DIAGNOSE_KEY_EVENTS", "1")
    environ.setdefault("COMPUTER_USE_DIAGNOSE_WINDOW_ORDER", "1")
    set_diagnostic_handler(journal.diagnostic)
    try:
        runtime = source_parent_runtime_snapshot(ROOT) if source_proof_path is not None else runtime_snapshot(ROOT)
        emit_json(output / "runtime.json", runtime)
        installation = None
        if source_proof_path is not None:
            verify_source_parent_proof(runtime, json.loads(source_proof_path.read_text(encoding="utf-8")))
            summary["source_parent"] = {
                "proof": str(source_proof_path), "source_sha256": runtime["source"]["source_sha256"],
            }
        elif proof_path is not None:
            if Path(runtime["driver"]["command"]).match(MACOS_PARENT_DRIVER.as_posix()):
                raise RuntimeError("Use source-parent proof for the development driver")
            installation = json.loads(proof_path.read_text(encoding="utf-8"))
            if not isinstance(installation, dict) or not all(
                re.fullmatch(r"[0-9a-f]{64}", str(installation.get(key, "")))
                for key in ("wheel_sha256", "driver_sha256", "native_read_sha256")
            ):
                raise ValueError("The installation proof requires wheel, driver and native read engine SHA-256 hashes")
            summary["installation"] = {"proof": str(proof_path), "wheel_sha256": installation.get("wheel_sha256")}
        with Computer(allow_global_input=False) as computer:
            if picker_windows:
                summary["picker_admission"] = observer.require_picker_admission()
                prepare_window_sharing(computer, picker_windows.items())
                summary["picker_windows"] = picker_windows
            observer.start()
            map_choices = computer.list_windows(app_name=args.maps_name).windows
            map_choice = (
                find_maps_window(computer, map_choices, args.maps_title,
                                 lambda: observer.window_identity(maps_wid, "com.apple.Maps", args.maps_name))
                if maps_wid is not None else find_window(map_choices, args.maps_title)
            )
            bound_windows["maps"] = maps_wid
            obsidian_choices = computer.list_windows(app_name="Obsidian").windows
            board_choice = (
                find_maps_window(computer, obsidian_choices, args.obsidian_title,
                                 lambda: observer.window_identity(obsidian_wid, "md.obsidian", "Obsidian"))
                if obsidian_wid is not None else find_window(obsidian_choices, args.obsidian_title)
            )
            bound_windows["obsidian"] = obsidian_wid
            if picker_windows and (
                observer.window_identity(maps_wid, "com.apple.Maps", args.maps_name)[0] != picker_windows[maps_wid]
                or observer.window_identity(obsidian_wid, "md.obsidian", "Obsidian")[0] != picker_windows[obsidian_wid]
            ):
                raise RuntimeError("A selected window's current process differs from the authorized picker identity")
            summary["running_driver"] = verified_driver(computer, runtime["driver"], installation)
            if picker_windows:
                journal.picker_scope = (summary["running_driver"]["pid"], picker_windows)
            emit_json(output / "targets.json", {"maps": map_choice, "obsidian": board_choice})
            if args.maps_ref or args.obsidian_ref:
                summary["previous_catalogue_refs"] = {"maps": args.maps_ref, "obsidian": args.obsidian_ref}
            selected_bindings = {
                "maps": observed_binding(computer, map_choice),
                "obsidian": observed_binding(computer, board_choice),
            }
            maps = TargetWindow(
                computer.app(map_choice.app_id), map_choice.window_ref, journal, selected_bindings["maps"], maps_wid,
                live_window_frame=lambda wid: observer.window_identity(
                    wid, "com.apple.Maps", args.maps_name, unique_frame=False,
                )[2],
            )
            obsidian = TargetWindow(computer.app(board_choice.app_id), board_choice.window_ref, journal,
                                    selected_bindings["obsidian"], obsidian_wid)
            bound_windows.update(maps=maps.expected_wid, obsidian=obsidian.expected_wid)
            route_label = getattr(args, "metro_route_label", None)
            itinerary = {"route_label": route_label} if route_label else {}
            frame = find_route(maps, **itinerary)
            if args.details_from_print_preview:
                summary["details"] = details_from_print_preview(computer, maps, args.maps_name, map_choice.app_id, output)
                summary["detail_route"] = "native_print_preview"
            else:
                summary["details"] = open_details(maps, frame, args.detail_pixel, **itinerary)
                summary["detail_route"] = "info_hotspot"
            image = bytes(frame.screenshot or b"")
            observer.require_no_interference()
            attachment, digest = save_attachment(image, vault)
            journal.record(step="host-publish-attachment", path=str(attachment), sha256=digest, at=time())
            summary.update(attachment=str(attachment), attachment_sha256=digest, attachment_bytes=len(image))
            if args.existing_board:
                select_board(obsidian, vault, target_title, "select-fixture")
                board = target_path
            else:
                board = make_board(obsidian, vault, target_title)
            summary["board"] = str(board)
            summary["node"] = import_and_reopen(obsidian, vault, board, attachment, args.switch_away)
            if sha256(attachment.read_bytes()).hexdigest() != digest:
                raise RuntimeError("The durable attachment bytes differ from the delivered screenshot")
            if verified_driver(computer, runtime["driver"], installation) != summary["running_driver"]:
                raise RuntimeError("The connected SDK driver changed during the workflow")
            engine = read_engine_snapshot()
            if installation is not None and (not engine or engine.get("sha256") != installation.get("native_read_sha256")):
                raise RuntimeError("The loaded native read engine does not match the installation proof")
            if source_proof_path is not None and engine != runtime["read_engine"]:
                raise RuntimeError("The loaded native read engine changed since source-parent verification")
            summary["read_engine"] = engine
            summary["effect_verified"] = True
        if picker_windows:
            picker_driver_closed_ns = observer_time_ns()
    except Exception as error:  # noqa: BLE001 - Record the first failed step and stop interacting.
        summary.update(effect_verified=False, error=str(error), error_type=type(error).__name__)
        (output / "exception.txt").write_text(traceback.format_exc(), encoding="utf-8")
    finally:
        set_diagnostic_handler(None)
        ordinary = (
            (proof_path is not None or source_proof_path is not None) and args.existing_board is None
            and args.detail_pixel is None and summary.get("detail_route") == "info_hotspot"
        )
        if picker_windows:
            summary["picker_cleanup"] = journal.picker_cleanup()
            if ordinary and summary["picker_cleanup"]["status"] == "pass":
                observer.picker_driver_closed_ns = picker_driver_closed_ns
        captured_windows, capture_evidence = journal.physical_windows(selected_bindings)
        # The desktop observer covers a joined window even when the workflow stops before its first screenshot.
        physical_targets = {label: wid or captured_windows.get(label) for label, wid in bound_windows.items()}
        for label, evidence in capture_evidence.items():
            evidence["boundWindowID"] = bound_windows[label]
        summary.update(
            desktop=observer.finish(physical_targets.values()), physical_targets=physical_targets, finished=time()
        )
        if maps_wid is not None:
            summary["requested_maps_wid"] = maps_wid
        if summary.get("effect_verified") and any(
            name not in journal.delivered_captures
            or captured_windows.get(label) != journal.delivered_captures[name]["windowID"]
            or physical_targets.get(label) != journal.delivered_captures[name]["windowID"]
            for label, name in (("maps", "maps-overview-image"), ("obsidian", "obsidian-reopened-image"))
        ):
            summary.update(effect_verified=False, error="A delivered screenshot did not match the monitored physical window")
        emit_json(output / "capture-window-evidence.json", capture_evidence)
        emit_json(output / "delivered-screenshot-evidence.json", journal.delivered_captures)
        if "read_engine" not in summary:
            summary["read_engine"] = read_engine_snapshot()
        summary["passed"] = summary.get("effect_verified", False) and summary["desktop"]["status"] == "pass"
        summary["release_passed"] = False
        evidence_key, verdict_key = (
            ("source_background_evidence", "source_background_passed") if source_proof_path is not None
            else ("release_evidence", "release_passed")
        )
        summary[verdict_key] = False
        if summary.get("effect_verified") and ordinary:
            render = getattr(journal, "reopened_attachment_render", None) or {"status": "inconclusive"}
            wid = physical_targets["maps"]
            try:
                owner, _, _ = observer.window_identity(wid, "com.apple.Maps", args.maps_name, unique_frame=False)
                click = journal.detail_click_evidence(summary["running_driver"]["pid"], wid, owner)
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
                click = {"status": "inconclusive", "reason": str(error)}
            summary[evidence_key] = {"maps_click": click, "reopened_attachment": render}
            summary[verdict_key] = summary["passed"] and click["status"] == render["status"] == "pass" and (
                not picker_windows or (
                    summary["picker_cleanup"]["status"] == "pass"
                    and summary["desktop"].get("post_exit", {}).get("status") == "pass"
                )
            )
        emit_json(output / "result.json", summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--maps-name", default="地图", help="Exact application display name in the window catalogue")
    parser.add_argument("--maps-title", help="Exact title of the existing Maps test window")
    parser.add_argument("--maps-wid", type=int, help="Independently observed on-screen Maps WID for duplicate titles")
    parser.add_argument(
        "--picker-window", action="append", nargs=2, type=int, metavar=("WID", "PID"),
        help="Before desktop sampling, explicitly prepare one original window using the macOS system picker",
    )
    parser.add_argument("--obsidian-title", help="Exact title of the existing Obsidian test window")
    for application in ("maps", "obsidian"):
        parser.add_argument(
            f"--{application}-ref", nargs=2, type=int, metavar=("APP_ID", "WINDOW_REF"),
            help="Previous session's reference, accepted alongside the exact title for catalogue comparison",
        )
    parser.add_argument(
        "--list-windows", action="store_true", help="Read and print the public catalogue without any input"
    )
    parser.add_argument("--vault", type=Path)
    parser.add_argument(
        "--metro-route-label",
        help="Unique visible summary of the subway option identified in the current Maps overview",
    )
    canvas = parser.add_mutually_exclusive_group()
    canvas.add_argument("--title", help="Unused new canvas basename at the vault root")
    canvas.add_argument("--existing-board", help="Existing disposable canvas with a text card and a connection")
    parser.add_argument("--switch-away", help="Existing canvas basename at the vault root")
    parser.add_argument(
        "--detail-pixel",
        nargs=2,
        type=float,
        metavar=("X", "Y"),
        help="Validated detail glyph in the current delivered frame, if geometry cannot be mapped",
    )
    parser.add_argument(
        "--details-from-print-preview",
        action="store_true",
        help="Verify the selected route's native print rendering using a local evidence PDF",
    )
    parser.add_argument("--output", type=Path, help="New directory for receipts, observations and independent samples")
    proof = parser.add_mutually_exclusive_group()
    proof.add_argument("--installation-proof", type=Path, help="Expected wheel installation verification JSON")
    proof.add_argument("--source-parent-proof", type=Path, help="Recorded source parent runtime JSON")
    proof.add_argument("--write-source-parent-proof", type=Path, help="Record the local parent runtime without opening a driver")
    parser.add_argument(
        "--require-ordinary-background", action="store_true",
        help="Require the claimed runtime, independent desktop evidence, ordinary click and rendered reopen",
    )
    args = parser.parse_args()
    if args.source_parent_proof and args.picker_window:
        parser.error("The source parent driver uses the host's permissions")
    if args.require_ordinary_background and (args.list_windows or args.write_source_parent_proof is not None):
        parser.error("Ordinary background verification runs the full workflow")
    if args.write_source_parent_proof is not None:
        emit_json(args.write_source_parent_proof, source_parent_runtime_snapshot(ROOT))
        return 0
    if args.list_windows:
        with Computer(allow_global_input=False) as computer:
            choices = {name: computer.list_windows(app_name=name) for name in (args.maps_name, "Obsidian")}
        print(json.dumps(choices, ensure_ascii=False, indent=2, default=json_default))  # noqa: T201
        return 0
    if not args.maps_title or not args.obsidian_title:
        parser.error("Set --maps-title and --obsidian-title from --list-windows. Numeric references are session-local.")
    if not all((args.vault, args.title or args.existing_board, args.switch_away, args.output)):
        parser.error("Require --vault, one of --title or --existing-board, --switch-away and --output")
    if args.details_from_print_preview and args.detail_pixel:
        parser.error("Select either native print preview or an Info hotspot pixel")
    if args.require_ordinary_background and (
        not (args.installation_proof or args.source_parent_proof)
        or args.existing_board or args.details_from_print_preview or args.detail_pixel
    ):
        parser.error("Ordinary background verification requires runtime proof, a new canvas and automatic Info selection")
    if args.maps_wid is not None and not 0 < args.maps_wid <= 0xFFFFFFFF:
        parser.error("The Maps WID must be a positive physical window number")
    result = run(args)
    print(json.dumps(result, ensure_ascii=False, indent=2))  # noqa: T201
    verdict = "source_background_passed" if args.source_parent_proof else "release_passed"
    return 0 if result[verdict if args.require_ordinary_background else "passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
