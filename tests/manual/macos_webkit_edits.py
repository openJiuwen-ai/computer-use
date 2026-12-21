# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check directed WebKit edits against a local page in an isolated macOS desktop.

Run once without a menu and once with --menu in separate output directories.
Use --blocks to test whole-body replacement and insertion at a paragraph boundary.
Use --lines for authored textarea line feeds and rich-text paragraph endings.
Use --characters for fields that automatically advance after the last character.
Use --character-keys to require exact browser keys and check shortcuts after that transfer.
Use --marked for a live Chinese preedit and --marked-commit to require the native compositionend data.
The page records real input recipients, complete field values and submitted forms.
"""

import argparse
import hashlib
import json
import platform
import subprocess
import time
from pathlib import Path
from uuid import uuid4

import computer_use
from background_keyboard_workflow import build_fixture
from computer_use import Computer, ComputerUseError
from computer_use.paths import native_driver
from intent_execution_workflow import read_state

# Field, initial literal, UTF-16 selection, initially focused, input, replace, expected literal.
CASES = [
    ("Destination", "", [0, 0], False, "LakeX", False, "LakeX"),
    ("Destination", "", [0, 0], True, "杭州", False, "杭州"),
    ("Destination", "Seed", [1, 1], False, "LakeX", False, "SLakeXeed"),
    ("Destination", "A🙂Z", [1, 3], False, "中", False, "A中Z"),
    ("Notes", "Seed", [1, 3], False, "LakeX", False, "SLakeXd"),
    ("Notes", "Ae\u0301Z", [1, 3], False, "LakeX", False, "ALakeXZ"),
    ("Notes", "Seed", [1, 3], False, "LakeX", True, "LakeX"),
    ("Notes", "甲🙂乙", [1, 3], True, "填写", True, "填写"),
    ("Notes", "A👩🏼‍💻Z", [1, 8], False, "LakeX", True, "LakeX"),
    ("Notes", "", [0, 0], False, "LakeX", True, "LakeX"),
    ("Destination", "甲👩🏼‍💻乙", [1, 8], False, "Lake海🙂", True, "Lake海🙂"),
    ("Destination", "", [0, 0], False, "Lake海🙂", True, "Lake海🙂"),
]

# Rich-text cases report the actual selected DOM string and save textContent.
# innerText and markup remain separate, including any layout line breaks.
BLOCK_CASES = [
    ("Memo", "leadtail", None, False, "Lake海🙂", True, "Lake海🙂"),
    ("Memo", "leadtail", "", True, "Lake海🙂", True, "Lake海🙂"),
    ("Memo", "leadtail", "", True, "Lake海🙂", False, "leadLake海🙂tail"),
]


def line_cases():
    for value in ["甲🙂\ne\u0301\nab", "lead\n", "\n"]:
        yield ("Notes", value, [0, 0], False, "Lake海🙂", True, "Lake海🙂"), None, None
    for markup, value, selected in [
        ("<p>lead</p><p>tail</p>", "leadtail", "lead\n\ntail"),
        ("<p>lead</p><p>ta<b>il</b></p>", "leadtail", "lead\n\ntail"),
        ("<div>lead</div><div><b>Bold</b>tail</div>", "leadBoldtail", "lead\nBoldtail"),
        ("<div>lead</div><div>tail<br></div>", "leadtail", "lead\ntail"),
        ("<div>lead</div><div>tail</div><div><br></div>", "leadtail", "lead\ntail\n"),
    ]:
        yield ("Memo", value, None, False, "Lake海🙂", True, "Lake海🙂"), markup, selected


def edit_cases(*, blocks, lines, characters, character_keys=False):
    if character_keys:
        for text in ["a", "e", "湖", "é", "🙂", "e\u0301", "👩🏼‍💻", "x🇨🇳", "xe\u0301"]:
            limit = 2 if text.startswith("x") else 1
            yield ("Destination", "", [0, 0], True, text, False, text), None, None, limit
    elif characters:
        for text, limit in [("e\u0301", 1), ("👩🏼‍💻", 1), ("x葛\U000e0100", 2), ("xe\u0301", 2), ("xy", 2)]:
            yield ("Destination", "", [0, 0], True, text, False, text), None, None, limit
        for text, limit in [("x" * 19 + "e\u0301", 20), ("x" * 18 + "👩🏼‍💻", 19)]:
            yield ("Memo", "leadtail", None, False, text, True, text), None, None, limit
    elif lines:
        for case, markup, selected in line_cases():
            yield case, markup, selected, 0
    else:
        for case in BLOCK_CASES if blocks else CASES:
            yield case, None, None, 0


def check_release(text, count, after):
    # These cases send one grapheme or a literal x followed by a grapheme.
    # A correct submission can still leave a key-up shortcut on Reference.
    parts = [text] if count == 1 else [text[0], text[1:]]
    trace = after["keyTrace"]
    assert len(trace) == count * 4, "Missing or repeated keyboard or text event"
    for index, part in enumerate(parts):
        target = "Reference" if index == count - 1 else "Destination"
        down, before, edit, up = trace[4 * index:4 * index + 4]
        assert down[:3] == ["keydown", "Destination", part], "Unexpected key press"
        assert before[:3] == ["beforeinput", "Destination", part], "Unexpected proposed edit"
        assert edit[:3] == ["input", "Destination", part], "Unexpected input"
        assert up[:3] == ["keyup", target, part], "Unexpected key release"
        assert down[3] == up[3], "Physical key changed during the press"
        assert all(event[4] for event in (down, before, edit, up)), "Untrusted key or text event"
    expected = [parts[-1]] if parts[-1] in ("a", "e") else []
    assert after["previews"] == expected, "Unexpected shortcut effect in Reference"


def check_case(case, before, after, *, markup=None, selected=None, advance_at=0):
    field, value, selection, focused, _, replace, expected = case
    original = {"Reference": "LOCK-7", "Destination": "Other", "Notes": "Other"} | {field: value}
    assert before["values"] == original and before["selection"] == selection, "Incorrect starting value or selection"
    assert before["active"] == (field if focused else "Reference"), "Incorrect starting receiver"
    if not focused:
        assert before["referenceSelection"] == [0, len(original["Reference"])], "Neighbor was not selected"
    assert not before["events"] and not before["saves"], "Effects before the SDK operation"
    assert before["initialFront"] > 0 and before["initialFront"] != before["pid"], "No independent foreground"
    assert not after["frontChanges"], "Workspace foreground changed"
    if advance_at:
        assert before.get("advanceAt") == advance_at and before.get("advances") == [], "Wrong auto-advance setup"
        transfer = {"name": field, "value": expected, "active": "Reference"}
        assert after.get("advances") == [transfer], "Focus left the field before the full character arrived"
        if "keyTrace" in before:
            assert before["keyTrace"] == [] and before["previews"] == [], "Keyboard effects before input"
            check_release(expected, advance_at, after)
        if field == "Memo":
            # WebKit renders a trailing break for the enclosing div. It is
            # absent from both the authored text and the submitted value.
            assert before["markup"] == "<div>lead</div><div>tail</div>", "Wrong initial blocks"
            assert before["renderedMemo"] == "lead\ntail\n", "Wrong initial layout"
            assert after["markup"] == f"<div>{expected}</div>", "Unexpected rich-text blocks"
            assert after["renderedMemo"] == expected + "\n", "Unexpected rich-text line break"
    assert after["values"] == original | {field: expected}, "Unexpected field contents"
    assert after["saves"] == [after["values"]], "Wrong, absent or repeated submission"
    assert {event["name"] for event in after["events"]} == {field}, "Unexpected input recipients"
    assert all(event["trusted"] for event in after["events"]), "Synthetic page input"
    # WebKit may emit one event per character. A replay can reach the same
    # final literal twice even when the submitted form still looks correct.
    inputs = [event["value"] for event in after["events"] if event["type"] == "input"]
    assert inputs and inputs[-1] == expected and inputs.count(expected) == 1, "Absent or repeated completed edit"
    first = next((event for event in after["events"] if event["type"] == "beforeinput"), None)
    if field == "Memo":
        expected_range = "lead\ntail" if replace else selection
        if markup:
            assert before["markup"] == markup, "Incorrect rich text setup"
            expected_range = selected
        if not replace:
            assert after["markup"] == "<div>lead</div><div>Lake海🙂tail</div>", "Paragraph boundary changed"
    else:
        expected_range = [0, len(value.encode("utf-16-le")) // 2] if replace else selection
    assert first and first["range"] == expected_range, "Wrong selection at the first edit"


# Native insertion establishes the expected literal and composition lifecycle.
MARKED_CASES = [
    ("native", "caret"),
    ("app", "caret"),
    ("element", "caret"),
    ("app", "selected"),
    ("element", "selected"),
    ("element", "neighbor"),
    ("element", "confirm"),
    ("element", "cancel"),
]


def check_preedit(setup, state):
    neighbor = setup == "neighbor"
    settled = setup in ("confirm", "cancel")
    owner = "Reference" if neighbor else "Destination"
    assert state["initialFront"] > 0 and state["initialFront"] != state["pid"], "No independent foreground"
    assert not state["frontChanges"] and not state["saves"], "Effects before the edit"
    assert state["active"] == state["marked"] == owner, "The intended field does not own a preedit"
    original = {"Reference": "LOCK-7", "Destination": "Seed", "Notes": "Other"}
    original[owner] = "LOCK-7拼音" if neighbor else "拼音" if settled else "S拼音eed"
    assert state["values"] == original, "Preedit value or a neighboring field changed"
    if neighbor:
        assert state["referenceSelection"] == [6, 8] and state["selection"] == [1, 1], "Wrong neighbor selection"
    else:
        selection = [0, 2] if settled else [3, 3] if setup == "caret" else [1, 3]
        assert state["selection"] == selection, "Wrong marked selection"
    assert all(e["name"] == owner and e["trusted"] for e in state["events"]), "Untrusted or misdirected preedit"
    history = [(e["type"], e["text"]) for e in state["events"] if e["type"].startswith("composition")]
    assert history == [("compositionstart", ""), ("compositionupdate", "拼音")], "No genuine preedit"


def check_marked_start(step):
    _, setup = step["case"]
    before = step["before"]
    if setup not in ("confirm", "cancel"):
        check_preedit(setup, before)
        return
    check_preedit(setup, step["preedit"])
    literal = "拼音" if setup == "confirm" else ""
    assert not before["marked"] and before["values"] == step["preedit"]["values"] | {"Destination": literal}
    assert before["selection"] == [len(literal)] * 2 and before["active"] == "Destination"
    assert [e["text"] for e in before["events"] if e["type"] == "compositionend"] == [literal]


def check_marked(step):
    method, setup = step["case"]
    before, observed = step["before"], step["observed"]
    pending = setup not in ("confirm", "cancel")
    expected = {"confirm": "拼音湖", "cancel": "湖"}.get(setup, "S湖eed")
    assert observed["values"] == before["values"] | {"Destination": expected}, "Wrong text or receiver"
    assert not before["saves"] and not observed["saves"] and not observed["frontChanges"], "Unexpected side effect"
    assert not observed["marked"] and observed["events"][: len(before["events"])] == before["events"]
    actions = observed["events"][len(before["events"]) :]
    assert all(e["trusted"] for e in observed["events"]), "Untrusted callback"
    assert not any(e["type"] in ("compositionstart", "compositionupdate") for e in actions)
    edits = [e for e in actions if e["type"] in ("beforeinput", "input")]
    assert edits and all(e["name"] == "Destination" for e in edits), "Unexpected input receiver"
    first = [1, 3] if setup in ("caret", "selected") else before["selection"]
    assert edits[0]["type"] == "beforeinput" and edits[0]["range"] == first, "Wrong range at first edit"
    inputs = [e["value"] for e in edits if e["type"] == "input"]
    assert inputs and inputs[-1] == expected and inputs.count(expected) == 1, "Missing or repeated edit"
    ends = [e for e in actions if e["type"] == "compositionend"]
    assert len(ends) == int(pending) and all(e["name"] == before["marked"] for e in ends)
    if setup == "neighbor":
        assert ends[0]["text"] in ("", "拼音"), "The requested text went to the neighboring composition"
    if setup in ("caret", "selected"):
        step["commit"] = ends[0]["text"] == "湖"
        if method == "native":
            assert step["commit"], "Native control did not commit the original composition"
        elif not step["commit"]:
            assert step["edit"]["status"] == "dispatched", "A value match cannot confirm a composition commit"


def run_marked(computer, app, title, sample, steps, *, strict):
    def state(**command):
        if command:
            ack = sample("Destination", **command)
            assert ack.get("client"), "The native text input client is unavailable"
            time.sleep(0.20)
        return sample("Destination")

    for method, setup in MARKED_CASES:
        step = {"case": (method, setup)}
        steps.append(step)
        try:
            empty = setup in ("confirm", "cancel")
            step["start"] = sample(
                "Destination",
                reset=True,
                value="" if empty else "Seed",
                selection=[0, 0] if empty else [1, 1],
                focused=setup != "neighbor",
                referenceEnd=setup == "neighbor",
            )
            step["tree"] = app.read(view="tree", full=True, allow_foreground=False).text
            windows = computer.list_windows(app_name=title).windows
            (window,) = [row for row in windows if row.title == "WebKit edit probe"]
            step["window"] = window.window_ref
            destination, save = app.element("Destination"), app.element("Save ticket")
            step["preedit"] = state(composition="caret" if setup == "caret" else "mark")
            step["before"] = state(composition=setup) if empty else step["preedit"]
            check_marked_start(step)
            if method == "native":
                state(composition="insert")
            else:
                step["edit"] = dict(
                    app.type_text("湖", window=window.window_ref) if method == "app" else destination.type_text("湖")
                )
            time.sleep(0.35)
            step["observed"] = state()
            check_marked(step)
            step["submit"] = dict(save.click())
            time.sleep(0.35)
            after = step["after"] = state()
            assert after["saves"] == [step["observed"]["values"]] and after["values"] == step["observed"]["values"]
            assert after["events"] == step["observed"]["events"] and not after["frontChanges"]
            if strict:
                assert step.get("commit") is not False, "Exact value, but compositionend did not contain the final text"
        except (AssertionError, ComputerUseError) as exc:
            step["failure"] = str(exc) or type(exc).__name__
            step["final"] = state()
            if step["final"]["marked"]:
                state(composition="cancel")


def run(
    directory, *, menu, build_only, blocks=False, lines=False, characters=False,
    character_keys=False, marked=False, strict=False,
):
    directory.mkdir(parents=True)
    identifier = f"local.computer-use.web-edit-{uuid4().hex}"
    bundle = build_fixture(directory, "WebKitEditProbe", identifier, ui_element=False)
    if build_only:
        return
    driver = Path(native_driver()["command"]).resolve()
    result = {
        "macOS": platform.mac_ver()[0],
        "module": str(Path(computer_use.__file__).resolve()),
        "driver": str(driver),
        "sha256": hashlib.sha256(driver.read_bytes()).hexdigest(),
        "menu": menu,
        "steps": [],
    }

    def sample(field, **setup):
        seq = uuid4().hex
        pending = directory / "command.tmp"
        pending.write_text(json.dumps(dict(seq=seq, field=field, **setup)))
        pending.replace(directory / "command.json")
        return read_state(directory, lambda record: record["seq"] == seq, timeout=10)

    subprocess.run(["open", "-gn", bundle, "--args", directory, *(["--menu"] if menu else [])], check=True)
    try:
        with Computer(allow_global_input=False) as computer:
            app = computer.app(identifier)
            if marked or strict:
                run_marked(computer, app, bundle.stem, sample, result["steps"], strict=strict)
                cases = ()
            else:
                cases = edit_cases(blocks=blocks, lines=lines, characters=characters, character_keys=character_keys)
            for case, markup, selected, limit in cases:
                field, value, selection, focused, text, replace, _ = case
                before = sample(
                    field, reset=True, value=value, selection=selection, focused=focused, markup=markup,
                    advanceAt=limit, traceKeys=character_keys,
                )
                if character_keys:
                    assert before.get("keyTrace") == [], "Missing browser key observer"
                step = {"case": case, "before": before, "advanceAt": limit}
                result["steps"].append(step)
                try:
                    step["tree"] = app.read(view="tree", full=True, allow_foreground=False).text
                    if (characters or character_keys) and field == "Destination":
                        windows = computer.list_windows(app_name=bundle.stem).windows
                        (window,) = [row for row in windows if row.title == "WebKit edit probe"]
                        step["window"] = window.window_ref
                        target, options = app, {"window": window.window_ref}
                    else:
                        target, options = app.element(field), {"replace": replace}
                    save = app.element("Save ticket")
                    started = time.monotonic()
                    step["edit"] = dict(target.type_text(text, **options))
                    step["edit_ms"] = round((time.monotonic() - started) * 1000, 1)
                    step["submit"] = dict(save.click())
                except ComputerUseError as exc:
                    step["failure"] = f"{exc.code} {exc.detail}"
                # Leave time for late callbacks or duplicate submissions.
                time.sleep(0.35)
                step["after"] = sample(field)
                try:
                    check_case(case, before, step["after"], markup=markup, selected=selected, advance_at=limit)
                except AssertionError as exc:
                    step.setdefault("failure", str(exc))
        failures = [step["case"] for step in result["steps"] if "failure" in step]
        assert not failures, failures
    finally:
        (directory / "stop").touch()
        (directory / "result.json").write_text(json.dumps(result, default=dict, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--menu", action="store_true")
    parser.add_argument("--build-only", action="store_true")
    cases = parser.add_mutually_exclusive_group()
    cases.add_argument("--blocks", action="store_true")
    cases.add_argument("--lines", action="store_true")
    cases.add_argument("--characters", action="store_true")
    cases.add_argument("--character-keys", action="store_true")
    cases.add_argument("--marked", action="store_true")
    cases.add_argument("--marked-commit", action="store_true")
    args = parser.parse_args()
    run(
        args.directory.resolve(),
        menu=args.menu,
        build_only=args.build_only,
        blocks=args.blocks,
        lines=args.lines,
        characters=args.characters,
        character_keys=args.character_keys,
        marked=args.marked,
        strict=args.marked_commit,
    )
