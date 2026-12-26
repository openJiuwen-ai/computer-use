# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Loopback model endpoints for exercising the real Decisions client."""

import json
import sys
from dataclasses import dataclass
from email.message import Message
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Condition, Thread

import pytest
from computer_use.decisions import DecisionsConfig

_PATHS = {
    "chat": "/v1/chat/completions",
    "anthropic": "/v1/messages",
    "responses": "/v1/responses",
    "decisions": "/v1/decisions",
    "systemone": "/v1/systemone",
}


def chat_reply(text, *, model="fixture", usage=None):
    data = {
        "id": "chatcmpl-fixture",
        "object": "chat.completion",
        "created": 1,
        "model": model,
        "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
    }
    if usage is not None:
        data["usage"] = usage
    return data


def anthropic_reply(text, *, stop_reason="end_turn", usage=None):
    return {
        "id": "msg_fixture",
        "type": "message",
        "role": "assistant",
        "model": "fixture",
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": usage if usage is not None else {"input_tokens": 8, "output_tokens": 1},
    }


def responses_reply(text, *, model="fixture", usage=None):
    data = {
        "id": "resp_fixture",
        "object": "response",
        "created_at": 1,
        "model": model,
        "status": "completed",
        "parallel_tool_calls": False,
        "tool_choice": "auto",
        "tools": [],
        "output": [
            {
                "id": "msg_fixture",
                "type": "message",
                "role": "assistant",
                "status": "completed",
                "content": [{"type": "output_text", "text": text, "annotations": []}],
            }
        ],
    }
    if usage is not None:
        data["usage"] = usage
    return data


def response(provider, answers):
    """Produce actual provider envelopes, including out-of-order native answers."""
    if provider in ("decisions", "systemone"):
        entries = {
            name: {"type": "refusal"} if value is None else {"type": "choice", "choice": value}
            for name, value in reversed(answers.items())
        }
        if provider == "decisions":
            return {"answers": [dict(name=name, **value) for name, value in entries.items()]}
        return {"answers": entries}
    text = " ".join(value for value in answers.values() if value is not None)
    if provider == "anthropic":
        return anthropic_reply(text) if text else anthropic_reply("valid", stop_reason="refusal")
    if provider == "chat":
        payload = chat_reply(text)
        if not text:
            payload["choices"][0]["message"].update(content=None, refusal="declined")
        return payload
    payload = responses_reply(text)
    if not text:
        payload["output"][0]["content"] = [{"type": "refusal", "refusal": "declined"}]
    return payload


@dataclass(frozen=True)
class RecordedRequest:
    method: str
    path: str
    url: str
    headers: Message
    body: bytes

    @property
    def json(self):
        return json.loads(self.body)


class DecisionServers:
    def __init__(self):
        self._servers = []
        self._requests = []
        self._errors = []
        self._active = 0
        self._condition = Condition()

    @property
    def requests(self):
        with self._condition:
            return list(self._requests)

    def __call__(self, provider, responder, *, model="fixture", path=None, **options):
        owner = self
        route = _PATHS[provider] if path is None else path

        class Handler(BaseHTTPRequestHandler):
            timeout = 5

            def log_message(self, *args):
                pass

            def do_post(self):
                with owner._condition:
                    owner._active += 1
                try:
                    self.respond()
                finally:
                    with owner._condition:
                        owner._active -= 1
                        owner._condition.notify_all()

            do_POST = do_post

            def respond(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                request = RecordedRequest(
                    self.command, self.path, f"http://{self.headers['Host']}{self.path}", self.headers, body
                )
                with owner._condition:
                    owner._requests.append(request)
                try:
                    if self.path == route:
                        result = responder(request.json)
                        status, data = result if isinstance(result, tuple) else (200, result)
                    else:
                        status, data = 404, {"error": {"message": f"Unexpected request path {self.path}"}}
                    payload = data if isinstance(data, bytes) else json.dumps(data).encode()
                except BaseException as exc:  # noqa: BLE001 - re-raise callback assertions on the pytest thread.
                    with owner._condition:
                        owner._errors.append(exc)
                    status, payload = 400, b'{"error":{"message":"Fixture responder failed"}}'
                try:
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                except (BrokenPipeError, ConnectionResetError):
                    pass  # The client can legitimately cancel while the responder runs.

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        self._servers.append((server, thread))
        thread.start()
        return DecisionsConfig(
            provider=provider, model=model, endpoint=f"http://127.0.0.1:{server.server_port}{route}", **options
        )

    def close(self):
        for server, thread in self._servers:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
        with self._condition:
            if not self._condition.wait_for(lambda: self._active == 0, timeout=3):
                self._errors.append(AssertionError("Decisions fixture responder did not finish"))
            if len(self._errors) == 1:
                raise self._errors[0]
            if self._errors:
                raise BaseExceptionGroup("Decisions fixture responder errors", self._errors)


@pytest.fixture
def decision_server():
    """Create independent loopback DecisionsConfig instances and record the received requests."""
    if sys.version_info >= (3, 14):
        pytest.skip("Agent Core supports Python 3.11–3.13")
    servers = DecisionServers()
    try:
        yield servers
    finally:
        servers.close()
