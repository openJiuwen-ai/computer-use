# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""CDP controls shared by numbered references and direct Chromium locators."""

from __future__ import annotations

import asyncio
from time import monotonic

from .backends.cdp.pixels import click
from .disclosure import DISCLOSURE, wait_for_disclosure
from .protocols import Attempt, Rejected

# Use one predicate for reads and writes, whether the model selected a locator
# or a numbered AX reference. A numeric input can be a PIN as well as a quantity.
IS_PROTECTED_FIELD = """el => {
    const sensitiveName = /otp|password|passcode|(^|[^a-z])pin([^a-z]|$)|cvv|cvc|card[-_ ]?number|phone|验证码|密码|卡号|手机号/i;
    const sensitiveNumber = el instanceof HTMLInputElement && el.type === "number" && (
        getComputedStyle(el).webkitTextSecurity !== "none" ||
        [el.id, el.name, el.placeholder, el.getAttribute("aria-label"),
         ...Array.from(el.labels || [], label => label.textContent)].some(
            name => sensitiveName.test(name) || /(?:pin|security|verification)[-_ ]?code/i.test(name)));
    return sensitiveNumber || ["password","file","tel","hidden"].includes(el.type)
        || /one-time-code|password|cc-|tel/i.test(el.getAttribute("autocomplete") || "")
        || (el.isContentEditable && getComputedStyle(el).webkitTextSecurity !== "none");
}"""

