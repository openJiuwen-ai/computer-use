# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Verify cold selection, reuse and last-owner cleanup through real macOS MCP turns."""

import argparse
import asyncio
import hashlib
import json
import subprocess
import sys
from contextlib import AsyncExitStack
from inspect import getsource
from pathlib import Path
from textwrap import dedent
from time import monotonic
from uuid import uuid4

from background_keyboard_workflow import build_fixture
from computer_use.paths import native_driver
from intent_execution_workflow import read_state

from computer_use_agent.config import McpConfig
from computer_use_agent.connection import McpConnection


def owned_drivers(worker, driver):
    processes = subprocess.check_output(["ps", "-Aww", "-o", "pid=,ppid=,rss=,comm="], text=True)
    matches = {}
    for line in processes.splitlines():
        pid, parent, rss, command = line.strip().split(None, 3)
        if int(parent) == worker and Path(command).resolve() == driver:
            matches[int(pid)] = int(rss)
    return matches


def check_closed_clients(evidence):
    stages = evidence["toolCalls"]
    assert len(stages) == evidence["clientCount"] and len({stage["worker"] for stage in stages}) == 1
    assert max(len(stage["driverPIDsAfterClientClose"]) for stage in stages) <= 1
    for count, stage in enumerate(stages, start=1):
        state = stage["fixtureAfterClientClose"]
        assert stage["status"] == "dispatched" and stage["driverSHA256"] == evidence["sha256"], stage
        expected = ["process-local application activation notification"] if count == 1 else []
        assert stage["preparation"] in ([expected], [[*expected, "window-directed hover"]]), stage
        assert state["down"] == [1] * count and state["selected"] == 1 and state["titleCommands"] == 0, stage
        assert state["active"] and state["activations"] == 1 and state["deactivations"] == 0, stage
        assert len(state["windowDown"]) == count and all(press["active"] for press in state["windowDown"]), stage
    between = evidence["betweenCalls"]
    assert between["active"] and between["activations"] == 1 and between["deactivations"] == 0
    points = {tuple(press["point"]) for press in stages[-1]["fixtureAfterClientClose"]["windowDown"]}
    assert len(points) == 1, points
    reports = evidence["turnCleanup"]
    assert not evidence["cleanupIsError"] and sum(report["deactivationsPosted"] for report in reports) == 1
    assert all(report["releasedApplications"] == 1 and not report["pending"] for report in reports)
    assert sum(report["heldByOtherDrivers"] for report in reports) == len(reports) - 1
    final = evidence["afterTurn"]
    assert final["activations"] == final["deactivations"] == 1 and not final["active"] and not final["key"]
    assert not evidence["driversAfterTurn"] and final["down"] == [1] * len(stages) and final["selected"] == 1


async def closed_clients(directory, identifier, config, driver, call, observe, evidence):
    code = getsource(owned_drivers) + dedent(f"""\
        import json, os, re, subprocess
        from pathlib import Path
        from computer_use import Computer
        from computer_use.paths import native_driver
        driver = Path(native_driver()["command"]).resolve()
        with Computer(allow_global_input=False) as temporary_client:
            target = temporary_client.app({identifier!r})
            tree = target.read(view="tree", full=True, allow_foreground=False).text
            index = int(re.search(r"([0-9]+) text (?:Value: )?Select this test row", tree)[1])
            receipt = target.element(index).click()
            during = owned_drivers(os.getpid(), driver)
        from hashlib import sha256
        print("TEMPORARY_CLIENT " + json.dumps({{
            "worker": os.getpid(), "status": receipt.status,
            "driverSHA256": sha256(driver.read_bytes()).hexdigest(), "driverRSSKiBBeforeClose": during,
            "preparation": [attempt["preparation"] for attempt in receipt.impact.attempts],
        }}, default=dict))
    """)
    stages = evidence["toolCalls"] = []
    peer = McpConnection(config)
    try:
        async with peer.activity_turn() as turn:
            for count in range(1, evidence["clientCount"] + 1):
                if count > 1:
                    (directory / "clear").touch()
                    evidence["betweenCalls"] = await observe(lambda state: state["selected"] == -1)
                started = monotonic()
                output = await call(peer, turn, code)
                stage = json.loads(output.split("TEMPORARY_CLIENT ", 1)[1].splitlines()[0])
                stage["toolSeconds"] = monotonic() - started
                stages.append(stage)
                drivers = await asyncio.to_thread(owned_drivers, stage["worker"], driver)
                stage["driverPIDsAfterClientClose"] = sorted(drivers)
                stage["driverRSSKiB"] = drivers
                stage["totalDriverRSSKiB"] = sum(drivers.values())
                await asyncio.sleep(0.3)
                stage["fixtureAfterClientClose"] = await observe(lambda state, n=count: state["selections"] == n)
            end_started = monotonic()
        evidence["endSeconds"] = monotonic() - end_started
        remaining = await asyncio.to_thread(owned_drivers, stages[0]["worker"], driver)
        evidence["driversAfterTurn"] = sorted(remaining)
        evidence["afterTurn"] = await observe(lambda state: state["deactivations"] == 1 and not state["active"])
    finally:
        if turn.cleanup is not None:
            evidence["turnCleanup"] = turn.cleanup.meta["computer-use"]["activityCleanup"]
            evidence["cleanupIsError"] = turn.cleanup.isError
        if (directory / "state.json").exists():
            evidence["lastSample"] = json.loads((directory / "state.json").read_bytes())
        await peer.close()
    check_closed_clients(evidence)
    evidence["passed"] = True


