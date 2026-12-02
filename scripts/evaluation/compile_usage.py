# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Per-call provider usage for timed Agent and Compile invocations."""

from contextlib import contextmanager
from contextvars import ContextVar

from openjiuwen.core.foundation.llm.call_scope import get_current_llm_call_id
from openjiuwen.core.runner.callback.events import LLMCallEvents
from openjiuwen.core.runner.runner import Runner

_COUNTERS = ("input", "output", "cache_hit", "uncached_input")
_measurement = ContextVar("compile_benchmark_measurement", default=None)


def usage_counters(usage):
    if hasattr(usage, "model_dump"):
        usage = usage.model_dump(exclude_unset=True)
    if not isinstance(usage, dict):
        return dict.fromkeys(_COUNTERS)
    input_count = usage.get("input_tokens", usage.get("prompt_tokens"))
    cached = usage.get("cache_read_tokens")
    if usage.get("cache_authoritative") is False:
        # Some provider shims expose an ambiguous legacy "cache_tokens" as a read.
        cached = None
    if cached is None:
        cached = usage.get("prompt_cache_hit_tokens", (usage.get("prompt_tokens_details") or {}).get("cached_tokens"))
    counters = {
        "input": input_count,
        "output": usage.get("output_tokens", usage.get("completion_tokens")),
        "cache_hit": cached,
        "uncached_input": usage.get("cache_miss_tokens", usage.get("prompt_cache_miss_tokens")),
    }
    counters = {key: value if type(value) is int and value >= 0 else None for key, value in counters.items()}
    if (
        counters["uncached_input"] is None
        and counters["input"] is not None
        and counters["cache_hit"] is not None
        and counters["input"] >= counters["cache_hit"]
    ):
        counters["uncached_input"] = counters["input"] - counters["cache_hit"]
    return counters


@contextmanager
def observe_calls(task_id):
    """Count each call once even when both the client and Model deliver the same usage."""
    rows = {}

    async def started(**kwargs):
        call_id = get_current_llm_call_id()
        if _measurement.get() is rows and call_id:
            rows[call_id] = {
                "task_id": task_id,
                "call_id": call_id,
                "model": kwargs.get("model") or getattr(kwargs.get("model_config"), "model_name", None),
                "status": "incomplete",
                "tokens": dict.fromkeys(_COUNTERS),
            }

    async def complete(*, usage=None, result=None, model_name=None, error=None, **_):
        call_id = get_current_llm_call_id()
        if _measurement.get() is not rows or call_id not in rows:
            return
        metadata = usage if usage is not None else getattr(result, "usage_metadata", None)
        tokens = usage_counters(metadata)
        row = rows[call_id]
        row["tokens"].update({key: value for key, value in tokens.items() if value is not None})
        row.update(status="failed" if error is not None else "succeeded", model=model_name or row["model"])

    callbacks = (
        (LLMCallEvents.LLM_INVOKE_INPUT, started),
        (LLMCallEvents.LLM_STREAM_INPUT, started),
        (LLMCallEvents.LLM_OUTPUT, complete),
        (LLMCallEvents.LLM_INVOKE_OUTPUT, complete),
        (LLMCallEvents.LLM_STREAM_COMPLETED, complete),
        (LLMCallEvents.LLM_CALL_ERROR, complete),
    )
    token = _measurement.set(rows)
    framework = Runner.callback_framework
    try:
        for event, callback in callbacks:
            framework.register_sync(event, callback)
        yield rows
    finally:
        for event, callback in callbacks:
            framework.unregister_sync(event, callback)
        _measurement.reset(token)


def model_usage(rows):
    """Missing counters on any observed call make that task counter unknown."""
    counters = {}
    for key in _COUNTERS:
        values = [row["tokens"][key] for row in rows]
        counters[key] = sum(values) if all(value is not None for value in values) else None
    counters["total"] = (
        counters["input"] + counters["output"]
        if counters["input"] is not None and counters["output"] is not None
        else None
    )
    return {"model_calls": len(rows), **counters}
