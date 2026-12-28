# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Passive post-input text from newly surfaced windows outside the rendered app view."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

from computer_use.interaction.query.instances.scope import member_target
from computer_use.interaction.read.acquisition.components.support import collect_component
from computer_use.interaction.read.presentation.content import template
from computer_use.native.queries import optional_observation_budget
from computer_use.protocol.captures import capture_metadata
from computer_use.protocol.directory import app_change_epoch
from computer_use.session.capture_options import visual_text_scope
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.observation_data import observation_data
from computer_use.session.operations import current_operation_budget
from computer_use.session.surface_content import content_kind

_NOTICE = "App notice ({0}, observed after input) {1}"


@dataclass(frozen=True)
class _Baseline:
    session: str
    application: str
    windows: dict[WindowIdentity, bool]
    token: str | None


def baseline(directory):
    """Keep lifetimes and visibility only, never retain a previous view or its text."""
    if not directory or directory.get("platform") != "macos":
        return None
    return _Baseline(directory["session"], directory["application"], {
        WindowIdentity.of(item): item["nativeWindow"] for item in directory["surfaces"]
    }, (directory.get("appChange") or {}).get("token"))


@dataclass
class _Feedback:
    before: _Baseline
    sampled: set[WindowIdentity] = field(default_factory=set)
    messages: dict[str, str] = field(default_factory=dict)
    attempted_ocr: bool = False
    image: bytes | None = None


_feedback = ContextVar("post_input_notices", default=None)


@dataclass
class _Batch:
    latest: dict[object, _Baseline] = field(default_factory=dict)
    starts: dict[tuple[str, str], str] = field(default_factory=dict)
    messages: dict[str, None] = field(default_factory=dict)


_batch = ContextVar("command_notices", default=None)


@contextmanager
def notice_batch(emit):
    """Keep passive AX events from existing reads, separate from the current view and its bindings."""
    batch = _Batch()
    token = _batch.set(batch)
    try:
        yield
    finally:
        _batch.reset(token)
        # Emit on the worker once. A delayed SDK callback never owns the sink.
        for text in tuple(batch.messages):
            emit(_NOTICE.format("AX event", text))


def notice_input(app, before):
    """Start at the first input in each application, even if a later read switches windows."""
    batch = _batch.get()
    if batch is not None:
        previous = batch.latest.get(app, before)
        if previous and previous.token:
            batch.starts.setdefault((previous.session, previous.application), previous.token)


def notice_read(observation, app, *, display):
    """Reuse a single baseline for retained reads and the next visible observation."""
    batch = _batch.get()
    if batch is None and not display:
        return None
    directory = (observation_data(observation) or {}).get("directory")
    current = baseline(directory)
    if batch is not None and app is not None and current:
        batch.latest[app] = current
        _batch_events(directory)
    return current


@contextmanager
def notice_feedback(before):
    """One delivered observation can include multiple samples of a pending button."""
    token = _feedback.set(_Feedback(before) if before else None)
    try:
        yield
    finally:
        _feedback.reset(token)


def pending_image():
    feedback = _feedback.get()
    return feedback.image if feedback and not feedback.messages else None


def notice_image(observation):
    """A separate, evidence-only crop. It has no input coordinate mapping."""
    return (observation_data(observation) or {}).get("notice_image")


def _summary(values):
    lines = dict.fromkeys(" ".join(value.split()) for value in values if isinstance(value, str) and value.strip())
    return " ".join(lines)[:256]


def _notice_text(tree):
    """None denotes an interactive or protected view, not an invitation to OCR it."""
    if tree is None:
        return ""
    lines = []
    for token in tree.source_tokens:
        node = tree.capture.node_view(token, ("role", "states", "name", "description", "control_value")) or {}
        states = node.get("states") or {}
        role = node.get("role")
        if states.get("protected") or states.get("editable") or role in {
            "list", "menu", "table", "row", "combo_box", "text_field", "text_area", "web_area",
        }:
            return None
        if role in ("static_text", "alert", "status") and not states.get("offscreen"):
            value = (node.get("control_value") or {}).get("value")
            lines.append(value or node.get("name") or node.get("description"))
    return _summary(lines)


async def _pixels(controller, target, feedback):
    from computer_use.client.watch import host_frame_sampling

    # Request OCR on this single member only. Neither its pixels nor any OCR
    # references enter the caller's image, lookup context or coordinate map.
    with host_frame_sampling(), visual_text_scope(True):
        image, _ = await collect_component(
            controller.port, "image",
            lambda: controller.reader.images.window(target, max_dimension=1024, timeout_ms=1050),
        )
    if image is None:
        return ""
    metadata = capture_metadata(image.image)
    if metadata.get("windowState", {}).get("onScreen") is False:
        return ""
    text = _summary(row["text"] for row in metadata.get("visualText", {}).get("lines", ()))
    if not text:
        feedback.image = bytes(image.image)
    return text


async def _sample(controller, target, allow_ocr, feedback):
    if target.node is not None:
        with optional_observation_budget(120):
            tree, _ = await collect_component(
                controller.port, "tree",
                lambda: controller.reader.reader.read(
                    target, max_nodes=16, max_depth=3, scope_kind="window",
                    fields=["AXRole", "AXTitle", "AXDescription", "AXValue"],
                ),
            )
        text = _notice_text(tree)
        if text is None or text:
            return text, "AX"
    if allow_ocr and not feedback.attempted_ocr and "nativeVisualText" in controller.transport.capabilities:
        feedback.attempted_ocr = True
        return await _pixels(controller, target, feedback), "OCR"
    return "", "AX"


def _created_notices(token, directory):
    stamp = directory.get("appChange")
    if not stamp:
        return
    previous = app_change_epoch(stamp, token)
    current = app_change_epoch(stamp, stamp["token"])
    if previous is None or current is None:
        return
    for event in directory.get("appNotices", ()):
        epoch = app_change_epoch(stamp, event["token"])
        if epoch is not None and previous < epoch <= current:
            text = _summary([event["text"]])
            if text:
                yield text


def _batch_events(directory):
    batch = _batch.get()
    if batch is None or not directory.get("appNotices"):
        return
    token = batch.starts.get((directory["session"], directory["application"]))
    for text in _created_notices(token, directory):
        batch.messages[text] = None


async def collect_notices(controller, instance, directory, request, plan):
    """Probe before collecting the primary image. Never activate or expand another window."""
    feedback = _feedback.get()
    if request.view == "image":
        return ()
    _batch_events(directory)
    if feedback is None or request.explicit_window or plan.strict_window:
        return ()
    before = feedback.before
    if (directory["session"], directory["application"]) != (before.session, before.application):
        return ()
    for text in _created_notices(before.token, directory):
        feedback.messages.setdefault(text, "AX event")
    budget = current_operation_budget()
    for item in directory["surfaces"]:
        if len(feedback.sampled) >= 2 or feedback.messages:
            break
        identity = WindowIdentity.of(item)
        if identity in plan.order or identity in feedback.sampled or item["window"] == directory.get("focusedWindow"):
            continue
        if item["modal"] or item["title"] or content_kind(item) != "unknown":
            continue
        if identity in before.windows and (before.windows[identity] or not item["nativeWindow"]):
            continue
        if budget is not None:
            budget.checkpoint()
        feedback.sampled.add(identity)
        text, source = await _sample(controller, member_target(instance, item), request.view == "both", feedback)
        if text:
            feedback.messages.setdefault(text, source)
    if pending_image():
        return (template("Temporary app window observed after input. Text recognition unavailable."),)
    return tuple(
        template(_NOTICE, source, text)
        for text, source in feedback.messages.items()
    )
