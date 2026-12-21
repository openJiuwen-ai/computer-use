# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Verify transitions between apps, driver lifetimes and unfinished UI in owned macOS fixtures."""

import argparse
import hashlib
import json
import os
import re
import signal
import subprocess
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from uuid import uuid4

from background_keyboard_workflow import build_fixture
from computer_use import Computer
from computer_use.diagnostics import set_diagnostic_handler
from computer_use.paths import native_driver
from intent_execution_workflow import read_state
from macos_window_click_coverage import document_commands, stepper_clicks, switch_windows, withdrawn_windows


@contextmanager
def fixture(directory, *flags, bundle=None, identifier=None):
    directory.mkdir(parents=True)
    if bundle is None:
        identifier = f"local.computer-use.activity-{uuid4().hex}"
        bundle = build_fixture(directory, "ApplicationActivityProbe", identifier)
    subprocess.run(["open", "-gn", bundle, "--args", directory, *flags], check=True)
    try:
        initial = observe(directory, lambda state: state["selected"] == -1)
        yield identifier, bundle, initial["pid"]
    finally:
        (directory / "stop").touch()


def observe(directory, predicate):
    state = read_state(directory, predicate)
    assert not state["frontmostSeen"], state
    return state


def bind(client, identifier):
    app = client.app(identifier)
    tree = app.read(view="tree", full=True, allow_foreground=False).text
    index = int(re.search(r"(\d+) text (?:Value: )?Select this test row", tree)[1])
    return app, app.element(index)


def select(element, directory, count=1):
    assert element.click().status == "dispatched"
    return observe(directory, lambda state: state["selected"] == 1 and state["selections"] == count)


def resigned(directory, evidence):
    path = directory / "app"
    with fixture(path, "--resign-activity") as (identifier, _, _), Computer(allow_global_input=False) as client:
        app, row = bind(client, identifier)
        evidence["first"] = select(row, path)
        assert evidence["first"]["active"] and evidence["first"]["activations"] == 1
        (path / "resign").touch()
        evidence["resigned"] = observe(path, lambda state: not state["active"] and state["deactivations"] == 1)
        (path / "clear").touch()
        observe(path, lambda state: state["selected"] == -1)
        app.read(view="tree", full=True, allow_foreground=False)
        read_finished = json.loads((path / "state.json").read_bytes())["uptime"]
        evidence["afterRead"] = observe(path, lambda state: state["uptime"] > read_finished)
        assert not evidence["afterRead"]["active"] and evidence["afterRead"]["activations"] == 1
        evidence["second"] = select(row, path, 2)
        assert evidence["second"]["active"] and evidence["second"]["activations"] == 2
        assert evidence["second"]["down"] == [1, 1]


def directed_activity(directory, evidence):
    path = directory / "app"
    with fixture(path, "--activity-button", "--resign-activity") as (identifier, _, _), Computer(allow_global_input=False) as client:
        app = client.app(identifier)
        app.read(view="both")
        initial = observe(path, lambda s: not s["active"])
        point = app.point(tuple(initial["activityButtonPoint"]))
        button = app.element("Run once")
        downs = 0
        for index, (name, click, activations) in enumerate((
            ("coldPoint", lambda: app.click(at=point), 1),
            ("warmElement", button.click, 1),
            ("resignedElement", button.click, 2),
            ("warmPoint", lambda: app.click(at=point), 2),
        ), 1):
            if name == "resignedElement":
                (path / "resign").touch()
                observe(path, lambda s: not s["active"])
                app.read(view="tree")
                assert not observe(path, lambda _: True)["active"]
            receipt = click()
            state = observe(path, lambda s, count=index: len(s["actions"]) >= count)
            assert receipt.status == "dispatched" and len(receipt.impact.attempts) == 1
            route = receipt.impact.attempts[0]["route"]
            evidence[name] = {"status": receipt.status, "route": route, "receiver": state}
            # Count actual pointer pairs for the selected delivery. A plain
            # push button may use a directed mouse click even when named.
            if route == "macos.windowDirected.v1":
                downs += 1
            else:
                assert name.endswith("Element") and route == "macos.axAction.AXPress", route
            assert len(state["windowDown"]) == downs and all(event["active"] for event in state["windowDown"]), state
            assert state["actions"] == ["button"] * index, state
            assert state["buttonActivity"] == [True] * index and state["notifications"] == [0] * activations, state


