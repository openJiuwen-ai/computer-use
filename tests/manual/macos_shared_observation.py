# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Compare the installed SDK and driver on an isolated, background-only colour fixture."""

import argparse
import asyncio
import hashlib
import json
import math
import os
import select
import subprocess
import sys
import tempfile
import time
from collections import Counter
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import computer_use
from computer_use import Computer
from computer_use.diagnostics import set_diagnostic_handler
from computer_use.session.results import display_read_results
from computer_use.session.window_catalogue import native_window_identity
from macos_window_preview import build_fixture, read_state
from PIL import Image, ImageChops


class Metrics:
    def __init__(self):
        self.events = Counter()
        self.processes = {os.getpid()}
        self.driver = None
        self.path = None
        self.windows = {}
        self.primary = None
        self.captures = []
        self.start = time.monotonic()

    def record(self, event):
        if event["kind"] == "connection":
            self.driver = event["pid"]
            self.processes.add(self.driver)
            self.path = event["executable"]
        if event["kind"] == "backend_diagnostic" and isinstance(event["value"], dict):
            item = event["value"]
            kind = item.get("kind", "")
            if kind in {"window_capture_live", "window_capture_once", "frame_stream_started", "frame_stream_probe"}:
                role = "target" if item.get("window") == self.primary else "other"
                self.events[role + "_" + kind] += 1
            if os.environ.get("CUA_OBSERVATION_TRACE") and kind.startswith(("frame_", "window_capture_")):
                target_key = self.windows.setdefault(item.get("window"), len(self.windows))
                details = tuple(item.get(key) for key in ("phase", "outcome", "durationMs"))
                sys.stderr.write(f"{time.monotonic() - self.start:.3f} {target_key} {kind} {details}\n")
            if kind == "window_capture_png":
                self.events["png_hit" if item.get("cached") else "png_miss"] += 1
            if kind == "window_capture_join" and item.get("phase") == "pixelsBegan":
                self.events["pixels_requested"] += 1
                if item.get("window") == self.primary:
                    self.events["target_pixels"] += 1
            if kind in {"frame_stream_started", "frame_stream_stopped", "window_capture_live",
                        "frame_service_unavailable", "frame_stream_render", "window_capture_once", "frame_stream_probe", "frame_png_hit", "frame_png_miss"}:
                self.events[kind] += 1
                if item.get("servicePID"):
                    self.processes.add(item["servicePID"])
        if event["kind"] == "command_end" and event["method"] == "capture":
            result = event.get("result") or {}
            image = result.get("image") or {}
            self.captures.append({
                "status": event["status"], "code": (event.get("failure") or {}).get("code"),
                "on_screen": (image.get("windowState") or {}).get("onScreen"),
                "scope_changed": result.get("windowScopeChanged"), "image": bool(image.get("width")),
            })
        if event["kind"] == "command_end" and event["method"] == "frameStream":
            result = event.get("result") or {}
            if "cached" in result:
                self.events["encode_hit" if result["cached"] else "encode_miss"] += 1
            if result.get("servicePID"):
                self.processes.add(result["servicePID"])

    def resources(self):
        # The baseline driver does not report its service PID. Include the same child processes.
        children = subprocess.run(["pgrep", "-P", str(self.driver), "-x", "computer-use-driver"],
                                  capture_output=True, check=False)
        pids = self.processes | set(map(int, children.stdout.split()))
        report = subprocess.check_output(["ps", "-p", ",".join(map(str, pids)), "-o", "pid=,%cpu=,rss="])
        roles = {os.getpid(): "sdk", self.driver: "driver"}
        return {roles.get(int(pid), "service"): (float(cpu), int(rss))
                for pid, cpu, rss in (row.split() for row in report.splitlines())}


def target(computer, title):
    windows = computer.list_windows(app_name="BackgroundKeyboardProbe").windows
    row, = (item for item in windows if item.title == title)
    return computer.app(row.app_id), row.window_ref, native_window_identity(row)


