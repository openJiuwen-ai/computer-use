# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Run two public SDK task chains against real background receivers and an owned foreground editor."""

import argparse
import asyncio
import io
import json
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from background_keyboard_workflow import build_fixture
from computer_use import Computer, ComputerUseError
from computer_use.diagnostics import set_diagnostic_handler
from intent_execution_workflow import read_state
from PIL import Image


@contextmanager
def launch(bundle, directory, *args):
    directory.mkdir()
    process = subprocess.Popen(["open", "-gnW", str(bundle), "--args", str(directory), *args])
    try:
        read_state(directory, lambda _: True)
        yield
    finally:
        (directory / "stop").touch()
        process.wait(timeout=10)


def outcome(call):
    started = time.monotonic()
    result = call()
    return {
        "status": result.status,
        "elapsedMs": round((time.monotonic() - started) * 1000, 2),
        "impact": json.loads(json.dumps(result.impact, default=dict)),
    }


def retained_cell(computer, bundle, path, case, report):
    title = "Retained workbook"
    with launch(bundle, path, title, "--observe-foreground", "--retained-cell"):
        app = computer.app("local.computer-use.retained-workbooks")
        windows = computer.list_windows(app_name=bundle.stem).windows
        (target,) = (w for w in windows if w.title == title + " target")
        ref = target.window_ref
        app.read(window=ref)
        field = app.element("B2", window=ref)
        (path / "match-titles").touch()
        before = read_state(path, lambda state: state["sameTitles"])
        report["before"] = before
        identical = [w for w in computer.list_windows(app_name=bundle.stem).windows if w.title == title]
        assert len(identical) == 2 and ref in {w.window_ref for w in identical}
        report["sameTitleRefs"] = [w.window_ref for w in identical]
        if case == "removed":
            (path / "remove-original").touch()
            read_state(path, lambda state: state["originalClosed"])
            try:
                field.click()
            except ComputerUseError as error:
                report["rejection"] = {"code": error.code, "effect": error.effect}
                assert (error.code, error.effect) == ("stale_target", "none")
            else:
                raise AssertionError("Removed workbook accepted a retained click")
        else:
            # Only the first catalogue response is fault-injected. All object checks and input are real.
            directory = computer._controller.reader.directory
            scoped_surfaces = directory.scoped_surfaces
            root = field._snapshot["binding"].root_window
            dropped = []
            report["omitted"] = dropped

            async def omit_once(*args, **kwargs):
                facts = await scoped_surfaces(*args, **kwargs)
                if not dropped and any(item["window"] == root for item in facts["surfaces"]):
                    dropped.append(root)
                    return dict(
                        facts,
                        surfaces=[item for item in facts["surfaces"] if item["window"] != root],
                        rootDiscoveryComplete=False,
                        stopReasons=["Transient missing window"],
                    )
                return facts

            with patch.object(directory, "scoped_surfaces", omit_once):
                report["click"] = outcome(field.click)
            assert dropped == [root]
            read_state(path, lambda state: state["targetB2IsResponder"])
            report["type"] = outcome(lambda: field.type_text("X"))
            report["commit"] = outcome(lambda: field.press_key("Return"))
            read_state(path, lambda state: "commit B2" in state["target"]["events"])
        final = read_state(path, lambda _: True)
        report["after"] = final
        expected = ["B2=X", "commit B2"] if case == "retained" else []
        assert final["target"]["events"] == expected
        assert final["target"]["A1"] == before["target"]["A1"]
        assert final["target"]["B2"] == ("X" if case == "retained" else before["target"]["B2"])
        assert final["sibling"] == before["sibling"] and not final["foregroundSeen"]
        assert final["siblingB2IsResponder"] == before["siblingB2IsResponder"]
        assert final["cellInputs"]["sibling"] == before["cellInputs"]["sibling"] == []
        assert "A1" not in final["cellInputs"]["target"] and final["cellInputs"]["target"].count("B2") <= 1
        if case == "removed":
            assert final["cellInputs"]["target"] == before["cellInputs"]["target"] == []


