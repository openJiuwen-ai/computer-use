# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""CDP controls shared by numbered references and direct Chromium locators."""

from __future__ import annotations

import asyncio
from hashlib import sha256
from time import monotonic

from .backends.cdp.dialog import REMEMBER_DIALOG, settle_dialog
from .backends.cdp.pixels import click
from .disclosure import DISCLOSURE, wait_for_disclosure
from .protocols import Attempt, Rejected

# Use one predicate for reads and writes, whether the model selected a locator
# or a numbered AX reference. A numeric input can be a PIN as well as a quantity.
IS_PROTECTED_FIELD = """el => {
    if (["password","file","tel","hidden"].includes(el.type)
        || /one-time-code|password|cc-|tel/i.test(el.getAttribute("autocomplete") || "")) return true;
    if (!(el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement ||
            el instanceof HTMLSelectElement || el.isContentEditable)) return false;
    if (getComputedStyle(el).webkitTextSecurity !== "none") return true;
    const secret = /password|passcode|(?:^|[^a-z])(?:pin|otp)(?:[^a-z]|$)|(?:pin|otp)[-_ ]?code|验证码|密码|安全码/i;
    const code = /(?:security|verification|one[-_ ]?time)[-_ ]?code/i;
    const card = /cvv|cvc|(?:credit|debit|bank)[-_ ]?card|card[-_ ]?(?:number|no)|卡号/i;
    const phone = /(?:^|[^a-z])phone(?:[^a-z]|$)|手机号/i;
    const referenced = (el.getAttribute("aria-labelledby") || "").split(/\\s+/)
        .filter(Boolean).map(id => el.getRootNode().getElementById(id)?.textContent);
    return [el.id, el.name, el.placeholder, el.getAttribute("aria-label"), el.title,
        ...referenced, ...Array.from(el.labels || [], label => label.textContent)].some(
            name => secret.test(name) || code.test(name) || card.test(name) || phone.test(name));
}"""


def matched_value():
    """The field already meets this fill request. This does not confirm any dependent result."""
    return {"changed": False, "valueMatches": True, "reason": "value_already_set"}