def check_target(data):
    # The SDK adds 64 x 38 px rulers on the right and bottom. Sample the content in all variants.
    with Image.open(BytesIO(data)) as src:
        image = src.convert("RGB")
        for x in (0.1, 0.43, 0.76):
            r, g, b = image.getpixel((int(image.width * x), int(image.height * .6)))
            assert r - max(g, b) > 100, (x, image.size, (r, g, b))


def frame_info(stream):
    frame = stream.latest(timeout=3)
    ring, _, _ = frame.frame_id.rpartition(":")
    info = {"generation": hashlib.sha256(ring.encode()).hexdigest(), "identity": (frame.pid, frame.window_id)}
    if hasattr(frame, "render"):
        from computer_use.frames.output import ImageSpec

        output = frame.render(ImageSpec(format="jpeg", max_size=(250, 250)))
        check_target(output.data)
        assert output.size[0] <= 250 and output.size[1] <= 250
        info["geometry"] = output.size
    return info


def child(title):
    metrics = Metrics()
    set_diagnostic_handler(metrics.record)
    with Computer(allow_global_input=False) as computer:
        app, ref, _ = target(computer, title)
        app.read(window=ref)
        with app.watch(window=ref, fps=10) as stream:
            info = frame_info(stream)
            sys.stdout.write(json.dumps({**info, "events": metrics.events}) + "\n")
            sys.stdout.flush()
            sys.stdin.buffer.read(1)


@contextmanager
def fixture():
    with tempfile.TemporaryDirectory(prefix="cua-observe-") as name:
        folder = Path(name)
        app = build_fixture(folder)
        label = folder.name
        proc = subprocess.Popen(["open", "-gnW", app, "--args", folder, label, "--stacked-windows", "--observation"])
        try:
            read_state(folder, lambda state: state["visibleCount"] == 2)
            time.sleep(0.35)
            yield folder, label + " target"
        finally:
            (folder / "stop").touch()
            proc.wait(timeout=10)


class NoScreenshot(RuntimeError):
    """A valid observation without image pixels is not a successful screenshot."""


def read_picture(app, ref, view="image"):
    started = time.monotonic()
    result = app.read(window=ref, view=view, visual="never")
    took = (time.monotonic() - started) * 1000
    if not result.screenshot:
        raise NoScreenshot("SDK observation missing image")
    pixels = bytes(result.screenshot)
    check_target(pixels)
    return took, pixels