async def mixed_clients(directory, first_id, config, driver, call, evidence):
    other_dir = directory / "second"
    other_dir.mkdir()
    other_id = f"local.computer-use.activity-{uuid4().hex}"
    bundle = build_fixture(other_dir, "ApplicationActivityProbe", other_id)
    await asyncio.to_thread(subprocess.run, ["open", "-gn", bundle, "--args", other_dir, "--title-command"], check=True)
    targets = {first_id: directory, other_id: other_dir}
    counts = {key: 0 for key in targets}
    peers = [McpConnection(config), McpConnection(config)]
    events = evidence["events"] = []

    async def sample(identifier, predicate):
        state = await asyncio.to_thread(read_state, targets[identifier], predicate)
        assert not state["frontmostSeen"], state
        return state

    async def click(peer, turn, *ids):
        for identifier in ids:
            (targets[identifier] / "clear").touch()
            await sample(identifier, lambda state: state["selected"] == -1)
        code = dedent(f"""\
            import json, os, re
            from computer_use import Computer
            statuses = []
            with Computer(allow_global_input=False) as client:
                for app_id in {ids!r}:
                    app = client.app(app_id)
                    tree = app.read(view="tree", full=True, allow_foreground=False)
                    index = int(re.search(r"([0-9]+) text (?:Value: )?Select this test row", tree.text)[1])
                    statuses.append(app.element(index).click().status)
            print("MIXED " + json.dumps([os.getpid(), statuses]))
        """)
        output = await call(peer, turn, code)
        pid, statuses = json.loads(output.split("MIXED ", 1)[1].splitlines()[0])
        assert statuses == ["dispatched"] * len(ids)
        drivers = await asyncio.to_thread(owned_drivers, pid, driver)
        stage = {"scope": turn.id, "worker": pid, "driverPIDs": sorted(drivers), "targets": list(ids), "samples": []}
        events.append(stage)
        for identifier in ids:
            counts[identifier] += 1
            state = await sample(identifier, lambda s, n=counts[identifier]: s["selections"] == n)
            assert state["down"] == [1] * counts[identifier] and state["selected"] == 1 and state["active"], state
            assert state["activations"] == 1 and not state["deactivations"] and state["titleCommands"] == 0, state
            stage["samples"].append(state)
        return set(drivers)

    def end_reports(turn):
        receipt = turn.cleanup
        assert receipt is not None and not receipt.isError, receipt
        reports = receipt.meta["computer-use"]["activityCleanup"]
        evidence.setdefault("turnCleanup", {})[turn.id] = reports
        return reports

    try:
        for identifier in targets:
            cold = await sample(identifier, lambda state: state["selected"] == -1)
            assert not cold["active"] and cold["activations"] == 0, cold
        async with AsyncExitStack() as stack:
            for peer in peers:
                stack.push_async_callback(peer.close)
            async with peers[0].activity_turn() as main:
                initial_drivers = await click(peers[0], main, first_id, other_id)
                assert len(initial_drivers) == 1
                async with peers[0].activity_turn() as overlapping, peers[1].activity_turn() as external:
                    assert len({main.id, overlapping.id, external.id}) == 3
                    overlap_drivers = await click(peers[0], overlapping, first_id)
                    foreign_drivers = await click(peers[1], external, first_id)
                    partial_drivers = await click(peers[0], main, first_id)
                    # The original client still owns the second app. The other
                    # turn and separate MCP worker each retain their own use.
                    assert initial_drivers < overlap_drivers < partial_drivers
                    assert len(partial_drivers) == 3 and len(foreign_drivers) == 1
                    assert partial_drivers.isdisjoint(foreign_drivers)
                for ended in (overlapping, external):
                    report, = end_reports(ended)
                    assert report["heldByOtherDrivers"] == 1 and report["deactivationsPosted"] == 0
                still_held = await sample(first_id, lambda state: state["active"] and state["deactivations"] == 0)
                evidence["afterOtherScopes"] = still_held
                final_drivers = await click(peers[0], main, other_id)
                assert len(final_drivers) == 2 and initial_drivers.isdisjoint(final_drivers)
            reports = end_reports(main)
            assert len(reports) == 3 and sorted(r["heldByOtherDrivers"] for r in reports) == [0, 0, 2]
            assert sum(r["deactivationsPosted"] for r in reports) == 2
            for worker in {stage["worker"] for stage in events}:
                assert not await asyncio.to_thread(owned_drivers, worker, driver)
        for identifier in targets:
            final = await sample(identifier, lambda state: not state["active"] and state["deactivations"] == 1)
            assert final["selections"] == counts[identifier] and final["down"] == [1] * counts[identifier]
            assert final["selected"] == 1 and final["activations"] == 1 and not final["key"]
            evidence.setdefault("final", {})[identifier] = final
        evidence["passed"] = True
    finally:
        (other_dir / "stop").touch()