def apps(directory, evidence):
    one, two = directory / "A", directory / "B"
    with fixture(one) as a, fixture(two) as b:
        with Computer(allow_global_input=False) as client:
            _, first = bind(client, a[0])
            _, second = bind(client, b[0])
            select(first, one)
            select(second, two)
            (one / "clear").touch()
            observe(one, lambda state: state["selected"] == -1)
            select(first, one, 2)
            for name, path, count in [("A", one, 2), ("B", two, 1)]:
                state = observe(path, lambda state: state["active"])
                evidence[name] = state
                assert state["activations"] == 1 and state["deactivations"] == 0 and state["down"] == [1] * count, state
        for name, path in [("AEnd", one), ("BEnd", two)]:
            state = observe(path, lambda state: not state["active"] and state["deactivations"] == 1)
            assert state["selected"] == 1
            evidence[name] = state


def crash(directory, evidence):
    path = directory / "app"
    driver = Path(native_driver()["command"]).resolve()
    children = []

    def record(event):
        if event.get("kind") == "connection" and Path(event["executable"]).resolve() == driver:
            children.append(event["pid"])

    set_diagnostic_handler(record)
    try:
        with fixture(path) as (identifier, _, _):
            with Computer(allow_global_input=False) as client:
                _, row = bind(client, identifier)
                evidence["beforeCrash"] = select(row, path)
                (child,) = children
                parent = subprocess.check_output(["ps", "-p", str(child), "-o", "ppid="], text=True)
                assert int(parent) == os.getpid(), "expected the native driver launched by this fixture"
                os.kill(child, signal.SIGKILL)
            (path / "clear").touch()
            observe(path, lambda state: state["selected"] == -1)
            with Computer(allow_global_input=False) as successor:
                _, row = bind(successor, identifier)
                evidence["successorSelection"] = select(row, path, 2)
            time.sleep(0.3)
            state = observe(path, lambda state: state["selections"] == 2)
            assert len(children) == 2 and len(set(children)) == 2, children
            assert state["activations"] == 1 and state["deactivations"] == 0 and state["down"] == [1, 1], state
            evidence["afterLastClose"] = state
    finally:
        set_diagnostic_handler(None)


def restart(directory, evidence):
    old, new = directory / "old", directory / "replacement"
    with ExitStack() as resources:
        client = resources.enter_context(Computer(allow_global_input=False))
        with fixture(old) as (identifier, bundle, previous):
            _, row = bind(client, identifier)
            evidence["priorSelection"] = select(row, old)
        deadline = time.monotonic() + 5
        while subprocess.run(["ps", "-p", str(previous)], check=False, stdout=subprocess.DEVNULL).returncode == 0:
            if time.monotonic() >= deadline:
                raise AssertionError("old fixture still running")
            time.sleep(0.04)
        with fixture(new, bundle=bundle, identifier=identifier) as (_, _, replacement):
            assert replacement != previous
            with Computer(allow_global_input=False) as peer:
                _, row = bind(peer, identifier)
                select(row, new)
                client.close()
                time.sleep(0.3)
                state = observe(new, lambda state: state["selected"] == 1)
                assert state["deactivations"] == 0 and state["active"] and state["down"] == [1], state
                evidence["oldClientClosed"] = state
            evidence["replacementEnd"] = observe(new, lambda state: state["deactivations"] == 1 and not state["active"])


def slow_close(directory, evidence):
    path = directory / "app"
    evidence["forcedExits"] = []
    with ExitStack() as stack:
        set_diagnostic_handler(lambda event: evidence["forcedExits"].append(event["pid"])
                               if event.get("kind") == "driver_forced_exit" else None)
        stack.callback(set_diagnostic_handler, None)
        identifier, _, _ = stack.enter_context(fixture(path))
        with Computer(allow_global_input=False) as client:
            _, row = bind(client, identifier)
            select(row, path)
            (path / "delay-modal-read").touch()
            started = time.monotonic()
            client.close()
            evidence["closeMs"] = (time.monotonic() - started) * 1000
            evidence["providerStarted"] = (path / "modal-read-started").exists()
            evidence["providerFinishedAtClose"] = (path / "modal-read-finished").exists()
        deadline = time.monotonic() + 4
        while not (path / "modal-read-finished").exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        state = observe(path, lambda state: state["selected"] == 1)
        evidence["afterEnd"] = state
        assert evidence["providerStarted"] and (path / "modal-read-finished").exists()
        assert not evidence["forcedExits"], evidence
        assert not evidence["providerFinishedAtClose"], evidence
        assert state["deactivations"] == 0 and state["down"] == [1], state


