# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Verify foreground return and last-owner cleanup between two owned macOS apps.

With COMPUTER_USE_MACOS_DRIVER=parent, pass --after-release, the built driver
SHA-256, and a fresh evidence directory to test one click whose result takes
the foreground after mouseUp. Use --shared-read for the same handoff inside
a script whose next statement explicitly reads the result. Add --early-response
to publish an AX focus notification before the delayed window exists.
"""

import argparse
import asyncio
import hashlib
import io
import json
import subprocess
import sys
import time
from contextlib import nullcontext
from pathlib import Path
from uuid import uuid4

from background_keyboard_workflow import build_fixture
from computer_use import Computer, ComputerUseError
from computer_use.client.execution import execution_scope
from computer_use.diagnostics import set_diagnostic_handler
from computer_use.paths import native_driver
from computer_use_native_tools.evaluation.provenance import source_parent_runtime_snapshot
from intent_execution_workflow import read_state
from maps_obsidian_background_workflow import verified_driver
from PIL import Image

from computer_use_agent.config import McpConfig
from computer_use_agent.connection import McpConnection


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def wait_for(predicate, message, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = predicate()
        if value:
            return value
        time.sleep(0.025)
    raise RuntimeError(message)


def current(helper):
    return json.loads(subprocess.check_output([helper, "current"], timeout=3))


def observed(directory):
    path = directory / "desktop.jsonl"
    return [json.loads(line) for line in path.read_bytes().splitlines(keepends=True) if line.endswith(b"\n")]


def activations(directory):
    return [v["pid"] for v in observed(directory) if v["event"] == "activation"]


def guard(directory, expected):
    records = observed(directory)
    events = [v["pid"] for v in records if v["event"] == "activation"]
    changes = [pid for i, pid in enumerate(events) if i == 0 or events[i - 1] != pid]
    assert changes == expected, f"workspace changed outside the expected handoff: {changes}"
    assert not any(v["event"] == "error" or v.get("state", {}).get("systemWindowIDs") for v in records)


def handoff(directory, helper, source, dest, expected, report):
    guard(directory, expected)
    assert current(helper) == source
    args = [
        helper,
        "activate-owned",
        str(source["pid"]),
        str(source["window"]),
        str(dest["pid"]),
        dest["bundleID"],
        dest["bundle"],
    ]
    record = {"from": source, "toPID": dest["pid"], "requestedAt": time.time()}
    report["workspaceRequests"].append(record)
    output = subprocess.run(args, capture_output=True, timeout=6, check=False)
    record.update(status=output.returncode, response=output.stdout.decode().strip())
    assert output.returncode == 0, "the owned application activation request was refused"
    target = {"pid": dest["pid"], "window": dest["window"]}
    wait_for(
        lambda: dest["pid"] in activations(directory)[len(expected) :] and current(helper) == target,
        "workspace did not enter the original owned destination window",
    )
    guard(directory, [*expected, dest["pid"]])
    record["confirmedAt"] = time.time()
    return target


def resigned(state):
    return sum(note["event"] == "resigned" for note in state["notifications"])


def settled(state):
    return state["selected"] == 1 and state["downs"] == [1] and state["selections"] == [1]


def input_during_title_return(directory, target, mode, report, helper, anchor_front):
    with Computer(allow_global_input=False) as client:
        app = client.app(target["bundleID"])
        original = None
        if mode.startswith("sibling-"):
            windows = {w.title: w.window_ref for w in client.list_windows(app_name="WorkspaceHandoffProbe").windows}
            original, sibling = windows["CUA Workspace Handoff — target"], windows["CUA Second document"]
            app.read(view="tree", window=sibling, full=True)
            assert app.press_key("x", window=sibling).status == "dispatched"
            warm = report["warm"] = read_state(
                directory / "target", lambda s: s["active"] and s["siblingKey"] and s["siblingText"] == "x"
            )
            assert not warm["key"] and not warm["front"] and resigned(warm) == 0, warm
        if mode == "sibling-key":
            app.read(view="tree", window=original, full=True)
        else:
            image = app.read(view="image", window=original, allow_foreground=False).screenshot
            point = json.loads(subprocess.check_output([directory / "ImagePoint", "Select this test row"], input=image))
            report["point"] = point
        guard(directory, [anchor_front["pid"]])
        assert current(helper) == anchor_front
        try:
            if mode == "sibling-key":
                result = app.press_key("y", window=original)
            else:
                result = app.click(at=app.point(tuple(point), window=original), force_pointer=True)
            status, impact = result.status, result.impact
        except ComputerUseError as error:
            status, impact = error.code, error.impact
            report["errorDetail"] = str(error.detail)
        returned = time.time()
        report["clickReceipt"] = {"status": status, "impact": json.loads(json.dumps(impact, default=dict))}
        state = report["afterClick"] = read_state(directory / "target", lambda s: s["time"] > returned + 0.15)
        anchor = read_state(directory / "anchor", lambda s: s["time"] > returned)
        assert anchor["front"] and anchor["contentDowns"] == anchor["titleDowns"] == 0, anchor
        assert state["returnedToAnchor"] and state["active"] and resigned(state) == 0, state
        assert state["titleDowns"] == 1 and not state["front"], state
        assert state["replacement"] == mode.endswith("replace")
        attempts = report["clickReceipt"]["impact"]["attempts"]
        if mode.startswith("sibling-"):
            assert state["siblingText"] == "x"
            assert all("process-local application activation notification" not in a["preparation"] for a in attempts)
        if mode == "sibling-key":
            assert any(a["actual"]["foreground_restoration"] == "restored" for a in attempts), attempts
            assert status == "dispatched" and state["originalText"] == "y", report
            assert state["contentDelivery"] == [{"active": True, "frontPID": anchor["pid"]}], state
            return
        (attempt,) = attempts
        assert attempt["actual"]["foreground_restoration"] == "restored", attempt
        if mode.endswith("keep"):
            assert status == "dispatched" and state["contentDowns"] == 1 and settled(state), report
            assert state["contentDelivery"] == [{"active": True, "frontPID": anchor["pid"]}], state
        else:
            assert attempt["dispatch"] == "notDispatched" and status in ("stale_target", "input_unavailable"), report
            assert state["contentDowns"] == state["replacementActions"] == 0, state
            assert not state["contentDelivery"], state
            assert state["downs"] == state["selections"] == [], state


def click_before_late_form(directory, target, helper, anchor_front, report, *, shared_read=False):
    """An independent desktop observer timestamps both foreground changes against one public click."""
    proof = source_parent_runtime_snapshot(Path(__file__).resolve().parents[2])
    wire = report["clickWire"] = []

    def trace(record):
        if record.get("kind", "").startswith(("postwrite_change", "foreground_observation")):
            report.setdefault("notifications", []).append({**record, "at": time.time()})
        if record.get("kind") in ("command_start", "command_end"):
            wire.append({"event": record["kind"], "method": record["method"], "at": time.time()})

    with Computer(allow_global_input=False) as client:
        app = client.app(target["bundleID"])
        image = app.read(view="both" if report["earlyResponse"] else "image").screenshot
        report["runtime"] = verified_driver(client, proof["driver"], None)
        report["sourceSHA256"] = proof["source"]["source_sha256"]
        with Image.open(io.BytesIO(image)) as capture:
            xy = (capture.width // 2, capture.height // 2)
            red, _, blue = capture.convert("RGB").getpixel(xy)
            assert blue > red + 30, "The target's blue receiver was absent from the delivered point"
        point = app.point(xy)
        assert current(helper) == anchor_front
        set_diagnostic_handler(trace)
        try:
            with execution_scope(client._executor) if shared_read else nullcontext():
                result = app.click(at=point, force_pointer=True)
                returned = report["clickReturnedAt"] = time.time()
                report["atPublicReturn"] = current(helper)
                assert report["atPublicReturn"] == anchor_front
                if shared_read:
                    suffix = report["suffix"]
                    if suffix == "idle":
                        time.sleep(0.60)
                        report["beforeResume"] = current(helper) == anchor_front
                    elif suffix == "impact":
                        report["atImpact"] = result.impact["attempts"][0]["actual"]["foreground_restoration"]
                    report["readStartedAt"] = time.time()
                    observation = app.read(view="image" if suffix == "image" else "both")
                    report["readReturnedAt"] = time.time()
                    assert current(helper) == anchor_front
                    assert observation.screenshot
                    if suffix != "image":
                        assert "Owned delayed result" in observation.text
                    if report["earlyResponse"]:
                        report["openerUpdated"] = "Late opener warning" in observation.text
                        report["staleReply"] = "Early action reply" in observation.text
                        assert not report["staleReply"]
                        if suffix == "immediate":
                            assert report["openerUpdated"]
            report["observationStatus"] = result.observation_status
            assert result.observation is not None
            if shared_read:
                assert "Owned delayed result" in result.observation.text
        finally:
            set_diagnostic_handler(None)
        report["clickReceipt"] = {"status": result.status, "impact": json.loads(json.dumps(result.impact, default=dict))}
        assert current(helper) == anchor_front

    end = read_state(directory / "target", lambda s: s["time"] > returned and s["resultVisible"])
    report["afterClick"] = end
    anchor = read_state(directory / "anchor", lambda s: s["time"] > returned)
    assert end["resultWindow"] != end["window"] and not end["front"]
    assert end["active"] and resigned(end) == 0
    assert [(e["event"], e["window"]) for e in end["businessEvents"]] == [("down", end["window"]), ("up", end["window"])]
    assert all(e["active"] and e["frontPID"] == anchor["pid"] for e in end["businessEvents"])
    assert anchor["front"] and not anchor["businessEvents"]
    attempt, = report["clickReceipt"]["impact"]["attempts"]
    assert result.status == "dispatched" and attempt["dispatch"] == "dispatched"
    assert attempt["actual"]["foreground_changed"] == "yes" and attempt["actual"]["foreground_restoration"] == "restored"
    changes = [row for row in observed(directory) if row["event"] == "activation"]
    guard(directory, [anchor["pid"], target["pid"], anchor["pid"]])
    activated = next(row["at"] for row in changes if row["pid"] == target["pid"])
    restored = next(row["at"] for row in changes if row["pid"] == anchor["pid"] and row["at"] > activated)
    sent = next(row["at"] for row in wire if row["method"] == "execute" and row["event"] == "command_end")
    observation = next(row["at"] for row in wire if row["method"] == "inspect" and row["at"] > sent)
    cleanup = next(row["at"] for row in wire if row["method"] == "finishForegroundReturn"
                   and row["event"] == "command_start")
    assert end["businessEvents"][-1]["time"] < sent < observation <= end["openedAt"] <= activated
    # In a script the click can return before a delayed window even exists.
    # Still require the original front at both returns, and finish the writer
    # before the joined read returns. A direct call owns the entire suffix.
    completed = report["readReturnedAt"] if shared_read else returned
    if report["suffix"] == "idle":
        assert report["beforeResume"] and cleanup <= report["readStartedAt"]
    if report["suffix"] == "impact":
        assert report["atImpact"] == "restored" and cleanup <= report["readStartedAt"]
    assert activated < cleanup <= completed
    assert activated < restored <= (returned if activated <= returned else completed)
    if shared_read and report["earlyResponse"]:
        assert any(
            "AXFocusedUIElementChanged" in event.get("events", ()) and event["at"] < end["openedAt"]
            for event in report.get("notifications", ())
        )


async def run(
    directory, expected_driver, during_title=None, after_release=False, *, shared_read=False, early_response=False,
    suffix="immediate",
):
    after_release = after_release or shared_read
    directory.mkdir(parents=True, exist_ok=False)
    driver = Path(native_driver()["command"]).resolve()
    assert digest(driver) == expected_driver
    report = {
        "driver": str(driver),
        "driverSHA256": expected_driver,
        "source": "fixture LaunchServices activation",
        "workspaceRequests": [],
        "passed": False,
    }
    apps = {}
    observer = None
    turn = None
    peer = None
    original = None
    helper = None
    try:
        for role in ("anchor", "target"):
            path = directory / role
            identifier = f"local.computer-use.handoff-{role}-{uuid4().hex}"
            bundle = build_fixture(path, "WorkspaceHandoffProbe", identifier)
            apps[role] = {"bundle": str(bundle), "bundleID": identifier}
        helper = Path(apps["anchor"]["bundle"]) / "Contents/MacOS/WorkspaceHandoffProbe"
        probe = directory / "DesktopObserver"
        source = Path(__file__).with_name("fixtures") / "BackgroundDesktopObserver.swift"
        await asyncio.to_thread(subprocess.run, ["swiftc", source, "-o", probe], check=True)
        if during_title:
            await asyncio.to_thread(subprocess.run, ["swiftc", source.with_name("IntentImagePoint.swift"),
                                                     "-o", directory / "ImagePoint"], check=True)
        original = report["originalDesktop"] = current(helper)
        assert original["pid"] > 0 and original["window"] > 0
        admission = json.loads(await asyncio.to_thread(subprocess.check_output, [probe, "picker-admission"], timeout=3))
        assert admission["event"] == "clear" and admission["pid"] == original["pid"], admission
        scenario = "focus-before-form" if early_response else "late-form" if after_release else during_title
        flags = [scenario] if scenario else []
        for role, app in apps.items():
            path = directory / role
            assert current(helper) == original
            await asyncio.to_thread(subprocess.run, ["open", "-gn", app["bundle"], "--args", path, role, *flags], check=True)
            state = read_state(path, lambda s: s["selected"] == -1 and not s["front"])
            app.update(pid=state["pid"], window=state["window"])
        report["owned"] = apps
        with (directory / "desktop.jsonl").open("xb") as log:
            observer = await asyncio.to_thread(
                subprocess.Popen,
                [probe, "windows", directory / "stop-observer", *(v["bundleID"] for v in apps.values())],
                stdout=log,
            )
        wait_for(lambda: any(v["event"] == "start" for v in observed(directory)), "workspace observer did not bind")
        assert current(helper) == original
        anchor, target = apps["anchor"], apps["target"]
        anchor_front = handoff(directory, helper, original, anchor, [], report)
        if after_release:
            report["sharedRead"] = shared_read
            report["earlyResponse"] = early_response
            report["suffix"] = suffix
            click_before_late_form(directory, target, helper, anchor_front, report, shared_read=shared_read)
            report["handoffVerified"] = True
            return
        if during_title:
            report["duringTitle"] = during_title
            input_during_title_return(directory, target, during_title, report, helper, anchor_front)
            guard(directory, [anchor["pid"], target["pid"], anchor["pid"]])
            assert current(helper) == anchor_front
            report["handoffVerified"] = True
            return
        config = McpConfig(
            command=sys.executable,
            args=("-m", "computer_use_mcp", "--no-allow-global-input"),
            env={"COMPUTER_USE_MACOS_DRIVER": "parent", "COMPUTER_USE_DIAGNOSE_WINDOW_ORDER": "1"},
        )
        peer = McpConnection(config)
        target_dir = directory / "target"
        async with peer.activity_turn() as turn:
            guard(directory, [anchor["pid"]])
            assert current(helper) == anchor_front
            report["beforeClick"] = read_state(target_dir, lambda s: not s["active"] and not s["front"])
            code = rf"""import hashlib, json, re
