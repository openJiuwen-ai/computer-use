# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Wait for an enabled control on one labelled record in an SDK accessibility tree."""

import asyncio
from time import monotonic_ns

from ...session.events import final_tree_delivery
from ...session.observation import observation_document
from .adapters import button_candidates
from .model import Target, TrackView, When
from .watch import Watch

_ROW_ROLES = ("row", "list_item", "tree_item", "group", "container")


def _now_ms():
    return monotonic_ns() // 1_000_000


def _captured_window(directory, part):
    """Bind the exact captured tree to a live member, including its window incarnation."""
    capture = part.prepared.snapshot.capture
    if directory.get("session") != capture.session or len(capture.roots) != 1:
        return None
    for member in directory["surfaces"]:
        scope = (capture.session, member["instance"], member["window"], member["surface"], member.get("node"))
        if part.scope == scope and (capture.surface, capture.roots[0]) == scope[-2:]:
            return member
    return None


def _sharing_control(document, primary, extra):
    """Allow only a positively identified system sharing control of the focused window."""
    headers = [p.values[0] for p in document.parts if getattr(p, "kind", None) == "interface_header"]
    if len(headers) != 1 or headers[0].directory_gaps:
        return False
    directory = headers[0].directory
    if directory.get("rootDiscoveryComplete") is not True:
        return False
    owner = _captured_window(directory, primary)
    if owner is None or directory.get("focusedWindow") != owner["window"]:
        return False
    child = _captured_window(directory, extra)
    if child is None or child["kind"] != "dialog" or child["modal"] is not False:
        return False
    if child["parentState"] != "known" or child["parent"] != owner["window"] or child["window"] == owner["window"]:
        return False
    capture = extra.prepared.snapshot.capture
    return not capture.collection_issues() and capture.sharing_control_signature(child["node"]) is not None


def _primary(observation, *, for_click=False):
    """Consume the captured native tree, never the model-facing text or a screenshot."""
    document = observation_document(observation)
    parts = [part for part in getattr(document, "parts", ()) if hasattr(part, "prepared")]
    if not parts:
        raise ValueError("A structured accessibility tree is required")
    part = parts[0]
    if for_click and any(
        other.scope != part.scope and not _sharing_control(document, part, other) for other in parts[1:]
    ):
        raise ValueError("Multiple scopes in this observation; select one window before clicking")
    snapshot = part.prepared.snapshot
    capture = snapshot.capture
    if not part.scope or not capture.roots or capture.collection_issues():
        raise ValueError("The primary tree has no stable scope or is incomplete")
    return part


def _view(observation, target, *, for_click=False, discontinuity=False):
    part = _primary(observation, for_click=for_click)
    snapshot = part.prepared.snapshot
    capture = snapshot.capture
    nodes = {token: capture.node_view(token) for token in snapshot.source_tokens}
    rows = button_candidates(nodes, capture.roots, target, _ROW_ROLES, for_click=for_click)
    return TrackView(repr(part.scope), 0, capture.id, _now_ms(), rows, discontinuity=discontinuity)


async def _observe(read, target, timeout_ms, *, for_click=False):
    with final_tree_delivery():
        return await _sample(read, target, timeout_ms, for_click=for_click)


async def _sample(read, target, timeout_ms, *, for_click=False):
    deadline = _now_ms() + timeout_ms
    watch = None
    # A single native tree read can take seconds. Only idle time between active
    # reads breaks continuity. The original deadline still covers every read.
    when = When(enabled=True, stable_ms=100, max_gap_ms=timeout_ms)
    started = _now_ms()
    while started < deadline:
        interrupted = watch is not None and started - watch.latest.at_ms > 2000
        observation = await read()
        view = _view(observation, target, for_click=for_click, discontinuity=interrupted)
        if view.at_ms >= deadline:
            break
        if watch is None:
            watch = Watch(view, target, timeout_ms=deadline - view.at_ms, when=when)
            decision = watch.latest
        else:
            decision = watch.update(view)
        if for_click and decision.reason in ("missing_labels", "missing_identity") and target.child[1] in target.labels:
            raise ValueError(
                "The button is not an identifying field. Use app.element for standalone buttons "
                "or specify the row's stable labels separately."
            )
        if decision.state == "ready":
            if for_click:
                return await _button_ref(read, watch, decision)
            return observation
        if decision.state == "handoff":
            raise ValueError(f"Check the current record before continuing ({decision.reason})")
        await asyncio.sleep(min(0.15, max(0, deadline - _now_ms()) / 1000))
        started = _now_ms()
    raise TimeoutError("The labelled button was not confirmed before the deadline")


async def _button_ref(read, watch, decision):
    """Recheck ownership on a new capture and resolve only that capture's button alias."""
    fresh = await read()
    checked = watch.recheck(decision, _view(fresh, watch.target, for_click=True))
    if checked.state == "handoff" and checked.reason == "deadline":
        raise TimeoutError("Button verification exceeded the wait budget")
    if not checked.rechecked or checked.state != "ready":
        raise ValueError(f"Button not clicked. Check the current record ({checked.reason})")
    snapshot = _primary(fresh).prepared.snapshot
    alias = snapshot.aliases.get(checked.candidate.ref)
    if not isinstance(alias, str) or not alias.isdecimal():
        raise ValueError("No current element reference for the confirmed button")
    return int(alias)


def wait_for(app, *, labels, button: str, window: int | None = None, timeout: float = 20):
    """Show and return the final Observation once one record's button is stably enabled.

    Use exact, persistent cell texts from the same group, including a unique ID when available.
    Only the primary captured tree is considered. This never clicks, reserves a target, or
    guarantees that a later action will still land on it. Recheck before acting. Timeout is
    a sampling budget in seconds; a read already in progress can finish after the deadline.
    """
    return app.wait_for_button(labels=labels, button=button, window=window, timeout=timeout)


async def sample_button(read, *, labels, button, timeout, for_click=False):
    """Sample within the owning App's executor, with no handle or input access."""
    target, timeout_ms = _request(labels, button, timeout)
    return await _observe(read, target, timeout_ms, for_click=for_click)


def _request(labels, button, timeout):
    if not isinstance(labels, (list, tuple)) or not labels or not all(isinstance(s, str) and s.strip() for s in labels):
        raise ValueError("Use a nonempty sequence of exact record labels")
    if not isinstance(button, str) or not button.strip():
        raise ValueError("Provide a button name")
    if type(timeout) not in (float, int) or not 0.001 <= timeout <= 60:
        raise ValueError("Timeout must be 0.001 to 60 seconds")
    return Target(labels=tuple(labels), child=("button", button)), int(timeout * 1000)