# Keep the last focus, editable state, geometry and receiver checks together
# in an isolated world. A page can override elementFromPoint in its own world.
_INSPECT = """function(kind, stage, within, prefix, keys, picker) {
    const el = this;
    if (!(el instanceof Element) || !el.isConnected || el.ownerDocument !== document)
        return {reason:"stale_ref"};
    // aria-owns can link an unrelated button outside the requested region.
    // Recheck actual ancestry before scrolling and just before dispatch.
    if (within) {
        let region = el.parentElement || el.getRootNode().host;
        while (region && region.getAttribute("aria-label") !== within)
            region = region.parentElement || region.getRootNode().host;
        if (!region) return {reason:"target_outside_region"};
    }
    const quantity = el instanceof HTMLInputElement && el.type === "number";
    const protectedField = (isProtectedField)(el);
    if (kind === "locate" || kind === "waitFor") {
        if (kind === "waitFor" && !el.checkVisibility({visibilityProperty:true}))
            return {reason:"target_not_visible"};
        const {x,y,width,height} = el.getBoundingClientRect();
        return {
            text: protectedField ? "" : (el.innerText || "").slice(0,8192),
            value: protectedField ? null : (el.value ?? null),
            bounds: {x,y,width,height}
        };
    }
    if (stage === "readback") {
        if (!quantity || protectedField || el.value !== prefix || !el.validity.valid)
            return {reason:"quantity_mismatch"};
        return {verifiedQuantity:el.value};
    }
    if (el.closest(':disabled,[inert],[aria-disabled="true" i]'))
        return {reason:"target_disabled"};
    if (!el.checkVisibility({opacityProperty:true,visibilityProperty:true}))
        return {reason:"target_not_visible"};
    // isContentEditable is inherited. Selecting an arbitrary paragraph can
    // redirect typing to its parent, replacing material outside the request.
    const editor = el.isContentEditable && !el.parentElement?.isContentEditable;
    if (kind === "type") {
        if (protectedField) return {reason:"requires_user_input"};
        if (quantity) {
            if (keys) return {reason:"unsupported_key_entry"};
            if (typeof prefix !== "string" || !/^[1-9][0-9]{0,3}$/.test(prefix))
                return {reason:"invalid_quantity"};
            // A detached, ordinary input reproduces Chromium's step base
            // (min or the original value attribute), without touching the page.
            const mirror = document.createElement("input");
            mirror.type = "number";
            for (const attr of ["min", "max", "step", "value"])
                if (el.hasAttribute(attr)) mirror.setAttribute(attr, el.getAttribute(attr));
            mirror.value = prefix;
            if (!mirror.validity.valid) return {reason:"invalid_quantity"};
            if (el.validity.badInput) return {reason:"input_changed"};
        }
        if (el.readOnly || el.matches('[aria-readonly="true" i]') ||
            !(editor || quantity || el instanceof HTMLTextAreaElement || (el instanceof HTMLInputElement &&
              ["text", "url", "search", "email"].includes(el.type))))
            return {reason:"target_not_editable"};
    }
    if (kind === "type" && stage === "prepare" && !keys && !editor && prefix && el.value === prefix)
        return {reason:"value_already_set"};
    if (keys && stage === "prepare") {
        if (editor || !(el instanceof HTMLTextAreaElement || ["text","search","url"].includes(el.type)))
            return {reason:"unsupported_key_entry"};
        if (el.value !== "") return {reason:"input_changed"};
    }
    const disclosure = kind === "click" ? (inspectDisclosure)(el) : null;
    if (stage === "readiness") return {disclosure};
    if (stage === "prepare") {
        const before = kind === "click" && el.getBoundingClientRect();
        el.scrollIntoView({block:"nearest",inline:"nearest",behavior:"instant"});
        if (!before) return {quantity};
        const after = el.getBoundingClientRect();
        return {disclosure, moved: before.top !== after.top || before.left !== after.left};
    }
    const viewport = window.visualViewport;
    if (!viewport || viewport.scale !== 1 || viewport.offsetLeft || viewport.offsetTop)
        return {reason:"unsupported_viewport"};
    const r = el.getBoundingClientRect();
    const left = Math.max(0,r.left), right = Math.min(innerWidth,r.right);
    const top = Math.max(0,r.top), bottom = Math.min(innerHeight,r.bottom);
    const loading = kind === "click" && (stage === "afterScroll" ||
        (stage === "input" && document.readyState === "interactive"));
    if (left >= right || top >= bottom) return {reason:"target_not_visible", loading};
    const x = Math.floor((left + right) / 2), y = Math.floor((top + bottom) / 2);
    let hit = document.elementFromPoint(x,y);
    while (hit && hit.shadowRoot) {
        const inner = hit.shadowRoot.elementFromPoint(x,y);
        if (!inner || inner === hit) break;
        hit = inner;
    }
    if (picker && kind === "click") {
        // Bind the exact target, not an arbitrary button on a page that also contains a file field.
        const field = 'input[type="file" i]';
        const label = el.closest('label')?.control;
        const proxy = el.matches('a, [role=button], button[type=button]');
        const inputs = [...document.querySelectorAll(field)];
        const related = inputs.filter(input => {
            if (input === el || input === label || el.contains(input)) return true;
            if (!proxy || !el.parentElement?.contains(input)) return false;
            // Plupload-style proxy, with one same-sized file input under the visible button.
            const box = input.getBoundingClientRect();
            return ['left','top','right','bottom'].every(edge => Math.abs(r[edge]-box[edge]) <= 1);
        });
        if (picker === "check") {
            if (related.length !== 1 || related[0].matches(':disabled, [inert]') ||
                inputs.some(input => input.files?.length !== 0)) return {reason:"picker_target_unverified"};
            if (!document.hasFocus() || document.visibilityState !== "visible")
                return {reason:"tab_not_foreground"};
        } else if (related.length || hit?.matches(field)) {
            return {reason:"picker_grant_required"};
        }
    }
    // A child icon is expected; a nested control can perform a different action.
    const nested = hit?.closest('a[href],button,input,select,textarea,[role=button],[role=link]');
    if (!el.contains(hit) || (nested && nested !== el && el.contains(nested))) {
        const pendingLayout = loading && (hit === document.documentElement || hit === document.body);
        return {reason:"target_obscured", loading:pendingLayout, x, y};
    }
    if (kind === "type" && stage === "keys") {
        if (editor || !(el instanceof HTMLTextAreaElement || ["text","search","url"].includes(el.type)))
            return {reason:"unsupported_key_entry"};
        if (!document.hasFocus() || el.getRootNode().activeElement !== el)
            return {reason:"focus_changed"};
        if (el.value !== prefix || el.selectionStart !== prefix.length || el.selectionEnd !== prefix.length)
            return {reason:"input_changed"};
    }
    if (kind === "type" && (stage === "select" || stage === "insert")) {
        if (!document.hasFocus() || el.getRootNode().activeElement !== el) return {reason:"focus_changed"};
        if (editor) {
            const selection = el.getRootNode().getSelection();
            if (stage === "select") selection.selectAllChildren(el);
            if (selection.rangeCount !== 1) return {reason:"selection_changed"};
            const selected = selection.getRangeAt(0);
            // Editors can normalize a select-all to the first/last text node.
            // Only accept equivalent edges inside this very same editing host.
            function edge(node, offset, first) {
                const end = node.nodeType === Node.TEXT_NODE ? node.length : node.childNodes.length;
                if (offset !== (first ? 0 : end)) return false;
                while (node !== el) {
                    if (!node.parentNode || (first ? node.previousSibling : node.nextSibling)) return false;
                    node = node.parentNode;
                }
                return true;
            }
            if (!edge(selected.startContainer,selected.startOffset,true) ||
                !edge(selected.endContainer,selected.endOffset,false))
                return {reason:"selection_changed"};
        } else if (stage === "select") {
            el.select();
            // Number inputs do not implement selectionStart/selectionEnd.
            if (quantity && document.getSelection()?.toString() !== el.value)
                return {reason:"selection_changed"};
        }
        if (el.getRootNode().activeElement !== el) return {reason:"focus_changed"};
    }
    const blank = el.matches('a[href][target="_blank" i],area[href][target="_blank" i]');
    return {x,y,editor,quantity,disclosure,focused:document.hasFocus(),blank};
}""".replace("isProtectedField", IS_PROTECTED_FIELD).replace("inspectDisclosure", DISCLOSURE)


