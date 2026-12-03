# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Verify a retained Windows table cell through directory omission or same-title window replacement."""

import argparse
import json
import time
import uuid
from pathlib import Path
from unittest.mock import patch

from computer_use import Computer, ComputerUseError
from intent_execution_workflow import published_window, read_state, start_windows_fixture


def run(output, case):
    output.mkdir(parents=True)
    title = "Retained workbook " + uuid.uuid4().hex
    process = start_windows_fixture(output, title)
    evidence = {}
    try:
        read_state(output, lambda _: True, timeout=15)
        with Computer(allow_global_input=True) as computer:
            app = computer.app("IntentWorkflowProbe")
            initial = str(app.read().text)
            original = published_window(initial, title + " target")
            sibling = published_window(initial, title + " sibling")
            assert original != sibling
            app.read(window=original)
            field = app.element("B2", window=original)
            (output / "match-titles").touch()
            before = read_state(output, lambda state: state["sameTitles"])
            evidence.update(original=original, sibling=sibling, before=before)
            if case == "removed":
                (output / "replace-original").touch()
                read_state(output, lambda state: state["replaced"])
                try:
                    field.click()
                except ComputerUseError as exc:
                    evidence["rejection"] = {"code": exc.code, "effect": exc.effect}
                    assert (exc.code, exc.effect) == ("stale_target", "none"), exc
                else:
                    raise AssertionError("same-title replacement accepted the old element")
            else:
                directory = computer._controller.reader.directory
                scoped_surfaces = directory.scoped_surfaces
                binding = field._snapshot["binding"].root_window
                omitted = []
                evidence["omitted"] = omitted

                async def omit_once(*args, **kwargs):
                    facts = await scoped_surfaces(*args, **kwargs)
                    published = facts["surfaces"]
                    if not omitted and any(item["window"] == binding for item in published):
                        omitted.append(binding)
                        return dict(facts, surfaces=[item for item in published if item["window"] != binding],
                                    rootDiscoveryComplete=False, stopReasons=["Transient missing window"])
                    return facts

                with patch.object(directory, "scoped_surfaces", omit_once):
                    result = field.click()
                evidence["click"] = json.loads(json.dumps(result.impact, default=dict))
                assert omitted == [binding] and len(result.impact["attempts"]) == 1
                field.type_text("X")
                field.press_key("Return")
                read_state(output, lambda state: "commit B2" in state["target"]["events"])
            time.sleep(0.2)  # Count queued UI events after command completion, including any wrong-target input.
            after = read_state(output, lambda _: True)
            evidence["after"] = after
            assert after["targetDowns"] == (["B2"] if case == "retained" else [])
            assert after["siblingDowns"] == [] and after["sibling"] == before["sibling"]
            assert after["target"]["A1"] == before["target"]["A1"]
            assert after["target"]["B2"] == ("X" if case == "retained" else "")
            assert after["target"]["events"] == (["B2=X", "commit B2"] if case == "retained" else [])
    finally:
        if (output / "state.json").exists():
            evidence["actual"] = read_state(output, lambda _: True)
        (output / "result.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
        (output / "stop").touch()
        process.wait(10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("case", choices=["retained", "removed"])
    args = parser.parse_args()
    run(args.output.resolve(), args.case)
