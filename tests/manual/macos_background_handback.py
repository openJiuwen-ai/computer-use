# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check activation at actual delivery across two SDK processes in a disposable macOS VM."""

import argparse
import hashlib
import logging
import re
import subprocess
import tempfile
import time
from pathlib import Path

from background_keyboard_workflow import build_fixture
from computer_use import Computer
from computer_use.diagnostics import set_diagnostic_handler
from intent_execution_workflow import read_state

NAME = "BackgroundHandbackProbe"
IDENTIFIER = "local.computer-use.background-handback-probe"
TEMPORARY = "TemporaryForeground"
logger = logging.getLogger(__name__)


def check_withdrawn_origin(bundle, directory, probe):
    binary = bundle.parent / f"{TEMPORARY}.app/Contents/MacOS" / TEMPORARY
    marker = directory / "withdrawn"
    with subprocess.Popen([binary, marker]) as user:
        try:
            read_state(directory, lambda state: state["front"] == user.pid and not state["active"])
            with Computer(allow_global_input=False) as computer:
                app = computer.app(IDENTIFIER)
                tree = app.read(view="tree", full=True).text
                button = re.search(r"^\s*(\d+) [^\n]*Count", tree, re.MULTILINE)
                assert button, tree
                result = app.element(int(button[1])).click()
                assert result.status in {"dispatched", "verified"}, result
            assert marker.exists() and user.poll() is None
            state = read_state(directory, lambda current: any(e["name"] == "press" for e in current["events"]))
            names = [e["name"] for e in state["events"]]
            for name in ("request", "local", "down", "up", "press"):
                assert names.count(name) == 1, state
            for event in state["events"]:
                if event["name"] in {"down", "up", "press"}:
                    assert event["active"] and event["front"] == probe.pid, state
            logger.info("Withdrawn original foreground, one completed click %s", names)
            return user.pid
        finally:
            user.terminate()


def check_inconsistent_report(directory, finder):
    with Computer(allow_global_input=False) as computer:
        app = computer.app(IDENTIFIER)
        app.read(view="tree", full=True)
        for count in (1, 2, 3):
            if count == 3:
                (directory / "resign").touch()
                read_state(directory, lambda state: not state["active"])
            app.press_key("x", window=0)
            state = read_state(directory, lambda s, n=count: sum(e["name"] == "release" for e in s["events"]) >= n)
            keys = [e for e in state["events"] if e["name"] in {"key", "release"}]
            assert len(keys) == 2 * count and all(e["active"] and e["front"] == finder for e in keys), state
            assert state["text"] == "x" * count and state["active"] and state["front"] == finder, state
            assert sum(e["name"] == "local" for e in state["events"]) == (2 if count == 3 else 1), state
    return finder


def exercise(bundle, directory, mode):
    subprocess.run(["open", "-b", "com.apple.finder"], check=True)
    finder = int(subprocess.check_output(["pgrep", "-x", "Finder"]))
    binary = bundle / "Contents/MacOS" / NAME
    with subprocess.Popen([binary, directory, mode]) as probe:
        try:
            initial = read_state(directory, lambda state: state["front"] == finder and not state["active"])
            assert not initial["events"], initial
            if mode == "withdrawn":
                return check_withdrawn_origin(bundle, directory, probe)
            if mode == "report":
                return check_inconsistent_report(directory, finder)
            keyboard = mode in {"key", "keyEffect", "keyLate", "keyBusy", "field", "insert", "twoPromotions"}
            kind = "key" if keyboard else "press"
            for count in (1, 2):
                with Computer(allow_global_input=False) as computer:
                    app = computer.app(IDENTIFIER)
                    tree = app.read(view="tree", full=True).text
                    if mode == "dialog" and "Count" not in tree:
                        dialog = re.search(r'"Background handback probe".*?window=(\d+)', tree)
                        assert dialog, tree
                        tree = app.read(view="tree", window=int(dialog[1]), full=True).text
                    if (mode, count) in {("field", 2), ("insert", 1)}:
                        receiver = re.search(r"^\s*(\d+) [^\n]*Receiver", tree, re.MULTILINE)
                        assert receiver, tree
                        element = app.element(int(receiver[1]))
                        if mode == "field":
                            element.press_key("y")
                        else:
                            element.type_text("y")
                    elif keyboard:
                        app.press_key("x", window=0)
                    else:
                        button = re.search(r"^\s*(\d+) [^\n]*Count", tree, re.MULTILINE)
                        assert button, tree
                        app.element(int(button[1])).click()
                # Include delayed application reactions and driver teardown.
                time.sleep(0.35 if mode == "keyLate" else 0.2)
                state = read_state(
                    directory, lambda current, n=count: sum(e["name"] == kind for e in current["events"]) >= n
                )
                events = state["events"]
                names = [event["name"] for event in events]
                delivered = [event for event in events if event["name"] in {"down", "up", "press", "key", "release"}]
                assert names.count(kind) == count, state
                assert names.count("release") == names.count("key"), state
                assert names.count("down") == names.count("up") == (count if mode in {"click", "quiet"} else 0), state
                # Only the up paired with a key that promotes the probe can
                # run before the desktop is returned. The down must be active
                # with Finder still in front, including on the second call.
                promoted_up = {"keyEffect": 3, "twoPromotions": 1}.get(mode)
                for index, event in enumerate(delivered):
                    assert event["active"], state
                    if index == promoted_up and event["name"] == "release":
                        assert event["front"] in {finder, probe.pid}, state
                    else:
                        assert event["front"] == finder, state
                assert names.count("local") == 1 and not {"resign", "inactive"}.intersection(names), state
                promotes = mode not in {"quiet", "slow"} and (
                    mode not in {"effect", "dialog", "keyEffect", "field"} or count == 2
                )
                expected = 2 if mode == "twoPromotions" else int(promotes)
                assert names.count("request") == names.count("front") == expected, state
                assert state["active"] and state["front"] == finder, state
                if mode == "field":
                    assert names.count("focus") == count - 1, state
                    assert state["text"] == "x" and state["receiver"] == ("Receiver" if count == 1 else "y"), state
                elif mode == "insert":
                    assert names.count("focus") == 1 and state["receiver"] == ("y" if count == 1 else "yx"), state
                elif keyboard:
                    assert state["text"] == "x" * count, state
                logger.info("%s %d %s", mode, count, names)
            if mode == "key":
                # A real subsequent desktop switch must reach the same application.
                (directory / "switch").touch()
                read_state(directory, lambda state: state["front"] == probe.pid and state["active"])
                subprocess.run(["open", "-b", "com.apple.finder"], check=True)
                state = read_state(directory, lambda state: state["front"] == finder and not state["active"])
                assert sum(e["name"] == "inactive" for e in state["events"]) == 1, state
                logger.info("The later desktop switch deactivated the probe.")
        finally:
            probe.terminate()
    return finder


