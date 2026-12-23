# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Use the public SDK to exercise retained table and list/form click chains on Linux.

Run from the checkout with uv run python tests/manual/linux_click_recovery.py --output PATH.
Each run creates its own Xvfb/Openbox desktop and D-Bus session. Debian dependencies include xvfb,
xauth, openbox, dbus-x11, python3-gi, gir1.2-gtk-3.0 and the normal Linux driver dependencies.
Use --cases batch to exercise the SDK and installed MCP server together. This case needs the MCP extra.
"""

import argparse
import asyncio
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROVIDER = ROOT / "tests/manual/fixtures/linux_withdrawing_action.py"
DEFAULT_CASES = ("table", "withdrawn", "delayed", "point")


@contextmanager
def child(command, folder):
    process = subprocess.Popen(command, cwd=folder, stdout=subprocess.DEVNULL)
    try:
        yield process
    finally:
        process.terminate()
        try:
            process.wait(timeout=4)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def wait_for(read, condition, timeout=6):
    end = time.monotonic() + timeout
    while True:
        value = read()
        if condition(value):
            return value
        if time.monotonic() >= end:
            raise AssertionError(f"Receiver condition not reached. Last observation {value!r}")
        time.sleep(0.025)


def row_chain(folder, python, case):
    from computer_use import ComputerUseError
    from computer_use.client.factory import native_computer
    from computer_use.native.connection import Connection
    from computer_use.native.contracts import HostPolicy
    from computer_use.native.transport import ConnectionPort

    report = {"steps": [], "offers": []}
    phase = "row"

    class TracedConnection(Connection):
        async def request(self, method, params, *args, **kwargs):
            command = params.get("command", {})
            if method == "execute" and case == "withdrawn" and phase == "row" and command["kind"] == "native_action":
                (folder / "withdrawn").touch()
            start = time.monotonic_ns()
            result = await super().request(method, params, *args, **kwargs)
            native_reply = time.monotonic_ns()
            if method == "execute" and case == "delayed" and phase == "row" and command["kind"] == "native_action":
                # ATK can accept the request before GTK runs its callback. Hold that same
                # unmodified reply until the independent receiver confirms the delayed effect.
                await asyncio.to_thread(wait_for, receiver, lambda rows: count(rows, "form_opened") == 1)
            end = time.monotonic_ns()
            if method == "inspect" and isinstance(result, dict) and result.get("kind") == "inputContext":
                report["offers"].append(
                    {
                        "phase": phase,
                        "ready": [
                            p["unit"] for p in result["primitives"] if p.get("click", {}).get("admission") == "ready"
                        ],
                    }
                )
            if method == "execute":
                report["steps"].append(
                    {
                        "phase": phase,
                        "startNs": start,
                        "nativeReplyNs": native_reply,
                        "deliveredNs": end,
                        "operation": params["operation"],
                        "unit": command["kind"],
                        "target": command["target"],
                        "dispatch": result["dispatch"],
                        "retry": result["retryReason"],
                    }
                )
            return result

    def receiver():
        return [json.loads(line) for line in (folder / "events.jsonl").read_text().splitlines()]

    def count(rows, event):
        return sum(r["event"] == event for r in rows)

    with ExitStack() as stack:
        stack.enter_context(child([python, str(PROVIDER), case], folder))
        wait_for(lambda: (folder / "ready").is_file(), bool)
        connection = TracedConnection(lambda: None, driver={"command": python, "args": ["-m", "computer_use_linux"]})
        computer = native_computer(ConnectionPort(connection, HostPolicy(allow_global_input=True)))
        stack.callback(computer.close)
        app = next(app for app in computer.list_apps() if app["display_name"] == PROVIDER.name)
        instance = computer.app(app["id"])

        def window_ref(title):
            text = str(instance.read().text)
            (folder / ("windows-" + phase + ".txt")).write_text(text)
            section = None
            for line in text.splitlines():
                match = re.match(r"^Window (\d+)(?:[:,]|$)", line)
                if match:
                    section = int(match.group(1))
                if section is not None and title in line and (match or re.match(r"^\d+ window ", line)):
                    return section
            return None

        ref = wait_for(lambda: window_ref("Original click command"), lambda value: value is not None)
        instance.read(window=ref, view="tree")
        if case == "point":
            view = instance.read(window=ref, view="image")
            screenshot_size = struct.unpack(">II", view.screenshot[16:24])
            location = json.loads((folder / "ready").read_text())
            point = tuple(
                v * image / client
                for v, image, client in zip(location["childPoint"], screenshot_size, location["clientSize"])
            )
            target = instance.point(point, window=ref)
            report["point"] = {"point": point, "size": screenshot_size}
            report["clickStatus"] = instance.click(at=target, force_pointer=True).status
            rows = wait_for(receiver, lambda events: count(events, "child_action") == 1)
            assert [(r["event"], r["receiver"]) for r in rows] == [
                ("down", "Independent item"),
                ("up", "Independent item"),
                ("child_action", "Independent item"),
            ], rows
        else:
            row = instance.element("Original target", window=ref)
            try:
                report["clickStatus"] = row.click().status
            except ComputerUseError as error:
                if case != "delayed":
                    raise
                report["clickError"] = {"code": error.code, "effect": error.effect, "detail": error.detail}
            wait_for(receiver, lambda events: count(events, "form_opened") == 1)
            phase = "form"
            form = wait_for(lambda: window_ref("Scheduled form for Original target"), lambda value: value is not None)
            instance.read(window=form, view="tree")
            report["formStatus"] = instance.element("Mark reviewed", window=form).click().status
            wait_for(receiver, lambda events: count(events, "form_action") == 1)
            steps = [s for s in report["steps"] if s["phase"] == "row"]
            if case == "withdrawn":
                assert report["clickStatus"] == "dispatched"
                assert [(s["unit"], s["dispatch"]) for s in steps] == [
                    ("native_action", "notDispatched"),
                    ("pointer_sequence", "dispatched"),
                ], steps
                assert steps[0]["operation"] == steps[1]["operation"] and steps[0]["target"] == steps[1]["target"]
            else:
                assert len(steps) == 1 and steps[0]["unit"] == "native_action", steps
                assert steps[0]["dispatch"] in ("unknown", "dispatched"), steps
        time.sleep(0.3)  # Beyond this fixture's deferred opening delay.
        rows = report["receiverEvents"] = receiver()
        counts = {
            event: count(rows, event)
            for event in (
                "row_selected",
                "form_opened",
                "form_action",
                "child_action",
                "neighbour_action",
                "action_entered",
                "down",
                "up",
            )
        }
        if case == "point":
            assert list(counts.values()) == [0, 0, 0, 1, 0, 0, 1, 1], counts
        else:
            assert [
                counts[k] for k in ("row_selected", "form_opened", "form_action", "child_action", "neighbour_action")
            ] == [1, 1, 1, 0, 0], counts
            assert (counts["action_entered"], counts["down"], counts["up"]) == (
                (1, 0, 0) if case == "delayed" else (0, 1, 1)
            )
            assert next(r for r in rows if r["event"] == "form_action")["formIndex"] == 0
        if case == "delayed":
            entered = next(r["timeNs"] for r in rows if r["event"] == "action_entered")
            returned = next(r["timeNs"] for r in rows if r["event"] == "action_returned")
            opened = next(r["timeNs"] for r in rows if r["event"] == "form_opened")
            assert returned - entered >= 600_000_000 and entered < returned <= opened <= steps[0]["deliveredNs"]
        report["counts"] = counts
    return report


def inside_desktop(directory, cases):
    python = os.environ.get("LINUX_SYSTEM_PYTHON", "/usr/bin/python3")
    results = {}
    with child(["openbox"], directory):
        for case in cases:
            folder = directory / case
            folder.mkdir()
            if case == "table":
                from linux_retained_table import retained_tables

                results[case] = retained_tables(folder, python)
            elif case == "batch":
                from linux_batch import run_batch

                with child([python, str(PROVIDER.with_name("linux_batch_form.py"))], folder):
                    wait_for((folder / "ready").exists, bool)
                    results[case] = run_batch(folder)
            else:
                results[case] = row_chain(folder, python, case)
            (directory / "result.json").write_text(json.dumps(results, indent=2, default=dict) + "\n")
    sys.stdout.write(f"Linux public SDK cases passed: {', '.join(cases)}\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--cases", nargs="+", choices=(*DEFAULT_CASES, "batch"), default=DEFAULT_CASES)
    parser.add_argument("--inside", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.inside is not None:
        inside_desktop(args.inside, args.cases)
        return
    if sys.platform != "linux" or any(shutil.which(n) is None for n in ("dbus-run-session", "xvfb-run", "openbox")):
        raise SystemExit("Requires Linux with dbus-run-session, xvfb-run and openbox.")
    with tempfile.TemporaryDirectory(prefix="linux-click-recovery-") as temp:
        directory = Path(temp) if args.output is None else args.output.resolve()
        if args.output is not None:
            directory.mkdir(parents=True, exist_ok=False)
        runtime = Path(temp) / "runtime"
        runtime.mkdir(mode=0o700)
        env = dict(os.environ)
        for key in ("WAYLAND_DISPLAY", "AT_SPI_BUS_ADDRESS", "DBUS_SESSION_BUS_ADDRESS"):
            env.pop(key, None)
        env.update(
            XDG_RUNTIME_DIR=str(runtime),
            XDG_SESSION_TYPE="x11",
            GDK_BACKEND="x11",
            NO_AT_BRIDGE="0",
            GTK_MODULES="gail:atk-bridge",
            PYTHONPATH=os.pathsep.join(filter(None, (str(ROOT / "os_adapter/linux/src"), env.get("PYTHONPATH")))),
        )
        subprocess.run(
            [
                "dbus-run-session",
                "--",
                "xvfb-run",
                "-a",
                sys.executable,
                str(Path(__file__).resolve()),
                "--inside",
                str(directory),
                "--cases",
                *args.cases,
            ],
            check=True,
            env=env,
        )


if __name__ == "__main__":
    main()
