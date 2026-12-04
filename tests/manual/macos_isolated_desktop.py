# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

r"""Compare the two SaveProbe receivers during a real isolated desktop operation.

With the B endpoint running in its independent Screen Sharing login, use fresh
paths on the same Mac. The B fixture directory must be readable from A.

  B: python tests/manual/macos_isolated_desktop.py receiver /Users/Shared/cu-b-001
  A: python tests/manual/macos_isolated_desktop.py verify --account agent \
         --agent-evidence /Users/Shared/cu-b-001 --local-evidence /tmp/cu-a-001

At A, keep typing the digit 1 into the fixture without using the clipboard
until it closes. For an automated pass, add --simulate-a-typing to verify.
A's focused fixture then sends digit 1 key events within its own application.
Each fixture records only input it receives. The B fixture
exits after five minutes or when its owner creates a file named stop there.

To run the same click, replace and Save business script in either account:
  A: receiver --shared-editor PATH; then editor PATH
  B: receiver PATH; then run editor PATH --account B from A
"""

import argparse
import json
import os
import pwd
import subprocess
import sys
import time
import uuid
from pathlib import Path

from build_save_probe import build


def start_receiver(folder, role, *, simulate_a_typing=False):
    folder.mkdir()
    bundle = folder / "SaveProbe.app"
    build(bundle)
    subprocess.run(["codesign", "--force", "--sign", "-", str(bundle)], check=True)
    args = [str(folder), f"--isolated-{role}"]
    if role == "a" and simulate_a_typing:
        args.append("--simulate-a-typing")
    subprocess.run(["open", "-n", str(bundle), "--args", *args], check=True)