def shared_editor(directory, evidence):
    title = f"Shared editor {uuid4().hex[:8]}"
    bundle = build_fixture(directory, "IntentWorkflowProbe", f"local.computer-use.editor-{uuid4().hex}")
    subprocess.run(["open", "-gn", bundle, "--args", directory, title, "--shared-editor"], check=True)
    try:
        initial = read_state(directory, lambda s: not s["editor"]["switched"])
        with Computer(allow_global_input=False) as client:
            windows = client.list_windows(app_name=bundle.stem).windows
            (window,) = [item for item in windows if item.title == title + " target"]
            app = client.app(window.app_id)
            app.read(window=window.window_ref)
            field = app.element("A1", window=window.window_ref)
            field.click()
            read_state(directory, lambda s: s["editor"]["A1"])
            (directory / "handoff-to-b2").touch()
            handoff = read_state(directory, lambda s: s["editor"]["switched"])
            evidence["handoff"] = handoff
            assert handoff["editor"]["sameObject"] and handoff["editor"]["B2"] and not handoff["editor"]["A1"]
            receipt = field.type_text("X")
            evidence["attempts"] = json.loads(json.dumps(receipt.impact.attempts, default=dict))
            final = read_state(directory, lambda s: s["target"]["A1"].count("X") == 1 or s["target"]["B2"] != "keep B2")
            evidence["afterWrite"] = final
            assert final["target"]["B2"] == "keep B2" and final["sibling"] == initial["sibling"]
            assert not final["editor"]["foregroundSeen"]
            changes = [e for e in final["target"]["events"][len(handoff["target"]["events"]):] if "=" in e]
            assert changes == ["A1=" + final["target"]["A1"]], changes
    finally:
        (directory / "stop").touch()


def unfinished(directory, evidence, mode):
    path = directory / "app"
    with fixture(path, "--" + mode) as (identifier, _, _):
        with Computer(allow_global_input=False) as client:
            app, row = bind(client, identifier)
            select(row, path)
            if mode == "menu":
                result = app.element("Fixture choices").open_menu()
                def pending(state):
                    return state["menuOpens"] == 1 and state["menuCloses"] == 0
            else:
                field = app.element("Pending edit")
                field.click()
                result = field.type_text("unfinished")
                def pending(state):
                    return state["editing"] and state["text"] == "unfinished"
            evidence["writeStatus"] = result.status
            evidence["beforeEnd"] = observe(path, pending)
        time.sleep(0.3)
        state = observe(path, pending)
        assert state["deactivations"] == 0, state
        evidence["afterEnd"] = state


def settled_after_close(path):
    # Sample after driver cleanup has returned, allowing delayed AppKit actions to run.
    ended = json.loads((path / "state.json").read_bytes())["uptime"]
    return observe(path, lambda s: s["uptime"] >= ended + 0.25)


def editing_action(directory, evidence):
    for case in ("draft", "Return", "Tab"):
        path = directory / case
        record = evidence[case] = {}
        with fixture(path, "--end-editing-action") as (identifier, _, _):
            with Computer(allow_global_input=False) as client:
                app, row = bind(client, identifier)
                select(row, path)
                field = app.element("Pending edit")
                field.click()
                record["writeStatus"] = field.type_text("draft").status
                edited = observe(path, lambda s: s["editing"] and s["text"] == "draft")
                assert edited["submitsOnEnd"] and edited["actions"] == [] and not edited["neighborEditing"], edited
                if case != "draft":
                    record["keyStatus"] = field.press_key(case).status
                    observe(path, lambda s: len(s["actions"]) >= 1)
            state = settled_after_close(path)
            record["receiver"] = state
            assert state["text"] == "draft" and state["neighborText"] == "keep neighbor", state
            assert state["actions"] == ([] if case == "draft" else ["commit draft"]), state
            if case == "draft":
                assert state["editing"] and not state["neighborEditing"], state
            if case == "Tab":
                assert state["neighborEditing"] and not state["editing"], state