def list_form(computer, bundle, path, case, report):
    with launch(bundle, path, case):
        app = computer.app("local.computer-use.retained-projects")
        windows = computer.list_windows(app_name=bundle.stem).windows
        (target,) = (w for w in windows if w.title == "Retained project list")
        ref = target.window_ref
        view = app.read(window=ref, full=True, view="both")
        report["initial"] = view.text
        if case == "point":
            with Image.open(io.BytesIO(view.screenshot)) as pixels:
                x, y = read_state(path, lambda state: state["exposed"])["childPoint"]
                point = app.point((pixels.width * x, pixels.height * y), window=ref)
            report["pointClick"] = outcome(lambda: app.click(at=point, force_pointer=True))
            state = read_state(path, lambda state: state["childActions"] > 0)
            assert (state["rowSelections"], state["childActions"], state["formInstances"]) == (0, 1, 0)
        else:
            row = app.element("Original project", window=ref)
            port = computer._controller.port
            execute = port.execute
            attempts = []
            report["attempts"] = attempts

            async def execute_after_change(operation, step, command, timeout_ms):
                attempts.append(
                    {
                        "operation": operation,
                        "node": command.target.node,
                        "unit": command.primitive.unit,
                        "family": command.primitive.click.route_family,
                    }
                )
                if case == "withdrawn" and len(attempts) == 1:
                    assert command.primitive.unit == "native_action", attempts
                    (path / "withdraw").touch()
                    await asyncio.to_thread(read_state, path, lambda state: state["exposed"])
                receipt = await execute(operation, step, command, timeout_ms)
                attempts[-1]["dispatch"] = receipt.dispatch.value
                attempts[-1]["retry"] = receipt.retry_reason
                return receipt

            with patch.object(port, "execute", execute_after_change):
                report["rowClick"] = outcome(row.click)
            opened = read_state(path, lambda state: state["formInstances"] > 0)
            assert (opened["rowSelections"], opened["childActions"], opened["formInstances"]) == (1, 0, 1)
            if case == "withdrawn":
                assert [(attempt["unit"], attempt["dispatch"]) for attempt in attempts] == [
                    ("native_action", "notDispatched"),
                    ("pointer_sequence", "dispatched"),
                ], attempts
                assert len({(attempt["operation"], attempt["node"]) for attempt in attempts}) == 1, attempts
                assert opened["actionEntries"] == 0 and opened["rowDown"] == opened["rowUp"] == 1
            else:
                assert len(attempts) == 1 and attempts[0]["unit"] == "native_action", attempts
                assert opened["actionEntries"] == 1 and opened["rowDown"] == opened["rowUp"] == 0
            (details,) = (
                w for w in computer.list_windows(app_name=bundle.stem).windows if w.title == "Project details"
            )
            app.read(window=details.window_ref)
            report["formClick"] = outcome(app.element("Mark reviewed", window=details.window_ref).click)
            read_state(path, lambda state: state["formActions"] > 0)
            time.sleep(0.8)  # Observe beyond the fixture's deferred form creation.
            state = read_state(path, lambda _: True)
            assert [state[k] for k in ("rowSelections", "childActions", "formInstances", "formActions")] == [1, 0, 1, 1]
        report["after"] = state


def run(output, cases):
    output.mkdir(parents=True)
    report = {}

    def record_runtime(event):
        if event.get("kind") == "connection":
            report["runtime"] = event.get("runtime")

    set_diagnostic_handler(record_runtime)
    guard_bundle = build_fixture(
        output / "witness-build", "ClickRecoveryProbe", "local.computer-use.foreground-witness", ui_element=False
    )
    tables = build_fixture(output / "table-build", "IntentWorkflowProbe", "local.computer-use.retained-workbooks")
    projects = build_fixture(output / "list-build", "ClickRecoveryProbe", "local.computer-use.retained-projects")
    guard = output / "foreground"
    failures = []
    try:
        with launch(guard_bundle, guard, "foreground"):
            subprocess.run(["open", "-a", str(guard_bundle)], check=True)
            report["guardBefore"] = read_state(guard, lambda state: state["front"] == state["pid"])
            (guard / "armed").touch()
            for case in cases:
                current = report[case] = {}
                try:
                    with Computer(allow_global_input=False) as computer:
                        if case in ("retained", "removed"):
                            retained_cell(computer, tables, output / case, case, current)
                        else:
                            list_form(computer, projects, output / case, case, current)
                except (AssertionError, ComputerUseError, ValueError, TimeoutError) as error:
                    failures.append(case)
                    current["failure"] = repr(error)
                    state_path = output / case / "state.json"
                    if state_path.exists():
                        current["finalState"] = json.loads(state_path.read_bytes())
            report["guardAfter"] = read_state(guard, lambda _: True)
            after = report["guardAfter"]
            assert after["front"] == after["pid"] and not after["lostFront"] and after["guardValue"] == ""
            assert after["guardClicks"] == after["guardKeys"] == 0
    finally:
        set_diagnostic_handler(None)
        (output / "result.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, default=dict) + "\n")
    assert not failures, failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--cases",
        nargs="+",
        choices=("retained", "removed", "withdrawn", "delayed", "point"),
        default=("retained", "removed", "withdrawn", "delayed", "point"),
    )
    args = parser.parse_args()
    run(args.output.resolve(), args.cases)