from pathlib import Path
from computer_use import Computer
from computer_use.paths import native_driver
driver=Path(native_driver()["command"]).resolve()
assert str(driver)=={str(driver)!r} and hashlib.sha256(driver.read_bytes()).hexdigest()=={expected_driver!r}
client=Computer(allow_global_input=False)
app=client.app({target["bundleID"]!r})
tree=app.read(view="tree", full=True, allow_foreground=False).text
index=int(re.search(r"(\d+) text (?:Value: )?Select this test row",tree)[1])
result=app.element(index).click()
print("HANDOFF_RECEIPT "+json.dumps({{"status":result.status,"attempts":[dict(a) for a in result.impact.attempts]}},default=dict))
"""
            response = await turn.run(peer.call("computer_use", {"code": code}))
            body = "\n".join(v.text for v in response.content if v.type == "text")
            assert not response.isError, body
            receipt = report["clickReceipt"] = json.loads(
                next(line.split("HANDOFF_RECEIPT ", 1)[1] for line in body.splitlines() if "HANDOFF_RECEIPT " in line)
            )
            assert receipt["status"] == "dispatched" and len(receipt["attempts"]) == 1
            assert receipt["attempts"][0]["preparation"].count("process-local application activation notification") == 1
            selected = report["afterClick"] = read_state(target_dir, lambda s: s["active"] and settled(s))
            assert not selected["front"] and resigned(selected) == 0
            target_front = handoff(directory, helper, anchor_front, target, [anchor["pid"]], report)
            report["whileTargetFront"] = read_state(target_dir, lambda s: settled(s) and s["front"])
            handoff(directory, helper, target_front, anchor, [anchor["pid"], target["pid"]], report)
            before = report["beforeClose"] = read_state(
                target_dir,
                lambda s: settled(s) and not s["front"] and not s["active"] and resigned(s) > resigned(selected),
            )
            assert current(helper) == anchor_front
            report["closeStartedAt"] = time.time()
        report["closeReturnedAt"] = time.time()
        report["cleanupIsError"] = turn.cleanup.isError
        report["cleanup"] = turn.cleanup.meta["computer-use"]["activityCleanup"]
        after = report["afterClose"] = read_state(target_dir, lambda s: s["time"] >= report["closeReturnedAt"] + 0.6)
        report["osDepartureResigns"] = resigned(before) - resigned(selected)
        report["resignsDuringAndAfterClose"] = resigned(after) - resigned(before)
        assert settled(after) and not after["front"] and not after["active"]
        assert report["resignsDuringAndAfterClose"] == 0
        assert not turn.cleanup.isError and len(report["cleanup"]) == 1
        cleanup = report["cleanup"][0]
        assert cleanup["releasedApplications"] == 1 and not cleanup["pending"] and cleanup["heldByOtherDrivers"] == 0
        assert cleanup["deactivationsPosted"] == 0 and "cleanupRightLost" in cleanup["cleanupSkipped"], cleanup
        guard(directory, [anchor["pid"], target["pid"], anchor["pid"]])
        assert current(helper) == anchor_front
        report["handoffVerified"] = True
    except Exception as error:
        report["failure"] = f"{type(error).__name__}: {error}"
        raise
    finally:
        issues = report["teardownIssues"] = []
        if turn is not None and turn.cleanup:
            report["cleanupIsError"] = turn.cleanup.isError
            report["cleanup"] = (turn.cleanup.meta or {}).get("computer-use", {}).get("activityCleanup")
        if peer:
            try:
                await peer.close()
            except Exception as error:  # noqa: BLE001 - finish other fixture cleanup and preserve each error
                issues.append(f"MCP close: {error}")
        for role in ("target", "anchor"):
            if role not in apps:
                continue
            try:
                (directory / role / "stop").touch()
                if "pid" in apps[role]:
                    pid = apps[role]["pid"]
                    await asyncio.to_thread(
                        wait_for,
                        lambda owned=pid: (
                            subprocess.run(["ps", "-p", str(owned)], capture_output=True, check=False).returncode != 0
                        ),
                        "owned fixture did not exit",
                    )
            except Exception as error:  # noqa: BLE001 - finish other fixture cleanup and preserve each error
                issues.append(f"{role} stop: {error}")
        if helper and original:
            try:
                wait_for(lambda: current(helper) == original, "original foreground not observed after fixture exit", 2)
            except Exception as error:  # noqa: BLE001 - finish other fixture cleanup and preserve each error
                issues.append(str(error))
            try:
                report["finalDesktop"] = current(helper)
            except Exception as error:  # noqa: BLE001 - finish other fixture cleanup and preserve each error
                issues.append(f"final desktop: {error}")
        if observer:
            try:
                (directory / "stop-observer").touch()
                observer.wait(timeout=4)
                report["workspaceActivations"] = activations(directory)
            except Exception as error:  # noqa: BLE001 - finish other fixture cleanup and preserve each error
                issues.append(f"observer stop: {error}")
                if observer.poll() is None:
                    observer.terminate()
        report["passed"] = bool(report.get("handoffVerified") and original == report.get("finalDesktop") and not issues)
        (directory / "evidence.json").write_text(json.dumps(report, indent=2) + "\n")
        if report.get("handoffVerified") and not report["passed"]:
            raise RuntimeError(f"Ending state unverified: {issues}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new_directory", type=Path)
    parser.add_argument("--driver-sha256", required=True)
    scenario = parser.add_mutually_exclusive_group()
    scenario.add_argument("--during-title", choices=["keep", "replace", "sibling-keep", "sibling-replace", "sibling-key"],
                          help="Check a click or a key across an actual foreground return during title preparation")
    scenario.add_argument("--after-release", action="store_true",
                          help="Open a background form after mouseUp and check foreground return during the write suffix")
    scenario.add_argument("--shared-read", action="store_true",
                          help="Check foreground return through an explicit read in the same script")
    parser.add_argument("--early-response", action="store_true",
                        help="Publish an action reply and an AX focus change before opening the delayed form")
    parser.add_argument("--read-suffix", choices=("immediate", "idle", "impact", "image"), default="immediate",
                        help="Pause, inspect the action's impact, or request only pixels after the click")
    args = parser.parse_args()
    if args.early_response and not (args.after_release or args.shared_read):
        parser.error("--early-response requires --after-release or --shared-read")
    if args.read_suffix != "immediate" and not args.shared_read:
        parser.error("--read-suffix requires --shared-read")
    asyncio.run(run(args.new_directory.resolve(), args.driver_sha256, args.during_title, args.after_release,
                    shared_read=args.shared_read, early_response=args.early_response, suffix=args.read_suffix))
