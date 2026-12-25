# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A dropped connection before the first token must not end the run."""

import asyncio

from computer_use_agent.resilience import install_stream_retry, is_transient


class APIConnectionError(Exception):
    """Same name as the SDK class; the wrapper matches by name, not identity."""


class FakeClient:
    def __init__(self, failures, chunks=("a", "b")):
        self.failures = failures
        self.chunks = chunks
        self.calls = 0

    async def stream(self, **_kwargs):
        self.calls += 1
        if self.calls <= self.failures:
            raise APIConnectionError("Connection error.")
        for chunk in self.chunks:
            yield chunk


class FakeModel:
    def __init__(self, client):
        self._client = client


def _drain(model):
    async def run():
        return [chunk async for chunk in model._client.stream()]

    return asyncio.run(run())


def test_transient_detection():
    assert is_transient(APIConnectionError("Connection error."))
    assert is_transient(ConnectionResetError())
    assert not is_transient(ValueError("bad request"))
    assert not is_transient(None)
    # A wrapped transport failure still counts.
    outer = RuntimeError("openAI API async stream error")
    outer.__cause__ = APIConnectionError("Connection error.")
    assert is_transient(outer)
    # First-chunk / idle timeouts are not transport retries: the client raises
    # the wait ceiling instead (stream_first_chunk_timeout), so a dead endpoint
    # fails once instead of burning another full wait.
    assert not is_transient(type("ReadTimeout", (Exception,), {})("timed out"))
    assert not is_transient(type("APITimeoutError", (Exception,), {})("request timed out"))
    assert not is_transient(type("APIStatusError", (Exception,), {})("429"))
    rate_limited = type("RateLimitError", (Exception,), {"status_code": 429})("429")
    bad_gateway = type("InternalServerError", (Exception,), {"status_code": 502})("502")
    assert not is_transient(rate_limited)
    assert is_transient(bad_gateway)


def test_retries_until_the_first_chunk_arrives():
    client = FakeClient(failures=2)
    model = FakeModel(client)
    assert install_stream_retry(model, attempts=3, delays=(0, 0))
    assert _drain(model) == ["a", "b"]
    assert client.calls == 3


def test_gives_up_after_the_last_attempt():
    client = FakeClient(failures=99)
    model = FakeModel(client)
    assert install_stream_retry(model, attempts=3, delays=(0, 0))
    try:
        _drain(model)
    except APIConnectionError:
        pass
    else:  # pragma: no cover - the assertion below reports it
        raise AssertionError("a permanent connection failure must surface")
    assert client.calls == 3


def test_never_retries_after_output_started():
    class Partial(FakeClient):
        async def stream(self, **_kwargs):
            self.calls += 1
            yield "a"
            raise APIConnectionError("Connection error.")

    client = Partial(failures=0)
    assert install_stream_retry(FakeModel(client), attempts=3, delays=(0, 0))
    seen = []

    async def run():
        async for chunk in client.stream():
            seen.append(chunk)

    try:
        asyncio.run(run())
    except APIConnectionError:
        pass
    assert seen == ["a"]
    assert client.calls == 1


def test_non_transport_errors_are_not_retried():
    class Refused(FakeClient):
        async def stream(self, **_kwargs):
            self.calls += 1
            raise ValueError("context_length_exceeded")
            yield  # pragma: no cover - makes this a generator

    client = Refused(failures=0)
    assert install_stream_retry(FakeModel(client), attempts=3, delays=(0, 0))
    try:
        _drain(FakeModel(client))
    except ValueError:
        pass
    assert client.calls == 1


def test_opt_out_and_missing_client():
    assert not install_stream_retry(FakeModel(FakeClient(failures=0)), attempts=1)
    assert not install_stream_retry(object())