async def ordered_default_panel(directory, identifier, config, call, observe, evidence):
    peer = McpConnection(config)
    try:
        async with peer.activity_turn() as turn:
            code = dedent(f"""\
                import re
                from pathlib import Path
                from hashlib import sha256
                from computer_use.paths import native_driver
                app = computer.app({identifier!r})
                tree = app.read(view="tree", full=True, allow_foreground=False).text
                index = int(re.search(r"([0-9]+) text (?:Value: )?Select this test row", tree)[1])
                print(sha256(Path(native_driver()["command"]).read_bytes()).hexdigest(), app.element(index).click().status)
            """)
            assert evidence["sha256"] + " dispatched" in await call(peer, turn, code)
            selected = evidence["selected"] = await observe(lambda state: state["active"] and state["selected"] == 1)
            (directory / "open-panel").touch()
            before = evidence["beforeEnd"] = await observe(lambda state:
                state.get("panelOwnerPID") == selected["pid"] and state.get("panelCGWindowID") == state["panelWindowNumber"]
                and (state["panelOnScreenSamples"] >= 8 or state["panelOffScreenSamples"] >= 30))
            assert before["defaultPanelHidesOnDeactivate"] and before["panelHidesOnDeactivate"]
            assert before["panelLevel"] == before["documentLevel"] == -1 and not before["panelHasParent"]
            assert not before["panelNonactivating"] and before["active"] and not before["deactivations"]
        evidence["cleanup"] = turn.cleanup.meta["computer-use"]["activityCleanup"]
        assert not turn.cleanup.isError, turn.cleanup
        ended = json.loads((directory / "state.json").read_bytes())["uptime"]
        after = evidence["afterEnd"] = await observe(lambda state: state["uptime"] > ended + 0.5)
        assert after["panelCGWindowID"] == before["panelCGWindowID"] and after["panelOwnerPID"] == selected["pid"]
        assert after["selected"] == 1 and after["down"] == [1] and after["selections"] == 1 and after["titleCommands"] == 0
        evidence["initialPanelOnScreen"] = before["panelOnScreen"]
        if before["panelOnScreen"]:
            assert after["panelOnScreen"] and after["panelHidesOnDeactivate"] and not after["deactivations"]
            assert after["panelMissingSamples"] == after["panelUnknownSamples"] == 0
            assert after["panelOnScreenSamples"] > before["panelOnScreenSamples"]
            evidence["preservationVerified"] = True
    finally:
        await peer.close()