async def _inspect(tab, object_id, action, stage, prefix=None):
    response = await tab.session.send(
        "Runtime.callFunctionOn",
        {
            "objectId": object_id,
            "functionDeclaration": _INSPECT,
            "arguments": [
                {"value": action["kind"]},
                {"value": stage},
                {"value": action.get("target", {}).get("within")},
                {"value": prefix if stage == "keys" else action.get("text")},
                {"value": action.get("entry") == "keys"},
                {"value": action.get("_picker")},
            ],
            "returnByValue": True,
        },
    )
    result = response["result"].get("value")
    if result is None or "exceptionDetails" in response:
        raise Rejected("receiver_unknown")
    if result.get("reason") and not result.get("loading"):
        error = Rejected(result["reason"])
        if result["reason"] == "target_obscured" and "x" in result and "y" in result:
            error.point = (result["x"], result["y"])
        raise error
    return result


def _check_prepare(attempt):
    attempt.remaining()
    if attempt.checkpoint:
        try:
            attempt.checkpoint()
        except asyncio.CancelledError as exc:
            raise Rejected("cancelled") from exc
        except TimeoutError as exc:
            raise Rejected("timeout") from exc


async def _keys(tab, object_id, action, attempt, verify):
    """One bounded write. Stop on focus loss, value transformation, cancellation or replacement."""
    text = action["text"]
    if not text.isprintable() or not 1 <= len(text) <= 128:
        raise Rejected("invalid_key_entry")
    for index, char in enumerate(text):
        _check_prepare(attempt)
        if verify is not None:
            await verify()
        await _inspect(tab, object_id, action, "keys", text[:index])
        key = {"key": char}
        if char.isascii() and char.isalnum():
            key.update(code=("Digit" if char.isdigit() else "Key") + char.upper(),
                       windowsVirtualKeyCode=ord(char.upper()))
        attempt.begin_write()
        try:
            await tab.session.send("Input.dispatchKeyEvent", {**key, "type": "keyDown", "text": char})
            attempt.dispatch = "partial"
        finally:
            # Release a single printable key. Never send Enter, Tab or a modifier.
            attempt.cleanup = "unknown"
            async with asyncio.timeout(0.5):
                await tab.session.send("Input.dispatchKeyEvent", {**key, "type": "keyUp"})
            attempt.cleanup = "complete"
    await _inspect(tab, object_id, action, "keys", text)
    attempt.dispatch = "dispatched"


