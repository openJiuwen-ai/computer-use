# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise foreground recovery through the public SDK using two disposable, overlapping applications."""

import argparse
import io
import json
import subprocess
import time
import warnings
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from background_keyboard_workflow import build_fixture
from computer_use import Computer, ComputerUseError
from intent_execution_workflow import read_state
from PIL import Image


def command(path, value):
    pending = path / "command.new"
    pending.write_text(value)
    pending.replace(path / "command")


@contextmanager
def agent_preview(root):
    source = Path(__file__).resolve().parents[2] / "computer_use_agent/cli/AgentPreview.swift"
    binary = root / "WindowClickPreviewTest"
    subprocess.run(["swiftc", source, "-o", binary], check=True)
    proc = subprocess.Popen([binary], stdin=subprocess.PIPE)
    try:
        yield proc.pid
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait(timeout=4)


def run(root):
    root = root.resolve()
    root.mkdir(parents=True)
    target, cover = root / "target", root / "cover"
    target.mkdir()
    cover.mkdir()
    bundle = build_fixture(root, "GlobalWindowClickProbe", f"local.window-click.p{uuid4().hex}", ui_element=False)
    binary = bundle / "Contents/MacOS" / bundle.stem
    original = int(subprocess.check_output([binary, "--front"]))
    pids = set()
    results = []
    checks = {}
    try:
        for path, names in ((target, ["target", "sibling"]), (cover, ["cover"])):
            subprocess.run(["open", "-gn", bundle, "--args", path, *names], check=True)
            pids.add(read_state(path, lambda s: bool(s["windows"]))["pid"])
        with Computer() as computer:
            row = next(w for w in computer.list_windows(app_name=bundle.stem).windows if w.title == "target")
            app = computer.app(row.app_id)
            obs = app.read(view="image", window=row.window_ref)
            with Image.open(io.BytesIO(obs.screenshot)) as image:
                point = app.point((image.width // 2, image.height // 2), window=row.window_ref)
            for count, (path, arrangement, window, locator) in enumerate((
                (cover, "front", "cover", point), (target, "front", "sibling", point),
                (target, "front", "target", app.element("Count click", window=row.window_ref)),
                (target, "beside", "sibling", point),
            ), 1):
                command(path, f"{arrangement} {window}")
                subprocess.run([binary, "--restore", str(read_state(path, lambda _: True)["pid"])], check=True)
                read_state(path, lambda s, window=window: s["front"] == s["pid"] and s["windows"][window]["key"])
                if count == 1:
                    with Computer(allow_global_input=False) as restricted:
                        blocked_row = next(w for w in restricted.list_windows(app_name=bundle.stem).windows if w.title == "target")
                        background = restricted.app(blocked_row.app_id)
                        with warnings.catch_warnings(record=True) as observed:
                            warnings.simplefilter("always")
                            background.read(view="image", window=blocked_row.window_ref, allow_foreground=True)
                        assert any(issubclass(item.category, FutureWarning) for item in observed)
                        cover_pid = read_state(cover, lambda _: True)["pid"]
                        checks["foregroundAfterBackgroundRead"] = int(subprocess.check_output([binary, "--front"]))
                        assert checks["foregroundAfterBackgroundRead"] == cover_pid
                        try:
                            restricted.click(target=background.point((15, 18), window=blocked_row.window_ref))
                        except ComputerUseError as error:
                            assert error.code == "permission_required", error
                            checks["disabledGlobalClick"] = error.code
                        else:
                            raise AssertionError("a disabled global click was dispatched")
                        checks["foregroundAfterDisabledClick"] = int(subprocess.check_output([binary, "--front"]))
                        assert checks["foregroundAfterDisabledClick"] == cover_pid
                started = time.monotonic()
                receipt = computer.click(target=locator)
                elapsed = time.monotonic() - started
                state = read_state(target, lambda s, count=count: s["windows"]["target"]["actions"] == count)
                clicked = state["windows"]["target"]
                assert clicked["downs"] == clicked["ups"] == clicked["actions"] == count, clicked
                assert state["front"] == state["pid"] and not state["windows"]["sibling"]["downs"], state
                assert read_state(cover, lambda _: True)["windows"]["cover"]["downs"] == 0
                results.append({"before": f"{arrangement} {window}", "seconds": round(elapsed, 3),
                                "status": receipt.status, **clicked})

            with agent_preview(root) as pid:
                subprocess.run([binary, "--restore", str(pid)], check=True)
                command(target, f"under {pid}")
                placed = read_state(target, lambda s: s["previewWindow"] > 0 and s["previewCenterHit"] == s["previewWindow"])
                # Use the original saved point after the window translates under the actual SDK preview.
                started = time.monotonic()
                computer.click(target=point)
                elapsed = time.monotonic() - started
                hit = read_state(target, lambda s: s["windows"]["target"]["actions"] == 5)
                results.append({"before": "preview", "seconds": round(elapsed, 3), **hit["windows"]["target"]})
                # Raising the document leaves the normal-level preview behind it.
                restored = read_state(target, lambda s: s["previewCenterHit"] == s["windows"]["target"]["id"])
                checks["previewWindow"] = placed["previewWindow"]
                checks["screenReceiverAfterTargetedClick"] = restored["previewCenterHit"]
                computer.click(at=tuple(placed["windows"]["target"]["screenCenter"]))
                read_state(target, lambda s: s["windows"]["target"]["actions"] == 6)

            command(target, "home target")
            read_state(target, lambda s: s["windows"]["target"]["screenCenter"] == results[0]["screenCenter"])
            command(cover, "float cover")
            subprocess.run([binary, "--restore", str(read_state(cover, lambda _: True)["pid"])], check=True)
            read_state(cover, lambda s: s["front"] == s["pid"] and s["windows"]["cover"]["key"])
            try:
                computer.click(target=point)
            except ComputerUseError as error:
                assert error.code == "input_unavailable", error
                checks["permanentFloatingCover"] = error.code
            else:
                raise AssertionError("a permanent foreign floating window received the targeted click")
            command(target, "close target")
            read_state(target, lambda s: not s["windows"]["target"]["visible"])
            try:
                computer.click(target=point)
            except ComputerUseError as error:
                checks["closedWindow"] = error.code
            else:
                raise AssertionError("an unavailable window received a new click")
            checks["coverDowns"] = read_state(cover, lambda _: True)["windows"]["cover"]["downs"]
            assert checks["coverDowns"] == 0
            read_state(target, lambda s: s["windows"]["target"]["actions"] == 6)
        (root / "result.json").write_text(json.dumps({"clicks": results, "checks": checks}, ensure_ascii=False, indent=2))
    finally:
        if int(subprocess.check_output([binary, "--front"])) in pids and original > 0:
            subprocess.run([binary, "--restore", str(original)], check=True)
        for path in (cover, target):
            command(path, "stop")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    run(parser.parse_args().directory)
