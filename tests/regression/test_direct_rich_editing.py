# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Replacement, reference and receiver checks for Chromium editing hosts."""

import asyncio
import re

import pytest
from computer_use_browser.backends.cdp.driver import DirectDriver
from computer_use_browser.chrome import chrome_binary

PAGE = """
<div id="editor" contenteditable><p id="inside">Draft <b>original</b></p></div>
<div id="plain" contenteditable="plaintext-only" role="textbox" aria-label="Notes">abc</div>
<div id="readonly" contenteditable="true" aria-readonly="true">do not change</div>
<div id="protected" contenteditable="true" autocomplete="one-time-code">secret</div>
<div id="other" contenteditable="true" onfocus="decoy.focus()">unchanged</div>
<div id="invalidated" contenteditable onfocus="this.contentEditable='false'">unchanged</div>
<input id="redirect" onfocus="decoy.focus()">
<input id="decoy" value="untouched">
<output id="count">0</output>
"""


async def _exercise(callback):
    pytest.importorskip("websockets", minversion="15")
    try:
        chrome_binary(None)
    except FileNotFoundError:
        pytest.skip("Chrome not available")
    driver = DirectDriver()
    await driver.start(headless=True)
    try:
        await driver._tab.session.send(
            "Runtime.evaluate",
            {
                "expression": f"""document.body.innerHTML = {PAGE!r};
            document.addEventListener("input", e => {{
                if (e.isTrusted) count.textContent = 1 + Number(count.textContent);
            }})"""
            },
        )
        await callback(driver)
    finally:
        await driver.close()


def _selector(selector):
    return {"by": "selector", "query": selector}


async def _locate(driver, selector):
    result = await driver.perform({"kind": "locate", "target": _selector(selector)}, 5000)
    assert result["status"] == "ok", result
    return result["value"]


def test_numbered_generic_editor_replaces_all_without_exposing_draft():
    async def run(driver):
        snap = (await driver.perform({"kind": "snapshot"}, 5000))["value"]
        assert "Draft" not in snap["text"]
        editor = re.search(r"\[(e\d+)\] generic \[editable\]", snap["text"])
        assert editor, snap["text"]
        ref = {"by": "ref", "ref": editor[1], "snapshotId": snap["snapshotId"]}
        text = "Sunday 去图书馆 📖"
        receipt = await driver.perform({"kind": "type", "target": ref, "text": text}, 5000)
        assert receipt["dispatch"] == "dispatched" and receipt["status"] == "ok", receipt
        assert (await _locate(driver, "#editor"))["text"] == text
        assert (await _locate(driver, "#count"))["text"] == "1"
        assert text not in (await driver.perform({"kind": "snapshot"}, 5000))["value"]["text"]

    asyncio.run(_exercise(run))


def test_plaintext_and_rich_receivers_are_guarded_before_one_write():
    async def run(driver):
        for selector, reason in (
            ("#inside", "target_not_editable"),
            ("#readonly", "target_not_editable"),
            ("#protected", "requires_user_input"),
            ("#other", "focus_changed"),
            ("#redirect", "focus_changed"),
            ("#invalidated", "target_not_editable"),
            ("[contenteditable]", "target_not_unique"),
        ):
            action = {"kind": "type", "target": _selector(selector), "text": "wrong"}
            refused = await driver.perform(action, 5000)
            assert refused["dispatch"] == "notDispatched" and refused["reason"] == reason, (selector, refused)
        assert (await _locate(driver, "#protected"))["text"] == ""
        assert (await _locate(driver, "#decoy"))["value"] == "untouched"
        assert (await _locate(driver, "#editor"))["text"] == "Draft original"
        assert (await _locate(driver, "#count"))["text"] == "0"
        action = {"kind": "type", "target": {"by": "role", "role": "textbox", "name": "Notes"}, "text": "New <b>"}
        receipt = await driver.perform(action, 5000)
        assert receipt["dispatch"] == "dispatched" and receipt["status"] == "ok", receipt
        assert (await _locate(driver, "#plain"))["text"] == "New <b>"
        assert (await _locate(driver, "#count"))["text"] == "1"

    asyncio.run(_exercise(run))


def test_losing_a_selection_or_cancelling_before_input_never_replays(monkeypatch):
    async def run(driver):
        session = driver._tab.session
        issue = session.send

        async def evaluate(expression):
            return (await issue("Runtime.evaluate", {"expression": expression}))["result"].get("value")

        # Model a rich editor changing its selection after preparation. No tab
        # switch is needed to exercise the write boundary or cancellation.
        action = {"kind": "type", "target": _selector("#editor"), "text": "test"}
        writes, selections, focus_changes = [], [], []
        mode = "collapse"

        async def observe(method, params=None):
            if method == "Input.insertText":
                writes.append(params)
            if method == "Emulation.setFocusEmulationEnabled":
                focus_changes.append(params["enabled"])
            result = await issue(method, params)
            arguments = params.get("arguments", ()) if method == "Runtime.callFunctionOn" else ()
            if len(arguments) > 1 and arguments[1].get("value") == "select":
                selections.append(mode)
                if mode == "collapse":
                    await evaluate("getSelection().collapse(editor, 0)")
                if mode == "normalize":
                    await evaluate("getSelection().setBaseAndExtent(inside,0,inside.lastChild.firstChild,8)")
            return result

        def cancel_after_selection():
            if selections and selections[-1] == "cancel":
                raise asyncio.CancelledError

        monkeypatch.setattr(session, "send", observe)
        partial = await driver.perform(action, 5000)
        assert partial["reason"] == "selection_changed" and partial["dispatch"] == "notDispatched", partial
        mode = "cancel"
        cancelled = await driver.perform(action, 5000, checkpoint=cancel_after_selection)
        assert cancelled["reason"] == "cancelled" and cancelled["dispatch"] == "notDispatched", cancelled
        assert not writes and await evaluate("editor.innerText") == "Draft original"
        mode = "normalize"
        receipt = await driver.perform(action, 5000)
        assert receipt["status"] == "ok" and receipt["dispatch"] == "dispatched", receipt
        assert writes == [{"text": "test"}] and await evaluate("editor.innerText") == "test"
        assert focus_changes == [True, False] * (len(focus_changes) // 2)

    asyncio.run(_exercise(run))