# Keep the last focus, editable state, geometry and receiver checks together
# in an isolated world. A page can override elementFromPoint in its own world.
_INSPECT = """function(kind, stage, within, prefix, keys, picker, siteDomain, exactText) {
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
    let submit = null;
    if (siteDomain) {
        if (protectedField) return {reason:"requires_user_input"};
        if (kind === "type" && !(el instanceof HTMLInputElement && ["search","text"].includes(el.type)))
            return {reason:"unsupported_site_field"};
        const inside = raw => {
            try {
                const u = new URL(raw);
                return u.protocol === "https:" && !u.port && !u.username && !u.password &&
                    (u.hostname === siteDomain || u.hostname.endsWith("." + siteDomain));
            } catch { return false; }
        };
        const link = el.closest("a[href]");
        if (link && (link.hasAttribute("download") || !inside(link.href)))
            return {reason:"site_target_not_allowed"};
        const button = el.closest("button,input");
        if (kind === "click" && button?.form && ["submit","image"].includes(button.type)) {
            const form = button.form;
            const action = button.hasAttribute("formaction") ? button.formAction : form.action;
            const method = button.hasAttribute("formmethod") ? button.formMethod : form.method;
            if (method !== "get" || !inside(action)) return {reason:"site_target_not_allowed"};
            // Only visible labels and filter states. Never read hidden fields or form input values.
            const state = Array.from(form.querySelectorAll("button, [aria-checked=true], [aria-selected=true]"))
                .filter(n => n.getClientRects().length)
                .slice(0,64).map(n => [n.getAttribute("aria-label"), n.innerText?.slice(0,160)]);
            const dest = new URL(action);
            submit = JSON.stringify([location.pathname, dest.origin, dest.pathname, button.innerText, state]);
        }
    }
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
    if (kind === "type" && (stage === "prepare" || stage === "match") && !keys && !editor && prefix) {
        if (el.value === prefix) {
            if (quantity && !el.validity.valid) return {reason:"invalid_quantity"};
            return {matches:true, quantity};
        }
        if (stage === "match") return {reason:"input_changed"};
    }
    if (keys && stage === "prepare") {
        if (editor || !(el instanceof HTMLTextAreaElement || ["text","search","url"].includes(el.type)))
            return {reason:"unsupported_key_entry"};
        if (el.value !== "") return {reason:"input_changed"};
    }
    if (exactText) {
        const clean = s => s.trim().replace(/\\s+/g, " ");
        if (clean(el.textContent) !== clean(exactText)) return {reason:"target_changed"};
        const controls = 'a[href],button,input,select,textarea,label,summary,[role=button],[role=link],'+
            '[role=checkbox],[role=radio],[role=switch],[role=option],[role=tab],[role=menuitem],[contenteditable]';
        // A span inside a different control must not borrow that control's action.
        for (let p = el.parentElement || el.getRootNode().host; p; p = p.parentElement || p.getRootNode().host) {
            if (p.matches(controls)) return {reason:"target_obscured"};
        }
    }
    const disclosure = kind === "click" ? (inspectDisclosure)(el) : null;
    if (stage === "readiness") return {disclosure};
    if (stage === "prepare") {
        const before = kind === "click" && el.getBoundingClientRect();
        el.scrollIntoView({block:exactText ? "center" : "nearest",inline:"nearest",behavior:"instant"});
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
    const receiver = (x,y) => {
        let hit = document.elementFromPoint(x,y);
        while (hit && hit.shadowRoot) {
            const inner = hit.shadowRoot.elementFromPoint(x,y);
            if (!inner || inner === hit) break;
            hit = inner;
        }
        return hit;
    };
    let x = Math.floor((left + right) / 2), y = Math.floor((top + bottom) / 2);
    let hit = receiver(x,y), textBox;
    if (exactText) {
        // A block can span the entire row, or have a sticky overlay across its middle.
        // Search only the original node's own rendered text, never a sibling, parent or nested action.
        const range = document.createRange();
        let checked = 0;
        lines: for (const node of el.childNodes) {
            if (node.nodeType !== Node.TEXT_NODE || !node.data.trim()) continue;
            range.selectNodeContents(node);
            for (const box of range.getClientRects()) {
                if (++checked > 16) break lines;
                const l = Math.max(left, box.left), t = Math.max(top, box.top);
                const r = Math.min(right, box.right), b = Math.min(bottom, box.bottom);
                if (r-l < 2 || b-t < 2) continue;
                for (const fy of [0.5,0.25,0.75]) for (const fx of [0.5,0.25,0.75,0.1,0.9]) {
                    const px = Math.floor(l + (r-l)*fx), py = Math.floor(t + (b-t)*fy);
                    if (px < l || py < t || receiver(px,py) !== el) continue;
                    x = px; y = py; hit = el; textBox = [l,t,r,b];
                    break lines;
                }
            }
        }
        if (!textBox) return {reason:"target_obscured",
            loading:loading && (hit === document.documentElement || hit === document.body)};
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
    const hiddenDialog = kind === "click" && !!siteDomain && !submit && (rememberDialog)(el);
    const blank = el.matches('a[href][target="_blank" i],area[href][target="_blank" i]');
    return {x,y,textBox,editor,quantity,disclosure,submit,hiddenDialog,focused:document.hasFocus(),blank};
}""".replace("isProtectedField", IS_PROTECTED_FIELD).replace("inspectDisclosure", DISCLOSURE).replace(
    "rememberDialog", REMEMBER_DIALOG
)


