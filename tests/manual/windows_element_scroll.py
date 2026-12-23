# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Verify an addressed row scrolls its own nested WPF list and cannot scroll it after removal."""
import argparse
import asyncio
import json
import os
import re
import struct
import subprocess
import time
import uuid
from pathlib import Path

from computer_use import Computer
from computer_use.errors import ComputerUseError
from intent_execution_workflow import published_window, read_state


def interrupt_wheel(computer, output, deadline_ms, cancel):
    # Exercise the native deadline/cancellation channel, while allowing the parent transport
    # to collect the real terminal receipt and the independent GUI to record its eventual effects.
    connection = computer._controller.port.connection
    write = connection._write

    def send(frame):
        if frame.get("params", {}).get("command", {}).get("kind") == "global_input":
            if deadline_ms:
                frame = {**frame, "timeoutMs": deadline_ms}
            if cancel:
                pending = connection._pending
                loop = asyncio.get_running_loop()

                def cancel_after_move():
                    if connection._pending is pending:
                        if (output / "cursor-at-target").exists():
                            connection._cancel_pending(pending)
                        else:
                            loop.call_later(.005, cancel_after_move)

                loop.call_soon(cancel_after_move)
        write(frame)

    connection._write = send


def run(output, wheel_only=False, start_on_target=False, start_outside=False, route="element", busy_ms=0,
        deadline_ms=0, cancel=False):
    output.mkdir(parents=True)
    framework = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319"
    program = output / "WindowsElementScrollProbe.exe"
    source = Path(__file__).with_name("fixtures") / f"{program.stem}.cs"
    libraries = ["System.Xaml", "System.Web.Extensions", "WPF/WindowsBase", "WPF/PresentationCore",
                 "WPF/PresentationFramework", "WPF/UIAutomationTypes"]
    subprocess.run([framework / "csc.exe", "/nologo", "/target:winexe", f"/out:{program}",
                    *(f"/reference:{framework / (name + '.dll')}" for name in libraries), source], check=True)
    title = "Nested scroll " + uuid.uuid4().hex
    process = subprocess.Popen([program, output, title])
    evidence = {"route": route}
    try:
        evidence["initial"] = read_state(output, lambda state: state["inner"] == state["outer"] == 0)
        with Computer() as computer:
            if not wheel_only or route != "computer":
                app = computer.app(program.stem)
                view = str(app.read().text)
                evidence["view"] = view
                assert title in view
            if wheel_only:
                if route == "element":
                    button_id, = re.findall(r"^[ \t]*(\d+) [^\n]*? Wheel-only surface(?:,|$)", view, re.MULTILINE)
                    button = app.element(int(button_id))
                elif route == "app":
                    ref = published_window(view, title)
                    image = app.read(window=ref, view="image")
                    width, height = struct.unpack(">II", image.screenshot[16:24])
                    pixel = (width // 2, height - round(height * .08))
                    evidence["image_point"] = pixel
                    point = app.point(pixel, window=ref)
                if start_on_target:
                    (output / "start-on-target").touch()
                if start_outside:
                    (output / "start-outside").touch()
                if route == "computer":
                    (output / "global-wheel").touch()
                (output / "focus-wheel").touch()
                initial_hover = "startOutside" if start_outside else "over" if start_on_target else "startOverList"
                evidence["before_wheel"] = read_state(output, lambda state: state["wheelFocused"] and state[initial_hover])
                if busy_ms:
                    (output / "busy-ms.txt").write_text(str(busy_ms))
                    (output / "busy-ms.txt").rename(output / "busy-ms")
                    deadline = time.monotonic() + 5
                    while not (output / "gui-blocked").exists():
                        if time.monotonic() >= deadline:
                            raise AssertionError("probe dispatcher did not begin the delayed turn")
                        time.sleep(.005)
                evidence["call_start_qpc_ns"] = time.perf_counter_ns()
                if route == "computer":
                    before = evidence["before_wheel"]
                    if deadline_ms or cancel:
                        interrupt_wheel(computer, output, deadline_ms, cancel)
                    try:
                        result = computer.scroll("down", at=(before["targetX"], before["targetY"]))
                    except ComputerUseError as exc:
                        if not (deadline_ms or cancel):
                            raise
                        evidence.update(code=exc.code, effect=exc.effect, impact=exc.impact, detail=exc.detail,
                                        call_end_qpc_ns=time.perf_counter_ns())
                        actual = read_state(output, lambda state: state["over"] and
                                            any(e["kind"] == "released" for e in state["events"]))
                        evidence["after_recovery"] = actual
                        assert actual["rawWheel"] == actual["wheelMessages"] == actual["auxiliaryWheels"] == 0, actual
                        assert actual["inner"] == actual["outer"] == 0, actual
                        assert (output / "cursor-at-target").exists()
                        assert exc.code == ("cancelled" if cancel else "deadline_exceeded"), exc
                        attempt, = exc.impact["attempts"]
                        assert attempt["dispatch"] == "notDispatched" and attempt["preparation"] == ("pointerPosition",), attempt
                        return
                    assert not (deadline_ms or cancel), "a wheel was submitted after the intended deadline/cancellation"
                else:
                    try:
                        result = (app.scroll("down", at=point, window=ref) if route == "app"
                                  else button.scroll("down"))
                    except ComputerUseError as exc:
                        assert not start_on_target and (exc.code, exc.effect) == ("input_unavailable", "none"), exc
                        evidence["rejection"] = {"code": exc.code, "effect": exc.effect, "detail": exc.detail}
                        (output / "settle").touch()
                        actual = read_state(output, lambda state: state["settled"])
                        assert actual["rawWheel"] == actual["windowWheel"] == actual["auxiliaryWheels"] == 0, actual
                        assert actual["inner"] == actual["outer"] == actual["wheelMessages"] == 0, actual
                        assert actual[initial_hover], actual
                        return
                    assert start_on_target, "WPF forwards a wheel to the hovered control without a usable pattern"
                    assert result.impact["attempts"][-1]["actual"]["desktop_changes"]["global_input"] == "no"
                evidence["call_end_qpc_ns"] = time.perf_counter_ns()
                evidence["status"] = result.status
                evidence["detail"] = result.detail
                evidence["impact"] = result.impact
                actual = read_state(output, lambda state: state["rawWheel"] and (state["wheelMessages"] or state["auxiliaryWheels"]))
                assert actual["rawWheel"] == actual["windowWheel"] == actual["wheelMessages"] == 1, actual
                assert actual["wheelDelta"] == -360, actual
                assert actual["inner"] == actual["outer"] == actual["auxiliaryWheels"] == 0, actual
                if start_outside:
                    events = actual["events"][len(evidence["before_wheel"]["events"]):]
                    order = [(event["receiver"], event["kind"]) for event in events]
                    assert order.index(("button", "wpfEnter")) < order.index(("original", "WM_MOUSEWHEEL")), order
                return
            row_ids = re.findall(r"^[ \t]*(\d+) [^\n]*? Original scroll row(?:,|$)", view, re.MULTILINE)
            assert row_ids, view
            row = app.element(int(row_ids[0]))
            result = row.scroll("down", pages=1)
            evidence["status"] = result.status
            scrolled = read_state(output, lambda state: state["inner"] > 0)
            evidence["scrolled"] = scrolled
            assert scrolled["outer"] == 0
            (output / "remove").touch()
            removed = read_state(output, lambda state: state["removed"])
            try:
                row.scroll("down")
            except ComputerUseError as exc:
                assert exc.effect == "none", exc
                evidence["after_removal"] = exc.code
            else:
                raise AssertionError("an already removed row accepted a second scroll")
            (output / "settle").touch()
            after = read_state(output, lambda state: state["settled"])
            assert after["innerChanges"] == removed["innerChanges"] and after["outer"] == 0, after
    finally:
        if (output / "state.json").exists():
            evidence["actual"] = read_state(output, lambda _: True)
        (output / "result.json").write_text(json.dumps(evidence, indent=2, ensure_ascii=False, default=dict), encoding="utf-8")
        (output / "stop").touch()
        try:
            process.wait(5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--wheel-only", action="store_true")
    parser.add_argument("--route", choices=["element", "app", "computer"], default="element")
    parser.add_argument("--busy-ms", type=int, default=0, help="Keep the fixture dispatcher busy after a real cursor move")
    interrupt = parser.add_mutually_exclusive_group()
    interrupt.add_argument("--native-deadline-ms", type=int, default=0)
    interrupt.add_argument("--cancel-after-move", action="store_true")
    start = parser.add_mutually_exclusive_group()
    start.add_argument("--start-on-target", action="store_true")
    start.add_argument("--start-outside", action="store_true")
    args = parser.parse_args()
    if args.route != "element" and not args.wheel_only:
        parser.error("--route app/computer requires --wheel-only")
    if args.busy_ms and (args.route != "computer" or args.start_on_target or not 1 <= args.busy_ms <= 3000):
        parser.error("--busy-ms 1..3000 applies to --route computer with a pointer move")
    if (args.native_deadline_ms or args.cancel_after_move) and (
        not args.start_outside or not 0 <= args.native_deadline_ms < args.busy_ms
    ):
        parser.error("interruption requires --start-outside, and a --busy-ms longer than the native deadline")
    run(args.output.resolve(), args.wheel_only, args.start_on_target, args.start_outside, args.route,
        args.busy_ms, args.native_deadline_ms, args.cancel_after_move)