async def _replace(tab, object_id, action, attempt, point, verify):
    # On an unfocused tab DOM.focus can defer the page's focus handlers
    # until Input.insertText, redirecting input after our receiver check.
    # Deliver those events on this tab before checking, without activating it.
    _check_prepare(attempt)
    await tab.session.send("DOM.focus", {"objectId": object_id})
    emulate = not point["focused"]
    try:
        if emulate:
            await tab.session.send("Emulation.setFocusEmulationEnabled", {"enabled": True})
        if action.get("entry") == "keys":
            return await _keys(tab, object_id, action, attempt, verify)
        if point["editor"]:
            await _inspect(tab, object_id, action, "select")
        if verify is not None:
            await verify()
        selected = await _inspect(tab, object_id, action, "insert" if point["editor"] else "select")
        if selected["quantity"] != point["quantity"]:
            raise Rejected("input_changed")
        attempt.begin_write()
        await tab.session.send("Input.insertText", {"text": action["text"]})
        result = None
        if selected["quantity"]:
            # Retain unknown dispatch on any post-input mismatch. Never retry.
            if verify is not None:
                await verify()
            result = await _inspect(tab, object_id, action, "readback")
        attempt.dispatch = "dispatched"
        return result
    finally:
        if emulate:
            earlier_cleanup = attempt.cleanup
            attempt.cleanup = "unknown"
            try:
                async with asyncio.timeout(0.5):
                    await tab.session.send("Emulation.setFocusEmulationEnabled", {"enabled": False})
            except (TimeoutError, RuntimeError, Rejected):
                # The reply must still identify a possibly active focus override.
                attempt.cleanup = "unknown"
            else:
                attempt.cleanup = earlier_cleanup or "complete"


async def _input_point(tab, object_id, action, attempt, verify, moved):
    """A first layout can still be pending after scroll. Poll only the original, unpressed element."""
    deadline = monotonic() + 1.25
    while True:
        if verify is not None:
            await verify()
        point = await _inspect(tab, object_id, action, "afterScroll" if moved else "input")
        if not point.get("loading"):
            return point
        # A real overlay, disabled control or hidden subtree was already rejected in _inspect.
        # No second scroll, focus, click or locator substitution is allowed during this wait.
        _check_prepare(attempt)
        if action["kind"] != "click" or verify is None or attempt.dispatch != "notDispatched":
            raise Rejected(point["reason"])
        if monotonic() + 0.05 >= deadline or attempt.remaining() <= 50:
            raise Rejected(point["reason"])
        await asyncio.sleep(0.05)
        _check_prepare(attempt)


async def interact_node(tab, action: dict, attempt: Attempt, backend_node_id: int, *, verify=None):
    """Never rebind a different node between preparation and the requested input."""
    kind = action["kind"]
    if kind not in {"locate", "waitFor", "click", "type"}:
        raise Rejected("unsupported_action")
    if kind == "type" and not isinstance(action.get("text"), str):
        raise Rejected("invalid_text")
    if verify is not None:
        await verify()
    frame = await tab.frame()
    world = await tab.session.send(
        "Page.createIsolatedWorld", {"frameId": frame["id"], "worldName": "computer-use-observation"}
    )
    resolved = await tab.session.send(
        "DOM.resolveNode", {"backendNodeId": backend_node_id, "executionContextId": world["executionContextId"]}
    )
    object_id = resolved["object"]["objectId"]
    try:
        if kind in {"locate", "waitFor"}:
            data = await _inspect(tab, object_id, action, "read")
            if verify is not None:
                await verify()
            return data
        _check_prepare(attempt)
        prepared = await _inspect(tab, object_id, action, "prepare")
        initial = prepared.get("disclosure")
        if initial:
            key = (frame["loaderId"], backend_node_id)

            async def probe():
                _check_prepare(attempt)
                return (await _inspect(tab, object_id, action, "readiness"))["disclosure"]

            await wait_for_disclosure(tab, object_id, key, initial, attempt, probe)
        point = await _input_point(tab, object_id, action, attempt, verify, prepared.get("moved"))
        if kind == "click":
            final = point.get("disclosure")
            if (initial or {}).get("state") != (final or {}).get("state"):
                raise Rejected("target_changed")
            try:
                await click(tab, point["x"], point["y"], attempt)
            finally:
                if initial and attempt.dispatch != "notDispatched":
                    tab.last_disclosure = (key, initial["state"])
            if point.get("blank"):
                return {"opensNewTab": True}
        else:
            if prepared["quantity"] != point["quantity"]:
                raise Rejected("input_changed")
            return await _replace(tab, object_id, action, attempt, point, verify)
    finally:
        try:
            await tab.session.send("Runtime.releaseObject", {"objectId": object_id})
        except RuntimeError:
            # A committed navigation destroys the handle with its isolated world.
            # Never infer input acknowledgement from navigation alone.
            if kind != "click" or attempt.dispatch != "dispatched" or attempt.cleanup != "complete":
                raise
            loader = (await tab.frame()).get("loaderId")
            if not loader or not frame.get("loaderId") or loader == frame["loaderId"]:
                raise