async def _inspect(tab, object_id, action, stage, prefix=None):
    target = action.get("target", {})
    exact = action["kind"] == "click" and target.get("by") == "text" and action.get("_picker") != "check"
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
                {"value": getattr(getattr(tab, "access", None), "site_domain", "")},
                {"value": target.get("query") if exact else None},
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
                # A background renderer can take longer than one scheduler tick to acknowledge
                # focus cleanup. Keep the usual grace when the action budget is exhausted.
                scoped = getattr(getattr(tab, "access", None), "interactive", False)
                limit = max(0.5, min(2.0, attempt.deadline - monotonic())) if scoped else 0.5
                async with asyncio.timeout(limit):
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
            if point.get("textBox"):
                # A hidden tab may not run requestAnimationFrame. Sample again, keeping the same
                # document, original bound object, input budget and exact receiver.
                await asyncio.sleep(0.025)
                _check_prepare(attempt)
                if verify is not None:
                    await verify()
                final = await _inspect(tab, object_id, action, "input")
                if final.get("reason"):
                    raise Rejected(final["reason"])
                if any(final.get(k) != point.get(k) for k in ("textBox", "x", "y", "submit")):
                    raise Rejected("target_changed")
                return final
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
        if prepared.get("matches"):
            # Recheck after asynchronous identity verification. Do not scroll, focus or emit input.
            if verify is not None:
                await verify()
            current = await _inspect(tab, object_id, action, "match")
            if not current.get("matches") or prepared["quantity"] != current["quantity"]:
                raise Rejected("input_changed")
            result = matched_value()
            if current["quantity"]:
                result["verifiedQuantity"] = action["text"]
            return result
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
            submit = point.get("submit")
            key_submit = _submission_key(tab, submit)
            try:
                await click(tab, point["x"], point["y"], attempt)
                if point.get("hiddenDialog"):
                    await settle_dialog(tab, object_id, frame["loaderId"], attempt)
            finally:
                if key_submit and attempt.dispatch != "notDispatched":
                    tab.last_submission = (key_submit, frame["loaderId"])
                    tab.expect_result = True
                    tab.result_document = None
                if initial and attempt.dispatch != "notDispatched":
                    tab.last_disclosure = (key, initial["state"])
            if point.get("blank"):
                return {"opensNewTab": True}
        else:
            if prepared["quantity"] != point["quantity"]:
                raise Rejected("input_changed")
            return await _replace(tab, object_id, action, attempt, point, verify)
    finally:
        await _release_node(tab, object_id, attempt, frame.get("loaderId"), kind=kind)


_HANDLE_TIMEOUT = 1.0


async def _release_node(tab, object_id, attempt, document, *, kind="click"):
    # Only the disposal of a *remote handle* can be deferred. Never alter mouse-up, cancellation
    # or the handling of unacknowledged input. Late replies are ID-matched by the CDP transport.
    confirmed = attempt.dispatch == "dispatched" and attempt.cleanup == "complete"
    scoped = getattr(getattr(tab, "access", None), "interactive", False)
    if not document or not confirmed or not scoped:
        try:
            await tab.session.send("Runtime.releaseObject", {"objectId": object_id})
        except RuntimeError:
            # A committed navigation destroys the handle with its isolated world.
            if kind != "click" or not document or not confirmed:
                raise
            loader = (await tab.frame()).get("loaderId")
            if not loader or loader == document:
                raise
        return
    try:
        async with asyncio.timeout(_HANDLE_TIMEOUT):
            await tab.session.send("Runtime.releaseObject", {"objectId": object_id})
    except TimeoutError:
        # The renderer may be in a cross-document navigation. Require fresh evidence before
        # the next write. Do not wait out the entire input budget for a disposal response.
        tab.pending_replacement = document
    except RuntimeError:
        if not await tab.replaced_document(document):
            raise


def _submission_key(tab, state):
    """Compare only the last dispatched form, including text entered by this task."""
    if not state:
        return None
    key = sha256(state.encode() + getattr(tab, "typed_digest", b"")).digest()
    if getattr(tab, "last_submission", (None,))[0] == key:
        raise Rejected("unchanged_form_submission")
    return key
