# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Corroborate one directed desktop click with its isolated page-local echo."""

import ast
import json
import math
from dataclasses import dataclass
from time import time
from typing import NamedTuple


@dataclass(frozen=True)
class ClickIntent:
    target: str | None = None


def _named_app(handle, browser):
    name = {"chrome": "Google Chrome", "msedge": "Microsoft Edge"}.get(browser)
    return (
        name
        and isinstance(handle, ast.Call)
        and len(handle.args) == 1
        and not handle.keywords
        and isinstance(handle.func, ast.Attribute)
        and handle.func.attr == "app"
        and isinstance(handle.func.value, ast.Name)
        and handle.func.value.id == "computer"
        and isinstance(handle.args[0], ast.Constant)
        and handle.args[0].value == name
    )


def _element(handle, browser):
    # A saved handle is only a syntactic candidate. Its actual native recipient,
    # window and element still have to be verified independently at completion.
    owner = handle.func.value
    if not isinstance(owner, ast.Name) and not _named_app(owner, browser):
        return None
    if len(handle.args) != 1 or len(handle.keywords) != 1 or handle.keywords[0].arg != "window":
        return None
    ref, window = ast.literal_eval(handle.args[0]), ast.literal_eval(handle.keywords[0].value)
    if any(type(i) is not int or i < 0 for i in (ref, window)):
        return None
    return ClickIntent(f"Window {window} / Element {ref}")


def single_click(code, browser):
    """Plain desktop calls can request attribution. The script never supplies native evidence."""
    try:
        body = ast.parse(code).body if isinstance(code, str) else []
        if len(body) not in (1, 2) or not isinstance(body[-1], ast.Expr):
            return None
        click = body[-1].value
        match click:
            case ast.Call(func=ast.Name(id="print"), args=[wrapped], keywords=[]):
                click = wrapped
        if not isinstance(click, ast.Call) or click.args:
            return None
        if not isinstance(click.func, ast.Attribute) or click.func.attr != "click":
            return None
        handle = click.func.value
        if len(body) == 1 and not click.keywords:
            match handle:
                case ast.Call(func=ast.Attribute(attr="element")):
                    return _element(handle, browser)
        if len(body) == 2:
            assign = body[0]
            if not isinstance(assign, ast.Assign) or len(assign.targets) != 1:
                return None
            if not isinstance(assign.targets[0], ast.Name) or not isinstance(handle, ast.Name):
                return None
            if assign.targets[0].id != handle.id or handle.id == "computer":
                return None
            handle = assign.value
        if not _named_app(handle, browser) or any(
            kw.arg not in {"window", "at", "observe", "force_pointer"} for kw in click.keywords
        ):
            return None
        args = {kw.arg: ast.literal_eval(kw.value) for kw in click.keywords}
        point = args.get("at")
        if len(args) != len(click.keywords) or not isinstance(point, tuple) or len(point) != 2:
            return None
        if not all(type(x) in (int, float) and math.isfinite(x) for x in point):
            return None
        if all(type(x) in (int, bool) for k, x in args.items() if k != "at"):
            return ClickIntent()
    except (SyntaxError, RecursionError, TypeError, ValueError, OverflowError):
        return None
    return None


@dataclass(frozen=True)
class ClickTicket:
    session: str
    epoch: int
    page: dict
    started: int
    target: str | None = None


class _PointerPair(NamedTuple):
    down: int
    up: int
    x: float
    y: float


def proof(raw, ticket, browser):
    """Accept a single current native receipt. Printed text and model arguments are not evidence."""
    try:
        meta = raw["_meta"]["computer-use"]
        progress, click = meta["progress"], meta["pageClick"]
        (receipt,) = meta["receipts"]
        interrupted = any(progress.get(k) for k in ("stopReason", "failure", "isError", "replyInterrupted"))
        if raw.get("isError") or progress["completion"] != "finished" or interrupted:
            return None
        if progress["receiptCount"] != 1 or meta["executionId"] != progress["executionId"]:
            return None
        if receipt["intent"] != "click" or receipt["status"] not in ("dispatched", "verified"):
            return None
        if ticket.target is not None and receipt["target"] != ticket.target:
            return None
        if click["browser"] != browser:
            return None
        (sent,) = [step for step in receipt["impact"]["attempts"] if step["dispatch"] != "notDispatched"]
        if sent["dispatch"] != "dispatched" or sent["route"] != "macos.windowDirected.v1":
            return None
        if sent["declared_global_input"] != "no" or sent["cleanup"] != "complete" or sent["preparation_only"]:
            return None
        if not any(
            effect["stage"] == "input"
            and effect["transport"] == "process"
            and effect["device"] == "mouse"
            and effect["state"] == "invoked"
            for effect in sent["actual"]["effects"]
        ):
            return None
        down, up, x, y = (click[k] for k in ("down", "up", "x", "y"))
        if type(down) is not int or type(up) is not int:
            return None
        if not ticket.started <= down <= up <= round(time() * 1000) or up - down > 1000:
            return None
        if all(type(v) in (int, float) and math.isfinite(v) for v in (x, y)):
            return _PointerPair(down, up, x, y)
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        return None
    return None


async def matches(tab, ticket, packet):
    connection = tab.session.connection
    if not packet or ticket.session != tab.session.session_id or await tab.describe() != ticket.page:
        return False
    if not connection.external_press or connection.input_epoch != ticket.epoch + 1:
        return False
    source, context, payload = connection.external_press
    if source != ticket.session or type(context) is not int or not isinstance(payload, str):
        return False
    if len(payload) > 28 or not payload.startswith("pointerdown:") or not payload[12:].isdecimal():
        return False
    name = connection.input_watchers.get(source)
    if not name:
        return False
    # Only the isolated context which reported this press sees the native
    # coordinates. It never returns a user coordinate, just a match bit.
    expression = f"globalThis[{json.dumps(name + 'Match')}]?.({json.dumps([int(payload[12:]), *packet])})"
    reply = await tab.session.send(
        "Runtime.evaluate",
        {
            "contextId": context,
            "expression": expression,
            "returnByValue": True,
            "silent": True,
        },
    )
    return (
        not reply.get("exceptionDetails")
        and reply.get("result", {}).get("value") is True
        and await tab.describe() == ticket.page
        and connection.input_epoch == ticket.epoch + 1
        and connection.intervened == {source}
    )
