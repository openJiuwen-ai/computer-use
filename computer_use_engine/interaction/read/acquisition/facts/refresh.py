# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Optional single-source refresh. All rendering still consumes a complete capture."""

from dataclasses import replace

from computer_use.errors import ComputerUseError
from computer_use.interaction.read.accessibility.frame import NativeReadCapture
from computer_use.interaction.read.acquisition.facts import tree_cache
from computer_use.native.queries import reading_write_result
from computer_use.native.semantics import FIELDS

_RESERVE_MS = 500


def _value_source(change):
    source = change.get("sourceNode")
    events = set(change.get("events") or ())
    if not source or change.get("reason") != "event" or not events:
        return None
    if len(events) != 1 or not events <= {"text", "property", "AXValueChanged"}:
        return None
    if change.get("valueSourceNode", source) != source or change.get("focusSourceNode"):
        return None
    if "property" in events and not change.get("valueSourceNode"):
        return None
    return source


async def _merge(port, read, entry, node, token, budget):
    facts = entry[1]
    capture = facts.reply.capture
    plan = facts.profile
    fields = [name for name, meaning in FIELDS.get(port.platform, {}).items() if meaning == "value"]
    if not fields or not hasattr(capture, "refresh_leaf") or not capture.contains_observed(node):
        return None
    target = replace(plan.scope.target, node=node)
    options = dict(plan.options)
    # Focus seeds and primary-only reads belong to the original window, not the leaf.
    options.pop("focused_element", None)
    options.pop("primary_fields", None)
    sample = await port.nodes(read.token, target, plan.fields, 2, 1, budget(), scope_kind="window", **options)
    if token is not None and sample.capture.change_token != token:
        return None
    merged = capture.refresh_leaf(sample.capture, node, fields)
    return NativeReadCapture(merged) if merged is not None else None


async def window_reply(port, plan, entry, change):
    """Only continue a window subscription if it still matches after sampling."""
    request = plan.scope.request
    read = request.read

    def budget():
        remaining = read.remaining()
        return min(remaining, request.query_remaining()) if request.query_remaining else remaining

    node = _value_source(change)
    token = change.get("nextToken")
    if not node or not token or node == plan.scope.target.node:
        return None
    if budget() < _RESERVE_MS:
        return None
    try:
        reply = await _merge(port, read, entry, node, token, budget)
        if reply is None or budget() < _RESERVE_MS:
            return None
        allowance = tree_cache.probe_timeout(entry[0], budget())
        if not allowance:
            return None
        verdict = await port.wait_for_change(read.token, plan.scope.target, token, 1, allowance)
    except ComputerUseError as error:
        if not tree_cache.recoverable_probe_error(error):
            raise
        return None
    return reply if tree_cache.unchanged(verdict) else None


async def _app_event(port, remaining, stamp, token):
    async with port.calls.operation(None, remaining) as read:
        result = await port.app_changes(
            read.token,
            read.target,
            stamp["application"],
            read.remaining(),
            after=token,
            delay_ms=1,
        )
    if any(result.get(k) != stamp[k] for k in ("session", "application", "incarnation", "token")):
        return {}
    return result


async def prepare_application(port, request, remaining):
    """App events require a session lease before opening the window read lease."""
    if not tree_cache.incremental() or not request.include_tree or tree_cache.forced_generation():
        return
    stamp = tree_cache.generation()
    if not stamp or "nativeAppChangeEvents" not in port.capabilities or reading_write_result.get():
        return
    if "query_deadline" in request.limits or remaining() < _RESERVE_MS:
        return
    candidate = tree_cache.previous_window(request.target, stamp)
    if candidate is None:
        return
    key, entry = candidate
    epoch = tree_cache.window_epoch()
    try:
        node = _value_source(await _app_event(port, remaining, stamp, key.token))
        if not node or node == key.node or remaining() < _RESERVE_MS:
            return
        async with port.calls.operation(replace(request.target, node=node), remaining) as read:
            reply = await _merge(port, read, entry, node, None, remaining)
        if reply is None or remaining() < _RESERVE_MS:
            return
        verdict = await _app_event(port, remaining, stamp, stamp["token"])
    except ComputerUseError as error:
        if not tree_cache.recoverable_probe_error(error):
            raise
        return
    if tree_cache.unchanged(verdict):
        tree_cache.promote(key, entry, key._replace(token=stamp["token"]), reply, epoch)