def timings(latencies):
    ordered = sorted(latencies)
    return {"n": len(ordered), "p50_ms": round(ordered[(len(ordered) - 1) // 2], 2),
            "p95_ms": round(ordered[math.ceil(0.95 * len(ordered)) - 1], 2)}


async def sample_agent(title, ident):
    try:
        from computer_use_agent.live.vision import FrameSampler, WindowSource
    except ModuleNotFoundError as exc:
        if exc.name != "computer_use_agent.live.vision":
            raise
        from computer_use_agent.realtime.vision import FrameSampler, WindowSource

    delivered = 0
    with Computer(allow_global_input=False) as computer:
        source = WindowSource(computer, "BackgroundKeyboardProbe", title, native_identity=ident)
        try:
            await source.pin()
            sampler = FrameSampler(source, fps=2)
            for i in range(5):
                if i:
                    await asyncio.sleep(0.51)
                frame = await sampler.sample()
                if frame is not None:
                    check_target(frame.jpeg)
                    delivered += 1
                    if hasattr(sampler, "cursor"):
                        sampler.cursor.sent(frame.key)
        finally:
            if hasattr(source, "close"):
                await source.close()
    return delivered


def compare_reads(app, ref, count, metrics, folder):
    result = {}
    took, _ = read_picture(app, ref)
    result["first_ms"] = round(took, 2)
    start = metrics.events.copy()
    times, snapshots = [], []
    failures = []
    for i in range(count + 5):
        metrics.captures.clear()
        stamp = time.monotonic()
        try:
            times.append(read_picture(app, ref)[0])
        except NoScreenshot:
            elapsed = 1000 * (time.monotonic() - stamp)
            state_file = folder / "state.json"
            if not failures:
                (folder / "diagnose").touch()
                time.sleep(0.1)
            state = json.loads(state_file.read_bytes())
            failures.append({
                "attempt": i + 1, "ms": round(elapsed, 2), "captures": metrics.captures.copy(),
                **{key: state.get(key) for key in ("onScreen", "activeSpace", "uncovered", "displayAsleep")},
                "fixture_alive": time.time() - state_file.stat().st_mtime < 1,
                "visible_count": state["visibleCount"], "identity_current": state["windowIDs"][0] == metrics.primary,
            })
            if not failures[-1]["fixture_alive"]:
                break
            continue
        if len(times) % 10 == 0 or len(times) == count:
            snapshots.append(metrics.resources())
        if len(times) >= count:
            break
    result["failures"] = failures
    result["warm"] = timings(times) if times else {"n": 0}
    if not snapshots:
        snapshots.append(metrics.resources())
    result["warm_events"] = metrics.events - start
    result["resources"] = {}
    for role in snapshots[-1]:
        values = [sample[role] for sample in snapshots if role in sample]
        result["resources"][role] = {
            "n": len(values), "mean_cpu": round(sum(cpu for cpu, _ in values) / len(values), 2),
            "peak_rss_kib": max(rss for _, rss in values),
        }
    return result


def compare_processes(app, ref, ident, title):
    # Start the peer first and stop it before asking this subscriber for another frame.
    with subprocess.Popen([sys.executable, __file__, "--child", title],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as peer:
        try:
            if not select.select([peer.stdout], [], [], 20)[0]:
                raise TimeoutError("peer did not return a frame")
            line = peer.stdout.readline()
            if not line:
                raise RuntimeError("peer failed to open window stream")
            first = json.loads(line)
            with app.watch(window=ref, fps=10) as stream:
                second = frame_info(stream)
                assert second["identity"] == ident == tuple(first["identity"])
                shared = first["generation"] == second["generation"]
                peer.stdin.close()
                assert peer.wait(timeout=15) == 0
                assert frame_info(stream)["identity"] == ident
                return {"shared": shared, "peer_events": first["events"], "surviving_reader": True}
        finally:
            peer.stdin.close()


def check_clicks(folder, app, ref):
    latencies = []
    for count in range(1, 5):
        # Ask AppKit for the actual button centre, accounting for the flipped text view.
        state = read_state(folder, lambda s, i=count: s["hits"] == i - 1)
        point = tuple(map(round, state["button"]))
        app.click(window=ref, at=point, observe=False)
        started = time.monotonic()
        result = app.read(window=ref, view="image", visual="never")
        latencies.append((time.monotonic() - started) * 1000)
        state = read_state(folder, lambda s, i=count: s["hits"] >= i)
        assert state["hits"] == count
        with Image.open(BytesIO(bytes(result.screenshot))) as src:
            r, g, _ = src.convert("RGB").getpixel((60, 100))
            assert (g - r if count % 2 else r - g) > 100, (count, r, g)
    return timings(latencies)


def check_static(stream, result):
    # Sharing controls animate on startup. Measure idle confirmation only on genuinely identical pixels.
    redraws = result["startup_redraws"] = []
    for _ in range(6):
        time.sleep(0.5)
        first = stream.latest()
        anchor = stream.checkpoint()
        same = stream.latest(confirmed_after=anchor, timeout=0.5)
        assert same.confirmed_monotonic is not None and same.confirmed_monotonic * 1e9 >= anchor
        if first.pixels == same.pixels:
            assert first.frame_id == same.frame_id and not same.changed and not same.dirty
            result["static_confirmation"] = True
            return same
        assert first.frame_id != same.frame_id and same.changed
        size = first.width, first.height
        with Image.frombytes("RGBA", size, first.pixels) as a, Image.frombytes("RGBA", size, same.pixels) as b:
            box = ImageChops.difference(a, b).getbbox(alpha_only=False)
            redraws.append(box)
            assert box and box[3] <= first.height // 4, "editor pixels changed during idle test"
    raise AssertionError("fixture never became static")


def check_metadata(app, ref, ident, result):
    """Compare delivered PNGs and their selected layer against the independent ring."""
    from computer_use import ImageSpec

    def read(view):
        observation = app.read(window=ref, view=view, visual="never")
        facts = observation.screenshot_metadata
        with Image.open(BytesIO(observation.screenshot)) as output:
            assert facts.output_size == output.size
        with Image.open(BytesIO(observation.source_screenshot)) as source:
            assert facts.source_size == source.size
        check_target(observation.screenshot)
        if facts.source == "composite":
            assert facts.frame_id is facts.window_id is facts.confirmed_at is None
            result["composites"] += 1
        target_facts, = (part for part in facts.components or (facts,) if (part.pid, part.window_id) == ident)
        assert target_facts.started_at <= target_facts.completed_at
        return target_facts

    result.update(composites=0, live=0, native=0, same_version=0)
    assert app.read(window=ref, view="tree").screenshot_metadata is None
    cold = read("image")
    assert cold.source == "native" and cold.frame_id is cold.captured_at is cold.confirmed_at is None
    spec = ImageSpec(format="jpeg", max_size=(250, 250))
    with app.watch(window=ref, fps=20, require_exact=True) as stream:
        first = stream.latest(timeout=3)
        previous = None
        for view in ("image", "both") * 3:
            mark = stream.checkpoint()
            part = read(view)
            if part.source == "native":
                assert part.confirmed_monotonic_ns is None
                result["native"] += 1
                continue
            assert part.source == "stream" and part.confirmed_monotonic_ns >= mark
            assert part.frame_id.rpartition(":")[0] == first.frame_id.rpartition(":")[0]
            latest = stream.latest()
            if latest.frame_id == part.frame_id:
                assert part.captured_monotonic_ns == latest.captured_monotonic_ns
                assert part.captured_at == latest.captured_at
                assert part.confirmed_monotonic_ns <= latest.confirmed_monotonic_ns
            if previous and previous.frame_id == part.frame_id:
                assert part.confirmed_monotonic_ns > previous.confirmed_monotonic_ns
                result["same_version"] += 1
            previous = part
            result["live"] += 1
        assert result["live"] > 0
        still = check_static(stream, result).render(spec)
        anchor = stream.checkpoint()
        again = stream.latest(confirmed_after=anchor, timeout=0.6).render(spec)
        assert again.metadata.confirmed_monotonic_ns >= anchor
        assert still.data is again.data and still.metadata.captured_at == again.metadata.captured_at


def check_geometry(folder, app, ref, ident, result):
    from computer_use.errors import ComputerUseError
    from computer_use.frames import ImageSpec

    def change(instruction):
        previous = read_state(folder, lambda s: True)["revision"]
        (folder / "change").write_text(instruction)
        return read_state(folder, lambda s: s["revision"] > previous)

    def current(stream, match):
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            frame = stream.latest(timeout=2)
            assert (frame.pid, frame.window_id) == ident
            if match(frame):
                check_target(frame.render(ImageSpec()).data)
                return frame
            time.sleep(.025)
        raise AssertionError("geometry not refreshed")

    if read_state(folder, lambda s: True)["editing"]:
        (folder / "change").write_text("settle")
        read_state(folder, lambda s: not s["editing"])
    with app.watch(window=ref, fps=20) as stream:
        current(stream, lambda f: True)
        same = check_static(stream, result)
        change("rename")
        moved = change("move")["rects"][0]
        current(stream, lambda f: f.origin == tuple(moved[:2]))
        resized = change("resize")["rects"][0]
        current(stream, lambda f: abs(f.width / f.scale[0] - resized[2]) < 1 and f.origin == tuple(resized[:2]))
        result["renamed_moved_resized"] = True
        for _ in range(6):
            change("paint")
        last = stream.latest(timeout=2, confirmed_after=stream.checkpoint())
        assert last.frame_id != same.frame_id
        check_target(last.render(ImageSpec()).data)
        result["burst"] = True
        assert change("replace")["windowIDs"][0] != ident[1]
        time.sleep(.25)
        try:
            stream.latest(timeout=.3, confirmed_after=stream.checkpoint())
        except ComputerUseError as error:
            assert error.code in ("stale_target", "observation_unavailable")
            result["replacement_rejected"] = True
        else:
            raise AssertionError("closed subscription returned pixels")


def verify(options):
    metrics = Metrics()
    result = {"sdk": computer_use.__file__, "mode": os.environ.get("COMPUTER_USE_MACOS_DRIVER", "app")}
    with fixture() as (folder, title):
        set_diagnostic_handler(metrics.record)
        try:
            with Computer(allow_global_input=False) as computer:
                app, ref, ident = target(computer, title)
                metrics.primary = ident[1]
                if options.only_metadata:
                    check_metadata(app, ref, ident, result)
                    return
                if options.only_geometry:
                    check_geometry(folder, app, ref, ident, result)
                    return
                result.update(compare_reads(app, ref, options.samples, metrics, folder))
                result["driver"] = metrics.path
                save = Image.Image.save

                def record_save(image, fp, format=None, **kwargs):
                    if format and format.lower() == "jpeg":
                        metrics.events["pil_jpeg"] += 1
                    return save(image, fp, format, **kwargs)

                start = metrics.events.copy()
                with patch.object(Image.Image, "save", record_save):
                    result["agent_deliveries"] = asyncio.run(sample_agent(title, ident))
                result["agent_events"] = metrics.events - start
                _, initial = read_picture(app, ref, view="both")
                app.type_text("OBSERVE", window=ref)
                since = time.monotonic()
                _, changed = read_picture(app, ref)
                result["post_write_ms"] = round(1000 * (time.monotonic() - since), 2)
                state = read_state(folder, lambda s: "OBSERVE" in s["models"]["target"]["text"])
                assert state["models"]["target"]["text"].count("OBSERVE") == 1
                assert "OBSERVE" not in state["models"]["sibling"]["text"]
                with Image.open(BytesIO(initial)) as before, Image.open(BytesIO(changed)) as after:
                    assert before.convert("RGB").tobytes() != after.convert("RGB").tobytes()
                result["write"] = "confirmed"
                result["clicks"] = check_clicks(folder, app, ref)
            # A separate session prevents a failed baseline watch from disturbing later actions.
            with Computer(allow_global_input=False) as computer:
                app, ref, ident = target(computer, title)
                app.read(window=ref, view="tree")
                try:
                    result.update(compare_processes(app, ref, ident, title))
                except Exception as exc:
                    result["process_failure"] = type(exc).__name__
                    if not options.baseline:
                        raise
                if options.geometry:
                    check_geometry(folder, app, ref, ident, result)
                result["events"] = metrics.events
        finally:
            set_diagnostic_handler(None)
            sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
    assert result["warm"]["n"] == options.samples and not result["failures"]
    if not options.baseline:
        assert result["shared"] and result["agent_deliveries"] == 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--child")
    parser.add_argument("--samples", type=int, default=100)
    parser.add_argument("--only-geometry", action="store_true")
    parser.add_argument("--only-metadata", action="store_true")
    parser.add_argument("--geometry", action="store_true")
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    with display_read_results(lambda _: None):
        if args.child:
            child(args.child)
        else:
            verify(args)