def state(folder, matches=lambda _: True, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        path = folder / "state.json"
        if path.exists():
            observed = json.loads(path.read_bytes())
            if time.monotonic() - observed["uptime"] < 2 and matches(observed):
                return observed
        time.sleep(0.05)
    raise TimeoutError(f"Timed out waiting for receiver state in {folder}")


def events(folder):
    # A concurrent reader can see an incomplete final JSON line.
    lines = (folder / "events.jsonl").read_text().split("\n")[:-1]
    return [json.loads(line) for line in lines]


def require(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def wait_for_physical_key(folder, clicked_at):
    def typed_one(snapshot):
        return snapshot["key"] and any(
            e["kind"] == "key" and e["down"] and e["characters"] == "1"
            and e["fixtureGenerated"] is False and e["active"] and e["uptime"] >= clicked_at
            for e in events(folder)
        )

    started = time.monotonic()
    state(folder, typed_one, timeout=15)
    return started, time.monotonic()


def verify_editor(desktop, folder, uid):
    initial = state(folder, lambda s: s["key"] and s["editorResponder"])
    require(initial["uid"] == folder.stat().st_uid == uid, "Wrong editor receiver account")
    app = desktop.app(str(folder / "SaveProbe.app"))
    app.read()
    field = app.element([{"identifier": "q4-editor"}])
    require(initial["text"] == field.read_text().text == "Q4 initial probe", "Expected a fresh editor")
    before = len(events(folder))
    marker = f"editor-{uuid.uuid4().hex}"
    receipts = {}

    def perform(name, method, *args, **kwargs):
        start = time.monotonic()
        result = method(*args, **kwargs)
        end = time.monotonic()
        receipts[name] = {
            "status": result.status,
            "start": start, "end": end, "elapsedMs": round((end - start) * 1000, 2),
            "attempts": [
                {"route": a.route, "dispatch": a.dispatch, "cleanup": a.cleanup}
                for a in result.impact.attempts
            ] if result.impact else [],
        }
        sys.stderr.write(json.dumps({"action": name, **receipts[name]}) + "\n")

    observed_after = time.monotonic()
    prepared = state(folder, lambda s: s["uptime"] >= observed_after and s["key"] and s["editorResponder"])
    sys.stderr.write(json.dumps({"editorReadyAt": prepared["uptime"], "key": True, "editorResponder": True}) + "\n")
    start = time.monotonic()
    perform("click", field.click)
    perform("replace", field.type_text, marker, replace=True)
    perform("save", app.press_key, "super+s")
    state(folder, lambda s: s["text"] == marker and any(e["kind"] == "save" for e in events(folder)[before:]))
    require((folder / "saved.txt").read_text() == marker, "Saved bytes differ from the replacement text")
    observed = events(folder)[before:]
    clicks = [e for e in observed if e["kind"] == "editorClick"]
    saves = [e for e in observed if e["kind"] == "save"]
    require(len(clicks) == 1 and clicks[0]["count"] == 1, "Receiver expected one editor click")
    require(len(saves) == 1 and saves[0]["text"] == marker, "Receiver expected exactly one Save of this marker")
    require(clicks[0]["uptime"] <= saves[0]["uptime"], "The Save preceded the editor click")
    return {
        "uid": uid, "securitySession": initial["session"], "editorClicks": len(clicks), "saves": len(saves),
        "clickWhileActive": clicks[0]["active"], "saveWhileActive": saves[0]["active"],
        "elapsedMs": round((time.monotonic() - start) * 1000, 2), "actions": receipts,
    }


def portable_editor(folder, account):
    from computer_use import AgentComputer, Computer

    with (AgentComputer(account) if account else Computer()) as desktop:
        if account:
            desktop.start()
        uid = pwd.getpwnam(account).pw_uid if account else os.getuid()
        result = verify_editor(desktop, folder, uid)
        sys.stdout.write(json.dumps({"desktop": "agent_computer" if account else "computer", **result}) + "\n")


def run(account, local, agent, *, simulate_a_typing=False):
    from computer_use import AgentComputer

    expected_b = pwd.getpwnam(account).pw_uid
    b = state(agent)
    require(b["uid"] == agent.stat().st_uid == expected_b != os.getuid(), "Wrong B receiver account")
    with AgentComputer(account) as desktop:
        desktop.start()
        app = desktop.app(str(agent / "SaveProbe.app"))
        app.read()
        editor = app.element([{"identifier": "q4-editor"}])
        require(editor.read_text().text == "Q4 initial probe", "Expected a fresh B editor")
        if simulate_a_typing:
            sys.stderr.write("A's SaveProbe will type 1 within its own focused window.\n")
        else:
            sys.stderr.write("Keep typing 1 in A's SaveProbe window until the fixture closes.\n")
        start_receiver(local, "a", simulate_a_typing=simulate_a_typing)
        try:
            # The human may need to leave the Screen Sharing viewer and locate A's window.
            a = state(local, lambda s: s["key"] and s["text"].startswith("111"), timeout=180)
            require(a["uid"] == os.getuid() and a["session"] != b["session"], "Expected distinct A/B GUI sessions")
            b_start = len(events(agent))
            sdk_intervals = []

            def run_input(method, *args, **kwargs):
                started = time.monotonic()
                result = method(*args, **kwargs)
                sdk_intervals.append((started, time.monotonic()))
                return result

            click = run_input(editor.click)
            state(agent, lambda _: any(e["kind"] == "editorClick" for e in events(agent)[b_start:]))
            clicks = [e for e in events(agent)[b_start:] if e["kind"] == "editorClick"]
            require(
                len(clicks) == 1 and clicks[0]["count"] == 1 and clicks[0]["active"],
                "B editor expected exactly one foreground click",
            )
            coordination = None if simulate_a_typing else wait_for_physical_key(local, clicks[0]["uptime"])
            marker = f"private-{uuid.uuid4().hex}"
            replace = run_input(editor.type_text, marker, replace=True)
            state(agent, lambda s: s["text"] == marker)
            save = run_input(app.press_key, "super+s")
            state(agent, lambda _: any(e["kind"] == "save" for e in events(agent)[b_start:]))
            b_saved = [e for e in events(agent)[b_start:] if e["kind"] == "save"]
            require(
                len(b_saved) == 1 and b_saved[0]["active"] and b_saved[0]["text"] == marker,
                "B expected one foreground Save of the marker",
            )
            require((agent / "saved.txt").read_text() == marker, "Wrong bytes saved in B")
            after = state(local, lambda s: s["uptime"] > b_saved[0]["uptime"])
            a_events = [e for e in events(local) if a["uptime"] < e["uptime"] <= after["uptime"]]
            key_down = [e for e in a_events if e["kind"] == "key" and e["down"]]
            input_mode = "simulated" if simulate_a_typing else "physical"
            role_keys = (e for e in key_down if e["fixtureGenerated"] == simulate_a_typing)
            overlapping = [e for e in role_keys if clicks[0]["uptime"] <= e["uptime"] <= b_saved[0]["uptime"]]
            require(overlapping, f"Expected {input_mode} A input between B's click and Save")
            require(all(e["characters"] == "1" for e in key_down), "A received an unexpected key")
            require(
                not any(e["kind"] in ("mouse", "lostKeyWindow", "appResignedActive", "save") for e in a_events),
                "A received a mouse gesture, lost foreground focus, or received Save",
            )
            require(
                after["text"] == a["text"] + "1" * len(key_down) and after["key"],
                "A editor contents or focus changed unexpectedly",
            )
            require(a["clipboardChanges"] == after["clipboardChanges"], "A clipboard changed")
            b_actions = [e["kind"] for e in events(agent)[b_start:] if e["kind"] in {"editorClick", "save"}]
            require(b_actions == ["editorClick", "save"], "B expected one editor click followed by one Save")
            sys.stdout.write(
                json.dumps(
                    {
                        "click": click.status,
                        "replace": replace.status,
                        "save": save.status,
                        "bEditorClicks": len(clicks),
                        "bSaves": len(b_saved),
                        "bClickToSaveMs": round((b_saved[0]["uptime"] - clicks[0]["uptime"]) * 1000, 2),
                        "bSdkCallsMs": {
                            name: round((end - start) * 1000, 2)
                            for name, (start, end) in zip(("click", "replace", "save"), sdk_intervals, strict=True)
                        },
                        "aTypingMode": input_mode,
                        "aTextLength": len(after["text"]),
                        "aClipboardChangeDelta": after["clipboardChanges"] - a["clipboardChanges"],
                        "aConcurrentKeyDowns": len(overlapping),
                        "aKeyDownsDuringBSdkCalls": sum(
                            any(start <= e["uptime"] <= end for start, end in sdk_intervals) for e in overlapping
                        ),
                        "aKeyDownsDuringCoordination": sum(
                            coordination[0] <= e["uptime"] <= coordination[1] for e in overlapping
                        ) if coordination else 0,
                    }
                )
                + "\n"
            )
        finally:
            (local / "stop").touch()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    receiver = commands.add_parser("receiver")
    receiver.add_argument("evidence", type=Path)
    receiver.add_argument("--shared-editor", action="store_true", help="Create the editable fixture for A's SDK")
    editor = commands.add_parser("editor", help="Run the same single-desktop editor workflow on A or B")
    editor.add_argument("evidence", type=Path)
    editor.add_argument("--account", help="Select B's independent desktop; omission selects A's shared desktop")
    verify = commands.add_parser("verify")
    verify.add_argument("--account", required=True)
    verify.add_argument("--agent-evidence", type=Path, required=True)
    verify.add_argument("--local-evidence", type=Path, required=True)
    verify.add_argument(
        "--simulate-a-typing", action="store_true", help="Generate digit 1 keys inside A's focused fixture"
    )
    args = parser.parse_args()
    if args.command == "receiver":
        start_receiver(args.evidence.resolve(), "shared-editor" if args.shared_editor else "b")
    elif args.command == "editor":
        portable_editor(args.evidence.resolve(), args.account)
    else:
        run(
            args.account, args.local_evidence.resolve(), args.agent_evidence.resolve(),
            simulate_a_typing=args.simulate_a_typing,
        )


if __name__ == "__main__":
    main()