def check(bundle, directory, mode):
    connections = []
    calls = []
    returns_observed = []

    def trace(record):
        if record.get("kind") == "connection":
            connections.append(record)
        if record.get("kind") == "backend_diagnostic":
            event = record.get("value")
            if not isinstance(event, dict):
                return
            if event.get("kind") in {"background_activity", "object_activity", "foreground_activation_helper"}:
                returns_observed.append((time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW), event))
            if event.get("kind") == "input_activity" and event.get("phase") == "willCall":
                calls.append(event)

    set_diagnostic_handler(trace)
    try:
        user = exercise(bundle, directory, mode)
    except Exception:
        logger.error("%s activity %s", mode, returns_observed)
        logger.error("%s inputs %s", mode, [(c.get("monotonicNs"), c["mechanism"], c["stage"]) for c in calls])
        raise
    finally:
        set_diagnostic_handler(None)
    expected = 1 if mode in {"withdrawn", "report"} else 2
    assert len(connections) == len({item["pid"] for item in connections}) == expected
    fingerprints = set()
    for item in connections:
        actual = hashlib.sha256(Path(item["executable"]).read_bytes()).hexdigest()
        assert item["globalInputAllowed"] is False and item["runtime"]["driver"]["sha256"] == actual
        fingerprints.add(actual)
    assert len(fingerprints) == 1
    posts = sum(call["mechanism"] == "processApplicationActivationNotification" for call in calls)
    assert posts == (2 if mode == "report" else 1)
    returns = [call for call in calls if call["mechanism"] == "NSRunningApplication.activate"]
    assert all(call["stage"] == "cleanup" and call["targetPID"] == user for call in returns), returns
    if mode == "twoPromotions":
        assert len(returns) == 2, returns
    else:
        assert len(returns) <= 1 and (not returns or mode not in {"quiet", "slow", "report"}), returns
    logger.info("%s driver %s clients %d returns %d", mode, fingerprints.pop(), expected, len(returns))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--build-only", action="store_true")
    modes = (
        "click",
        "key",
        "press",
        "quiet",
        "effect",
        "slow",
        "late",
        "dialog",
        "keyEffect",
        "twoPromotions",
        "keyLate",
        "keyBusy",
        "field",
        "insert",
        "report",
        "withdrawn",
    )
    parser.add_argument("--mode", choices=modes)
    args = parser.parse_args()
    path = args.directory.resolve()
    fixture = path / f"{NAME}.app"
    if not fixture.exists():
        build_fixture(path, NAME, IDENTIFIER, ui_element=False)
    if args.mode in {None, "withdrawn"} and not (path / f"{TEMPORARY}.app").exists():
        build_fixture(path, TEMPORARY, "local.computer-use.temporary-foreground", ui_element=False)
    if not args.build_only:
        if not subprocess.check_output(["sysctl", "-n", "hw.model"]).startswith(b"VirtualMac"):
            parser.error("Run the foreground-changing probe in a disposable macOS VM.")
        for scenario in [args.mode] if args.mode else modes:
            with tempfile.TemporaryDirectory(dir=path) as folder:
                check(fixture, Path(folder), scenario)