def non_key_button(directory, evidence):
    path = directory / "app"
    with fixture(path, "--non-key") as (identifier, _, _):
        with Computer(allow_global_input=False) as client:
            app = client.app(identifier)
            assert "Run once" in app.read(view="tree", allow_foreground=False).text
            before = observe(path, lambda s: not s["canBecomeKey"] and not s["key"] and s["actions"] == [])
            result = app.element("Run once").click()
            evidence["receipt"] = json.loads(json.dumps(result.impact.attempts, default=dict))
            assert len(evidence["receipt"]) == 1
            attempt = evidence["receipt"][0]
            # The button accepts both a semantic press and a directed click.
            # Neither needs a title press or a key-window handoff.
            assert attempt["route"] in ("macos.axAction.AXPress", "macos.windowDirected.v1")
            pointer = attempt["route"] == "macos.windowDirected.v1"
            assert not attempt["foreground_requested"] and attempt["actual"]["foreground_changed"] == "no"
            preparation = list(attempt["preparation"])
            if pointer and preparation[-1:] == ["window-directed hover"]:
                preparation.pop()
            assert preparation in ([], ["process-local application activation notification"])
            observe(path, lambda s: s["actions"])
        after = settled_after_close(path)
        evidence["receiver"] = after
        assert after["actions"] == ["button"] and after["becameKey"] == before["becameKey"] == 0, after
        assert not after["canBecomeKey"] and not after["key"] and after["down"] == [], after
        assert after["activations"] == len(preparation) and not after["frontmostSeen"], after
        assert after["buttonActivity"] == [True] and len(after["windowDown"]) == int(pointer), after
        assert all(event["active"] and not event["key"] for event in after["windowDown"]), after


def actionable_title_row(directory, evidence):
    recognizer = directory / "ImagePoint"
    subprocess.run(["swiftc", Path(__file__).with_name("fixtures") / "IntentImagePoint.swift", "-o", recognizer],
                   check=True)
    for mode in ("element", "image"):
        path = directory / mode
        record = evidence[mode] = {}
        with fixture(path, "--title-command") as (identifier, _, _):
            with Computer(allow_global_input=False) as client:
                app, row = bind(client, identifier)
                if mode == "image":
                    view = app.read(view="image", allow_foreground=False)
                    xy = tuple(json.loads(subprocess.check_output([recognizer, "Select this test row"], input=view.screenshot)))
                    point = app.point(xy)

                before = observe(path, lambda state: not state["active"] and not state["key"])
                assert before["down"] == [] and before["selected"] == -1
                for i, stage in enumerate(("cold", "warm"), 1):
                    receipt = row.click() if mode == "element" else app.click(at=point, force_pointer=True)
                    attempts = json.loads(json.dumps(receipt.impact.attempts, default=dict))
                    record[stage] = {"attempts": attempts}
                    assert receipt.status == "dispatched" and len(attempts) == 1, attempts
                    expected = ["process-local application activation notification"] if stage == "cold" else []
                    assert attempts[0]["preparation"] in (expected, [*expected, "window-directed hover"]), attempts
                    assert not attempts[0]["foreground_requested"], attempts
                    state = observe(path, lambda state, count=i: len(state["down"]) == count and state["selected"] == 1)
                    record[stage]["receiver"] = state
                    assert state["down"] == [1] * i and len(state["windowDown"]) == i
                    assert state["titleCommands"] == 0 and state["activations"] == 1 and state["selections"] == 1
                    assert all(down["active"] for down in state["windowDown"]) and not state["windowDown"][0]["key"]
            final = observe(path, lambda state: state["deactivations"] == 1)
            assert final["selected"] == 1 and final["titleCommands"] == 0 and final["down"] == [1, 1]
            record["closed"] = final


