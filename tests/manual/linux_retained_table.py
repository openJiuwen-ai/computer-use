# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Public GTK table input cases for linux_click_recovery.py's isolated desktop."""

import json
import re
import subprocess
import time
from pathlib import Path
from unittest.mock import patch

from computer_use.client.factory import native_computer
from computer_use.errors import ComputerUseError
from computer_use.native.connection import Connection
from computer_use.native.contracts import HostPolicy
from computer_use.native.transport import ConnectionPort

PROVIDER = Path(__file__).resolve().parent / "fixtures/linux_retained_workbooks.py"
TITLE = "Retained workbook"


def state(path, predicate):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if path.exists():
            value = json.loads(path.read_bytes())
            if predicate(value):
                return value
        time.sleep(0.02)
    raise AssertionError(f"GTK workbook did not reach requested state: {path}")


def run_table(directory, python, removed):
    directory.mkdir()
    state_path = directory / "state.json"
    provider = subprocess.Popen([python, str(PROVIDER)], cwd=directory)
    commands = []

    class ObservedConnection(Connection):
        async def request(self, method, params, *args, **kwargs):
            result = await super().request(method, params, *args, **kwargs)
            if method == "execute":
                command = params["command"]
                commands.append(
                    {"command": command["kind"], "target": command["target"], "dispatch": result["dispatch"]}
                )
            return result

    try:
        state(state_path, lambda s: bool(s["values"]))
        connection = ObservedConnection(lambda: None, driver={"command": python, "args": ["-m", "computer_use_linux"]})
        with native_computer(ConnectionPort(connection, HostPolicy(allow_global_input=True))) as computer:
            app = computer.app(PROVIDER.name)

            def observed_windows(title):
                # Linux publishes selectable windows in the public App tree.
                text = str(app.read(view="tree"))
                return [
                    int(ref)
                    for ref in re.findall(r"^Window (\d+): " + re.escape(json.dumps(title)), text, re.MULTILINE)
                ]

            (ref,) = observed_windows(f"{TITLE} original")
            app.read(window=ref)
            field = app.element("B2", window=ref)
            (directory / "same-titles").touch()
            before = state(state_path, lambda s: s["sameTitles"])
            matches = observed_windows(TITLE)
            assert len(set(matches)) == 2 and ref in matches, matches
            report = {"sameTitleRefs": matches, "originalWindowRef": ref, "before": before, "nativeSteps": commands}
            if removed:
                (directory / "remove-original").touch()
                state(state_path, lambda s: s["originalClosed"])
                try:
                    field.click()
                except ComputerUseError as error:
                    report["rejection"] = {"code": error.code, "effect": error.effect}
                    assert (error.code, error.effect) == ("stale_target", "none"), report
                else:
                    raise AssertionError("The SDK accepted a click on a removed workbook")
            else:
                directory_reader = computer._controller.reader.directory
                normal = directory_reader.scoped_surfaces
                root = field._snapshot["binding"].root_window
                omissions = []

                async def omit_first(*args, **kwargs):
                    reply = await normal(*args, **kwargs)
                    if not omissions and any(win["window"] == root for win in reply["surfaces"]):
                        omissions.append(root)
                        return dict(
                            reply,
                            surfaces=[win for win in reply["surfaces"] if win["window"] != root],
                            rootDiscoveryComplete=False,
                            stopReasons=["Injected one incomplete workbook directory"],
                        )
                    return reply

                with patch.object(directory_reader, "scoped_surfaces", omit_first):
                    clicked = field.click()
                assert omissions == [root]
                typed = field.type_text("X")
                submitted = field.press_key("Return")
                report.update(omitted=omissions, outcomes=[r.status for r in (clicked, typed, submitted)])
                state(state_path, lambda s: any(e["event"] == "commit" for e in s["events"]["original"]))
            final = state(state_path, lambda _s: True)
            report["final"] = final
            assert not final["events"]["sibling"] and final["values"]["sibling"] == before["values"]["sibling"]
            expected = (
                []
                if removed
                else [
                    {"cell": "B2", "event": "down"},
                    {"cell": "B2", "event": "up"},
                    {"cell": "B2", "event": "changed", "value": "X"},
                    {"cell": "B2", "event": "commit", "value": "X"},
                ]
            )
            assert final["events"]["original"] == expected, report
            values = dict(before["values"]["original"])
            if not removed:
                values["B2"] = "X"
            assert final["values"]["original"] == values, report
            return report
    finally:
        provider.terminate()
        provider.wait(timeout=5)


def retained_tables(directory, python):
    return {name: run_table(directory / name, python, removed=name == "removed") for name in ("retained", "removed")}
