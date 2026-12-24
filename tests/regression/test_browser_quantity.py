# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A numbered quantity control is replaced once, and changes must be confirmed."""

import re

import pytest
from computer_use.browser import BrowserSession
from computer_use_browser.chrome import chrome_binary


def _eval(session, expression):
    async def run():
        reply = await session._adapter._tab.session.send(
            "Runtime.evaluate", {"expression": expression, "returnByValue": True}
        )
        assert "exceptionDetails" not in reply
        return reply["result"].get("value")

    return session._computer._executor.run(run)


@pytest.fixture
def page():
    pytest.importorskip("websockets", minversion="15")
    try:
        chrome_binary(None)
    except FileNotFoundError:
        pytest.skip("requires Chrome")
    with BrowserSession(headless=True, backend="cdp") as sdk:
        assert sdk.perform({"kind": "snapshot"}, timeout_ms=30000)["status"] == "ok"
        _eval(sdk, """{
            document.body.innerHTML = '<input type="number" id="qty" aria-label="Quantity" value="11">';
            window.values = [];
            document.addEventListener("input", e => values.push(e.target.value));
        }""")
        view = sdk.perform({"kind": "snapshot"})["value"]
        ref = re.search(r"\[(e\d+)\] spinbutton Quantity", view["text"])
        assert ref
        yield sdk, {"targetId": view["targetId"], "documentId": view["documentId"],
                    "target": {"by": "ref", "ref": ref[1], "snapshotId": view["snapshotId"]}}


def test_replace_read_and_duplicate(page):
    sdk, target = page
    _eval(sdk, "qty.name='shopping-quantity'")
    action = {**target, "kind": "type", "text": "2"}
    result = sdk.perform(action)
    assert result["status"] == "ok" and result["attempts"][-1]["dispatch"] == "dispatched", result
    assert result["value"] == {"verifiedQuantity": "2"}
    assert sdk.perform({**target, "kind": "locate"})["value"]["value"] == "2"
    duplicate = sdk.perform(action)
    assert duplicate["reason"] == "value_already_set"
    assert duplicate["attempts"][-1]["dispatch"] == "notDispatched"
    assert _eval(sdk, "values") == ["2"]


def test_reject_invalid_or_protected_number(page):
    sdk, target = page
    _eval(sdk, "qty.min='3'; qty.max='15'; qty.step='2'")
    for text in ("0", "-1", "1.5", "+3", "3e0", "03", "12", "17", "1", "3x"):
        result = sdk.perform({**target, "kind": "type", "text": text})
        assert result["reason"] == "invalid_quantity", result
        assert result["attempts"][-1]["dispatch"] == "notDispatched"
    action = {**target, "kind": "type", "text": "3"}
    assert sdk.perform({**action, "entry": "keys"})["reason"] == "unsupported_key_entry"
    _eval(sdk, "qty.removeAttribute('min'); qty.removeAttribute('max')")
    assert sdk.perform({**action, "text": "2"})["reason"] == "invalid_quantity"
    assert sdk.perform({**action, "text": "10001"})["reason"] == "invalid_quantity"
    _eval(sdk, "qty.name='pin'")
    assert sdk.perform(action)["reason"] == "requires_user_input"
    _eval(sdk, "qty.name=''; qty.autocomplete='one-time-code'")
    assert sdk.perform(action)["reason"] == "requires_user_input"
    assert sdk.perform({**target, "kind": "locate"})["value"]["value"] is None
    assert _eval(sdk, "[qty.value, values]") == ["11", []]


def test_page_rewriting_quantity_cannot_trigger_retry(page):
    sdk, target = page
    _eval(sdk, "qty.oninput = () => {qty.value='8'}; undefined")
    result = sdk.perform({**target, "kind": "type", "text": "2"})
    assert result["status"] == "unknown" and result["reason"] == "quantity_mismatch", result
    assert len(result["attempts"]) == 1 and result["attempts"][0]["dispatch"] == "unknown"
    assert "continuation" not in result
    replay = sdk.perform({**target, "kind": "type", "text": "2", "actionId": "retry"})
    assert replay["reason"] == "unresolved_write" and replay["attempts"] == []
    assert _eval(sdk, "[qty.value, values.length]") == ["8", 1]


def test_recheck_constraints_after_focus(page):
    sdk, target = page
    _eval(sdk, "qty.onfocus = () => {qty.max='2'}; undefined")
    result = sdk.perform({**target, "kind": "type", "text": "3"})
    assert result["reason"] == "invalid_quantity"
    assert result["attempts"][-1]["dispatch"] == "notDispatched"
    assert _eval(sdk, "[qty.value, values]") == ["11", []]