def capture_and_panel(directory, evidence, mode="capture-and-panel"):
    path = directory / "app"
    flags = [] if mode == "capture-and-panel" else ["--titled-panel"]
    default_hiding = mode == "default-hiding-panel"
    if default_hiding:
        flags.append("--default-hiding-panel")
    with fixture(path, "--title-command", "--aux-panel", *flags) as (identifier, _, pid):
        with Computer(allow_global_input=False) as client:
            app, row = bind(client, identifier)
            assert app.read(view="image", allow_foreground=False).screenshot
            select(row, path)
            (path / "open-panel").touch()
            before = observe(path, lambda state: state["active"] and state.get("panelOwnerPID") == pid
                             and (state.get("panelOnScreen") or default_hiding and state["panelOffScreenSamples"] >= 10))
            evidence["beforeClose"] = before
            assert before["panelHidesOnDeactivate"] == default_hiding, before
            assert before["panelNonactivating"] == (mode == "capture-and-panel"), before
            if mode != "capture-and-panel":
                assert before["defaultPanelHidesOnDeactivate"], before
        final = settled_after_close(path)
        evidence["afterClose"] = final
        assert final["panelOnScreen"] == before["panelOnScreen"] and final["panelVisible"] == before["panelVisible"], final
        if before["panelOnScreen"]:
            assert final["active"] and final["deactivations"] == 0, final
        assert final["down"] == [1] and final["selections"] == 1 and final["titleCommands"] == 0, final
        assert final["selected"] == before["selected"] == 1, final
        assert final["panelWindowNumber"] == before["panelWindowNumber"] and final["panelOwnerPID"] == pid, final
        assert final["panelCGWindowID"] == before["panelCGWindowID"], final
        samples = "panelOnScreenSamples" if before["panelOnScreen"] else "panelOffScreenSamples"
        assert final[samples] > before[samples], final
        assert final["panelMissingSamples"] == final["panelUnknownSamples"] == 0, final


def replaced_selection(directory, evidence):
    for mutation, row_index in (("move-selection", 0), ("replace-table", 1)):
        path = directory / mutation
        record = evidence[mutation] = {}
        with fixture(path, "--replace-selection") as (identifier, _, _):
            with Computer(allow_global_input=False) as client:
                _, row = bind(client, identifier)
                before = select(row, path)
                assert before["rowAtOriginalPoint"] == 1 and before["active"] and before["key"], before
                (path / mutation).touch()
                state = observe(path, lambda s: s["selections"] == 2)
                assert state["selected"] == row_index == state["rowAtOriginalPoint"], state
                assert state["tableReplaced"] == (mutation == "replace-table"), state
                record["replacement"] = state
            after = settled_after_close(path)
            record["receiver"] = after
            assert after["selected"] == row_index and after["down"] == [1] and after["deactivations"] == 0, after
            assert after["active"] and after["key"], after


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("case", choices=("apps", "resigned", "crash", "restart", "menu", "editor", "slow-close", "shared-editor",
                                         "directed-activity", "switch-windows", "stepper", "withdrawn-windows", "document-commands",
                                         "editing-action", "non-key-button", "replaced-selection", "actionable-title-row",
                                         "capture-and-panel", "default-hiding-panel", "persistent-titled-panel"))
    args = parser.parse_args()
    root = args.directory.resolve()
    root.mkdir(parents=True)
    driver = Path(native_driver()["command"]).resolve()
    evidence = {"driver": str(driver), "sha256": hashlib.sha256(driver.read_bytes()).hexdigest(), "case": args.case}
    try:
        if args.case in ("menu", "editor"):
            unfinished(root, evidence, args.case)
        elif args.case in ("capture-and-panel", "default-hiding-panel", "persistent-titled-panel"):
            capture_and_panel(root, evidence, args.case)
        else:
            cases = {"apps": apps, "resigned": resigned, "crash": crash, "restart": restart, "slow-close": slow_close,
                     "shared-editor": shared_editor, "directed-activity": directed_activity,
                     "switch-windows": switch_windows, "stepper": stepper_clicks,
                     "withdrawn-windows": withdrawn_windows, "document-commands": document_commands,
                     "editing-action": editing_action, "non-key-button": non_key_button,
                     "replaced-selection": replaced_selection, "actionable-title-row": actionable_title_row}
            cases[args.case](root, evidence)
        evidence["passed"] = True
    finally:
        (root / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
