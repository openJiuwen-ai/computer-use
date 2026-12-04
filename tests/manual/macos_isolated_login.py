# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""From A, start a logged-out B, then exercise two independent SDK processes."""

import argparse
import hashlib
import json
import multiprocessing
import os
import plistlib
import pwd
import subprocess
import sys
import time
import traceback
import uuid
from pathlib import Path

from build_save_probe import build
from computer_use import AgentComputer
from computer_use.native import isolated_endpoint, isolated_screen_sharing
from macos_isolated_desktop import events, state


def identity(computer):
    hello = computer._controller.transport._hello
    return {"sdkPID": os.getpid(), "driverSession": hello["session"], **hello["isolatedDesktop"]}


def write_and_save(app, field, directory, marker):
    click = field.click()
    write = field.type_text(marker, replace=True)
    save = app.press_key("super+s")
    received = state(directory, lambda row: row["text"] == marker and any(
        entry["kind"] == "save" and entry["text"] == marker for entry in events(directory)
    ))
    if (directory / "saved.txt").read_text() != marker:
        raise RuntimeError("The receiver did not save the expected text")
    return {"marker": marker, "uid": received["uid"], "securitySession": received["session"],
            "actions": [r.status for r in (click, write, save)]}


def second_client(account, bundle, evidence, pipe):
    try:
        with AgentComputer(account) as computer:
            computer.start()
            app = computer.app(str(bundle))
            app.read()
            field = app.element([{"identifier": "q4-editor"}])
            pipe.send(identity(computer))
            while (marker := pipe.recv()) is not None:
                before = field.read_text().text
                pipe.send({**write_and_save(app, field, evidence, marker), "before": before, **identity(computer)})
    except Exception:
        pipe.send({"error": traceback.format_exc()})
        raise
    finally:
        pipe.close()


def receive(pipe):
    if not pipe.poll(75):
        raise TimeoutError("Second SDK did not respond")
    reply = pipe.recv()
    if "error" in reply:
        raise RuntimeError(reply["error"])
    return reply


def run(account, output):
    user = pwd.getpwnam(account)
    client = isolated_screen_sharing._client()
    if client is None or user.pw_uid in (0, os.getuid()):
        raise RuntimeError("Configure the menu-bar connector and choose a separate B account")

    def connector():
        return json.loads(subprocess.check_output([str(client), "status"], timeout=10))

    users = plistlib.loads(subprocess.check_output(["/usr/sbin/ioreg", "-a", "-l", "-d1"]))["IOConsoleUsers"]
    initial = connector()
    if any(row.get("kCGSSessionUserIDKey") == user.pw_uid for row in users) or initial["state"] != "disconnected":
        raise RuntimeError("Log out B normally and wait for the menu-bar connection to end first")

    output.mkdir(mode=0o755)
    output.chmod(0o755)
    evidence = output / "receiver"
    evidence.mkdir()
    subprocess.run(["/bin/chmod", "+a", f"user:{user.pw_name} allow list,search,add_file,delete_child",
                    str(evidence)], check=True)
    bundle = output / "LoginProbe.app"
    build(bundle)
    info = bundle / "Contents/Info.plist"
    metadata = plistlib.loads(info.read_bytes())
    metadata.update(CFBundleIdentifier=f"local.openjiuwen.loginprobe.{uuid.uuid4().hex}",
                    SaveProbeEvidence=str(evidence), SaveProbeRole="--isolated-b")
    info.write_bytes(plistlib.dumps(metadata))
    subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", str(bundle)], check=True)
    context = multiprocessing.get_context("spawn")
    parent, child = context.Pipe()
    second = context.Process(target=second_client, args=(account, bundle, evidence, child))
    report = {"initialConnector": initial, "initialGUIUsers": [r["kCGSSessionUserIDKey"] for r in users]}
    try:
        with AgentComputer(account) as first:
            started = time.monotonic()
            first.start()
            report.update(startSeconds=round(time.monotonic() - started, 3), first=identity(first))
            connected = connector()
            report["connector"] = connected
            session = isolated_endpoint.current_login(user.pw_uid)
            if report["first"]["securitySession"] != session or connected["account"] != user.pw_name:
                raise RuntimeError("The SDK or the connector selected a different login")
            app = first.app(str(bundle))
            app.read()
            field = app.element([{"identifier": "q4-editor"}])
            row = state(evidence)
            if (row["uid"], row["session"]) != (user.pw_uid, session):
                raise RuntimeError("Editor started in the wrong GUI login")
            second.start()
            child.close()
            other = report["second"] = receive(parent)
            if (other["sdkPID"] == os.getpid() or other["driverSession"] == report["first"]["driverSession"]
                    or (other["uid"], other["securitySession"]) != (user.pw_uid, session)):
                raise RuntimeError("Expected two distinct SDK processes and drivers in the same B login")
            one = report["firstWrite"] = write_and_save(app, field, evidence, "first-" + uuid.uuid4().hex)
            parent.send("second-" + uuid.uuid4().hex)
            two = report["secondWrite"] = receive(parent)
            if two["before"] != one["marker"]:
                raise RuntimeError("Second client did not see the first client's saved text")
        parent.send("survived-" + uuid.uuid4().hex)
        final = report["afterFirstClose"] = receive(parent)
        if final["driverSession"] != other["driverSession"] or final["before"] != two["marker"]:
            raise RuntimeError("Second client lost its original driver or editor when the first closed")
        parent.send(None)
        second.join(10)
        if second.exitcode != 0:
            raise RuntimeError("Second client failed to close")
        report["afterBothClose"] = connector()
        if report["afterBothClose"] != connected:
            raise RuntimeError("Closing SDK clients changed the menu-bar connection")
        report["saves"] = [e["text"] for e in events(evidence) if e["kind"] == "save"]
        if report["saves"] != [one["marker"], two["marker"], final["marker"]]:
            raise RuntimeError("Unexpected or repeated editor save")
        report["sdkSourceSHA256"] = hashlib.sha256(Path(isolated_endpoint.__file__).read_bytes()).hexdigest()
    finally:
        (evidence / "stop").touch()
        parent.close()
        child.close()
        if second.pid is not None and second.is_alive():
            second.terminate()
            second.join(5)
        (output / "result.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--account", required=True)
    args.add_argument("--output", type=Path, required=True, help="New path under /Users/Shared accessible to A and B")
    options = args.parse_args()
    sys.stdout.write(json.dumps(run(options.account, options.output.resolve()), indent=2) + "\n")