async def run(directory, idle_seconds, warm_calls, replace_before_last_close=False, temporary_clients=False, mixed=False, default_panel=False):
    directory.mkdir(parents=True)
    identifier = f"local.computer-use.activity-{uuid4().hex}"
    bundle = build_fixture(directory, "ApplicationActivityProbe", identifier)
    flags = ["--title-command"] if temporary_clients or mixed else ["--replace-selection"] if replace_before_last_close else []
    if default_panel:
        flags = ["--title-command", "--aux-panel", "--titled-panel", "--default-hiding-panel", "--panel-order-front-regardless"]
    await asyncio.to_thread(subprocess.run, ["open", "-gn", bundle, "--args", directory, *flags], check=True)
    config = McpConfig(command=sys.executable, args=("-m", "computer_use_mcp", "--no-allow-global-input"),
                       env={"COMPUTER_USE_MACOS_DRIVER": "parent"})
    driver = Path(native_driver()["command"]).resolve()
    evidence = {"driver": str(driver), "sha256": hashlib.sha256(driver.read_bytes()).hexdigest()}
    read = (
        "import re\nfrom pathlib import Path\nimport hashlib\nfrom computer_use.paths import native_driver\n"
        "from computer_use import Computer\nclient=Computer(allow_global_input=False)\n"
        f"app=client.app({identifier!r})\nobs=app.read(view='tree',full=True,allow_foreground=False)\n"
        r"index=int(re.search(r'(\d+) text (?:Value: )?Select this test row',obs.text)[1])" "\n"
        "print(hashlib.sha256(Path(native_driver()['command']).read_bytes()).hexdigest())"
    )

    async def call(connection, turn, code):
        result = await turn.run(connection.call("computer_use", {"code": code}))
        text = "\n".join(block.text for block in result.content if block.type == "text")
        assert not result.isError, text
        return text

    async def observe(predicate):
        state = await asyncio.to_thread(read_state, directory, predicate)
        assert not state["frontmostSeen"], state
        return state

    try:
        initial = await observe(lambda state: state["selected"] == -1)
        if default_panel:
            evidence["cold"] = initial
            await ordered_default_panel(directory, identifier, config, call, observe, evidence)
            return
        if mixed:
            await mixed_clients(directory, identifier, config, driver, call, evidence)
            return
        if temporary_clients:
            evidence["clientCount"] = temporary_clients
            evidence["initial"] = initial
            evidence["bundleID"] = identifier
            build = await asyncio.to_thread(subprocess.check_output, ["sw_vers", "-buildVersion"], text=True)
            evidence["macOSBuild"] = build.strip()
            assert not initial["active"] and initial["activations"] == initial["deactivations"] == 0, initial
            await closed_clients(directory, identifier, config, driver, call, observe, evidence)
            return
        async with AsyncExitStack() as stack:
            peers = [McpConnection(config), McpConnection(config)]
            for peer in peers:
                stack.push_async_callback(peer.close)
            # End A explicitly while B retains its own turn and worker.
            turns = [await stack.enter_async_context(AsyncExitStack()) for _ in peers]
            a, b = [
                await scope.enter_async_context(peer.activity_turn()) for scope, peer in zip(turns, peers, strict=True)
            ]
            for peer, turn in zip(peers, (a, b), strict=True):
                assert evidence["sha256"] in await call(peer, turn, read)
            for call_index in range(warm_calls + 2):
                if call_index == 2:
                    await asyncio.sleep(idle_seconds)
                if call_index:
                    (directory / "clear").touch()
                    await observe(lambda state: state["selected"] == -1)
                which = 1 if call_index == 1 else 0
                text = await call(peers[which], (a, b)[which], "print(app.element(index).click().status)")
                assert "dispatched" in text, text
                await observe(lambda state, count=call_index + 1: state["selected"] == 1 and state["selections"] == count)
            await turns[0].aclose()
            evidence["first"] = a.cleanup.meta["computer-use"]["activityCleanup"]
            assert evidence["first"][0]["heldByOtherDrivers"] == 1 and evidence["first"][0]["deactivationsPosted"] == 0
            await observe(lambda state: state["key"] and state["active"] and state["deactivations"] == 0)
            if replace_before_last_close:
                (directory / "move-selection").touch()
                evidence["replacement"] = await observe(lambda state: state["selected"] == 0 and state["rowAtOriginalPoint"] == 0)
            await turns[1].aclose()
            evidence["last"] = b.cleanup.meta["computer-use"]["activityCleanup"]
            if replace_before_last_close:
                assert evidence["last"][0]["deactivationsPosted"] == 0
                ended = json.loads((directory / "state.json").read_bytes())["uptime"]
                final = await observe(lambda state: state["uptime"] >= ended + 0.25)
                assert final["selected"] == 0 and final["active"] and final["key"] and final["deactivations"] == 0
            else:
                assert evidence["last"][0]["deactivationsPosted"] == 1
                final = await observe(lambda state: state["deactivations"] == 1 and not state["active"] and not state["key"])
                assert final["selected"] == 1
            assert final["activations"] == 1
            assert final["down"] == [1] * (warm_calls + 2)
            evidence["fixture"] = final
    finally:
        (directory / "stop").touch()
        (directory / "evidence.json").write_text(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--idle-seconds", type=float, default=90)
    parser.add_argument("--warm-calls", type=int, default=20)
    variant = parser.add_mutually_exclusive_group()
    variant.add_argument("--replace-before-last-close", action="store_true")
    variant.add_argument("--temporary-clients", type=int, nargs="?", const=2, metavar="COUNT",
                         help="Close a fresh Computer in each same-turn MCP call (default: 2)")
    variant.add_argument("--mixed-clients", action="store_true", help="Exercise two apps, three overlapping turns and two MCP workers")
    variant.add_argument("--order-default-panel", action="store_true", help="Order a low-level ordinary default-hiding panel before ending the MCP turn")
    args = parser.parse_args()
    if args.temporary_clients is not None and args.temporary_clients < 2:
        parser.error("--temporary-clients needs at least two calls")
    asyncio.run(run(args.directory.resolve(), args.idle_seconds, args.warm_calls, args.replace_before_last_close,
                    args.temporary_clients, args.mixed_clients, args.order_default_panel))
