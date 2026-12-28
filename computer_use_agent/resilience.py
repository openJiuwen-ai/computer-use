# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Retry a model stream that dies before it has produced a single token.

The Anthropic client is built with ``max_retries=0``, so a dropped connection is
raised straight out of the stream and the whole run ends.  On 12-03/12-04 six
scored attempts died that way -- ``APIConnectionError: Connection error.`` --
and every one of them was a task that had been progressing normally: 103s into
a multi-role order flow, 271s into a route plan, 355s after selecting a cover
image.  A retry costs seconds; restarting the task costs the whole budget.

This wrapper only retries **transport** failures (connection reset, connect
errors, and the SDK names in ``_TRANSIENT_NAMES``).  It does **not** retry
first-chunk / idle timeouts (``ReadTimeout``, ``APITimeoutError``, …) or HTTP
status errors (429 / 5xx): those are handled elsewhere by raising
``stream_first_chunk_timeout`` (see ``cli/config.py``) so a slow first token
gets more wall time, not a second full wait.  Retrying a 300s empty wait would
burn the task budget on a likely-dead endpoint; retrying 429 without
``Retry-After`` can amplify load.

Retrying is only safe while the model has not spoken yet.  Once a chunk has
reached the consumer, a second attempt would duplicate its output, so the
wrapper re-raises instead.
"""

import asyncio
from contextvars import ContextVar

preheating = ContextVar("model_preheating", default=False)

#: Exceptions that mean "the connection failed", not "the model said no".
#: The SDKs raise their own classes and do not share a common base, so the
#: names are matched explicitly; ``httpx`` errors are not ``ConnectionError``.
_TRANSIENT_NAMES = frozenset(
    {
        "APIConnectionError",
        "ConnectError",
        "ConnectTimeout",
        "ReadError",
        "WriteError",
        "RemoteProtocolError",
        "NetworkError",
        "ConnectionClosed",
        "ConnectionClosedError",
        "ServerDisconnectedError",
    }
)

_MAX_CAUSE_DEPTH = 4


def is_transient(exc, depth: int = 0) -> bool:
    """Whether an exception (or anything it wraps) is a transport or gateway-upstream failure."""
    if exc is None or depth > _MAX_CAUSE_DEPTH:
        return False
    if isinstance(exc, (ConnectionError, ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
        return True
    if type(exc).__name__ in _TRANSIENT_NAMES:
        return True
    if getattr(exc, "status_code", None) in (502, 503):
        return True
    return is_transient(exc.__cause__, depth + 1) or is_transient(exc.__context__, depth + 1)


def install_stream_retry(model, attempts: int = 3, delays=(2.0, 5.0)) -> bool:
    """Wrap the model client's stream so a pre-token transport failure retries.

    Returns whether the wrapper was installed, so a caller can skip the feature
    instead of assuming it (the attribute is private and may move upstream).
    """
    client = getattr(model, "_client", None)
    original = getattr(client, "stream", None)
    if client is None or not callable(original) or attempts < 2:
        return False

    async def stream_with_retry(*args, **kwargs):
        for attempt in range(attempts):
            produced = False
            try:
                async for chunk in original(*args, **kwargs):
                    produced = True
                    yield chunk
                return
            except Exception as exc:
                last = attempt == attempts - 1
                if produced or last or preheating.get():
                    raise
                if not is_transient(exc):
                    raise
                await asyncio.sleep(delays[min(attempt, len(delays) - 1)])

    client.stream = stream_with_retry
    return True
