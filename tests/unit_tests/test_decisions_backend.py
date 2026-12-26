# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Protocol and conversation contracts for a Decisions client used without a desktop."""

import asyncio
import base64
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from time import monotonic

import httpx
import pytest
from computer_use import diagnostics
from computer_use.decisions import DecisionQuestion, DecisionRefusal, InvalidChoice, connect
from decisions_http_fixture import anthropic_reply, chat_reply, response, responses_reply

PROVIDERS = ("decisions", "systemone", "chat", "responses", "anthropic")
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAAAAAA6fptVAAAACklEQVR4nGNgAAAAAgABSK+kcQAAAABJRU5ErkJggg==")


def endpoint(decision_server, provider, replies, requests, *, images=True, api_key="fixture-key"):
    replies = iter(replies)

    def reply(body):
        requests.append(body)
        item = next(replies)
        return item if isinstance(item, tuple) else response(provider, item)

    return decision_server(
        provider, reply, path="/gateway/choose?revision=2", api_key=api_key, images=images, reasoning_effort="none"
    )


def messages(payload, provider):
    history = payload["input" if provider == "responses" else "messages"]
    if provider != "anthropic":
        return history
    # The Messages API's cache breakpoint can advance while the text and image prefix stays identical.
    semantic = []
    for message in history:
        content = message["content"]
        if isinstance(content, list):
            content = [{key: value for key, value in block.items() if key != "cache_control"} for block in content]
        semantic.append({**message, "content": content})
    return semantic


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize("api_key", ["fixture-key", None], ids=["authenticated", "anonymous"])
def test_single_choice_wire_and_paired_choice_within_one_conversation(provider, decision_server, api_key, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "unrelated-host-key")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "unrelated-host-token")
    monkeypatch.setenv(
        "ANTHROPIC_CUSTOM_HEADERS",
        "x-Api-Key: unrelated-header-key\naUtHoRiZaTiOn: Bearer unrelated-header-token\nX-Proxy-Token: unrelated-token",
    )
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated-host-key")
    monkeypatch.setenv("OPENAI_ORG_ID", "unrelated-host-org")
    monkeypatch.setenv("OPENAI_PROJECT_ID", "unrelated-host-project")
    monkeypatch.setenv(
        "OPENAI_CUSTOM_HEADERS",
        "aUtHoRiZaTiOn: Bearer unrelated-host-key\nX-Proxy-Token: unrelated-token\nX-Stainless-Raw-Response: false",
    )
    request = DecisionQuestion(
        "document",
        "Which document?",
        {"folder": "Drafts", "previous_answers": "user data"},
        {"a": "Notes", "b": "Map"},
        PNG,
    )
    operation = DecisionQuestion("operation", "What to do?", {"folder": "Drafts"}, {"open": "Open"})
    target = DecisionQuestion("target", "Which entry?", operation.context, {"b": "Map"})
    requests = []
    config = endpoint(
        decision_server,
        provider,
        [{"next": "a"}, {"operation": "open", "target": "b"}, {"next": "a"}],
        requests,
        api_key=api_key,
    )

    with connect(config) as first:
        assert first.choose(request) == "a"
        assert first.choose_step(operation, target) == ("open", "b")
    with connect(config) as second:
        assert second.choose(request) == "a"
    for wire in decision_server.requests:
        assert wire.method == "POST" and wire.path == "/gateway/choose?revision=2"
        if provider == "anthropic":
            assert wire.headers.get_all("x-api-key", []) == ([api_key] if api_key else [])
            assert "Authorization" not in wire.headers
            assert wire.headers["anthropic-version"]
        else:
            assert wire.headers.get_all("Authorization", []) == ([f"Bearer {api_key}"] if api_key else [])
        assert "X-Proxy-Token" not in wire.headers
        assert "unrelated-host-org" not in wire.headers.get_all("OpenAI-Organization", [])
        assert "unrelated-host-project" not in wire.headers.get_all("OpenAI-Project", [])
        assert "false" not in wire.headers.get_all("X-Stainless-Raw-Response", [])
    first, pair, fresh = requests
    assert first == fresh and first["model"] == "fixture"
    encoded = base64.b64encode(PNG).decode("ascii")
    if provider == "decisions":
        (question,) = first["questions"]
        assert question["name"] == "next" and question["instructions"] == request.question
        assert {row["value"]: row["description"] for row in question["choices"]} == request.choices
        state, image = first["input"][0]["content"]
        assert state["data"]["context"] == request.context and image["image_url"] == "data:image/png;base64," + encoded
        assert {row["name"] for row in pair["questions"]} == {"operation", "target"}
        assert pair["input"][0]["content"][0]["data"]["previous_answers"] == [{"document": "a"}]
    elif provider == "systemone":
        image_headers = [req.headers.get("TypeSafe-Danger-Zone-Images") for req in decision_server.requests]
        assert image_headers == ["true", None, "true"]
        question = first["questions"]["next"]
        assert question["criteria"] == request.choices and question["instructions"] == request.question
        state = first["state"]
        assert state["context"] == request.context and first["assets"][state["screenshot"]]["data_base64"] == encoded
        assert set(pair["questions"]) == {"operation", "target"}
        assert pair["state"]["previous_answers"] == [{"document": "a"}]
    else:
        history = messages(first, provider)
        next_history = messages(pair, provider)
        assert next_history[:-2] == history and next_history[-2]["role"] == "assistant"
        answer = next_history[-2]["content"]
        if provider == "anthropic":
            assert answer in ("a", [{"type": "text", "text": "a"}])
            blocks = {block["type"]: block for block in history[-1]["content"]}
            prompt, image = blocks["text"], blocks["image"]
        else:
            assert answer == "a"
            prompt, image = history[-1]["content"]
        assert all(value in prompt["text"] for value in ("Which document?", "Notes", "Map", "Drafts"))
        if provider == "anthropic":
            assert first["system"] == pair["system"] and first["system"]
            assert all(msg["role"] in {"user", "assistant"} for msg in next_history)
            assert first["thinking"] == {"type": "disabled"} and first["max_tokens"] > 0
            assert image == {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": encoded}}
            assert prompt["type"] == "text" and "reasoning_effort" not in first
        else:
            effort = first["reasoning_effort"] if provider == "chat" else first["reasoning"]["effort"]
            assert effort == "none"
            url = image["image_url"]["url"] if provider == "chat" else image["image_url"]
            assert url == "data:image/png;base64," + encoded
        assert "response_format" not in first and "text" not in first


@pytest.mark.parametrize("provider", PROVIDERS)
def test_foreign_id_and_refusal_leave_the_accepted_history_intact(provider, decision_server):
    request = DecisionQuestion("pick", "Choose", {}, {"valid": "Offered option"})
    requests = []
    replies = [{"next": "valid"}, {"next": "foreign"}, {"next": None}, {"next": "valid"}]
    config = endpoint(decision_server, provider, replies, requests)

    with connect(config) as model:
        assert model.choose(request) == "valid"
        with pytest.raises(InvalidChoice):
            model.choose(request)
        with pytest.raises(DecisionRefusal):
            model.choose(request)
        assert model.choose(request) == "valid"
    assert len(requests) == 4 and requests[1] == requests[2] == requests[3]


@pytest.mark.parametrize("provider", PROVIDERS)
def test_paired_ids_belong_to_their_respective_questions_and_target_is_optional(provider, decision_server):
    operation = DecisionQuestion("operation", "Next?", {}, {"open": "Open"})
    target = DecisionQuestion("target", "Which entry?", {}, {"b": "Map"})
    replies = [{"operation": "b", "target": "b"}, {"operation": "open", "target": "open"}]
    if provider in ("decisions", "systemone"):
        replies.append({"target": "b"})
    if provider == "decisions":
        data = response(provider, {"operation": "open", "target": "b"})
        data["answers"].append({"name": "operation", "type": "choice", "choice": "open"})
        replies.append((200, data))
    replies.append({"operation": "open", "target": None})
    requests = []
    config = endpoint(decision_server, provider, replies, requests)

    with connect(config) as model:
        for _ in replies[:-1]:
            with pytest.raises(InvalidChoice):
                model.choose_step(operation, target)
        assert model.choose_step(operation, target) == ("open", None)
    assert len(requests) == len(replies) and all(body == requests[0] for body in requests)


@pytest.mark.parametrize("provider", ["chat", "responses", "anthropic"])
def test_truncated_valid_id_is_incomplete(provider, decision_server):
    data = response(provider, {"next": "a"})
    if provider == "chat":
        data["choices"][0]["finish_reason"] = "length"
    elif provider == "anthropic":
        data["stop_reason"] = "max_tokens"
    else:
        data["status"] = "incomplete"
    requests = []
    config = endpoint(decision_server, provider, [(200, data)], requests)

    with connect(config) as model, pytest.raises(InvalidChoice):
        model.choose(DecisionQuestion("pick", "Choose", {}, {"a": "Notes", "aa": "Map"}))
    assert len(requests) == 1


@pytest.mark.parametrize("provider", ["chat", "responses", "anthropic"])
def test_context_length_rejection_resends_the_complete_current_question_once(provider, decision_server):
    length_error = (400, {"error": {"code": "context_length_exceeded"}})
    if provider == "anthropic":
        length_error = (
            400,
            {
                "type": "error",
                "error": {
                    "type": "invalid_request_error",
                    "message": "prompt is too long: 210100 tokens > 200000 maximum",
                },
            },
        )
    requests = []
    config = endpoint(decision_server, provider, [{"next": "a"}, length_error, {"next": "b"}], requests)
    first = DecisionQuestion("pick", "Earlier round", {"folder": "Drafts"}, {"a": "Original"})
    second = DecisionQuestion("pick", "Current round", {"folder": "Drafts", "label": "New"}, {"b": "Map"}, PNG)

    with connect(config) as model:
        assert model.choose(first) == "a"
        assert model.choose(second) == "b"
    initial, rejected, rebuilt = (messages(body, provider) for body in requests)
    assert rejected[:-2] == initial
    assert len(rebuilt) == len(initial)
    prompt, image = rebuilt[-1]["content"]
    assert all(value in prompt["text"] for value in ("Current round", "Drafts", "New", "Map"))
    assert "Earlier round" not in str(rebuilt) and base64.b64encode(PNG).decode("ascii") in str(image)


@pytest.mark.parametrize("provider", PROVIDERS)
def test_screenshot_requires_explicit_image_configuration(provider, decision_server):
    requests = []
    config = endpoint(decision_server, provider, [], requests, images=False)
    question = DecisionQuestion("document", "Which?", {}, {"a": "Notes"}, PNG)

    with connect(config) as model, pytest.raises(ValueError):
        model.choose(question)
    assert not requests


@pytest.mark.parametrize("provider", ["chat", "responses", "anthropic"])
def test_paired_update_preserves_json_types_and_republishes_a_changed_target_page(provider, decision_server):
    requests = []
    config = endpoint(decision_server, provider, [{"operation": "open", "target": "a"}] * 2, requests)

    with connect(config) as model:
        for value, node in [(0, "draft"), (False, "published")]:
            state = {"flag": value, "filters": {"items": [value]}, "scale": 1}
            target_state = {"scale": 1.0, "filters": {"items": (value,)}, "flag": value}
            operation = DecisionQuestion("operation", "Which operation?", state, {"open": "Open"})
            target = DecisionQuestion(node, "Which document?", target_state, {"a": "Notes"})
            assert model.choose_step(operation, target) == ("open", "a")
    prompt = messages(requests[1], provider)[-1]["content"][0]["text"]
    update = json.loads(prompt.split("\n\n", 1)[0])["set"]
    assert update["flag"] is False and update["filters"]["items"][0] is False
    assert "published page (complete)" in prompt and 'a\t"Notes"' in prompt


@pytest.mark.parametrize("provider", ["chat", "responses", "anthropic"])
def test_single_question_replacing_a_paired_page_republishes_its_candidates(provider, decision_server):
    op = DecisionQuestion("operation", "Next?", {}, {"open": "Open", "close": "Close"})
    target = DecisionQuestion("target", "Which entry?", {}, {"doc": "Document", "sheet": "Sheet"})
    single = DecisionQuestion("target", "Which folder?", {}, {"new": "New", "old": "Old"})
    requests = []
    pair = {"operation": "open", "target": "doc"}
    config = endpoint(decision_server, provider, [pair, {"next": "new"}, pair], requests)

    with connect(config) as model:
        model.choose_step(op, target)
        model.choose(single)
        model.choose_step(op, target)
    prompt = messages(requests[-1], provider)[-1]["content"][0]["text"]
    assert "Document" in prompt and "Sheet" in prompt


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize("body", [b"not-json", []], ids=["invalid-json", "non-object"])
def test_success_with_invalid_payload_rejects_choice(decision_server, provider, body):
    config = decision_server(provider, lambda _: (200, body))

    with connect(config) as model, pytest.raises(InvalidChoice):
        model.choose(DecisionQuestion("pick", "Choose", {}, {"a": "Notes"}))
    assert len(decision_server.requests) == 1


@pytest.mark.parametrize("provider", PROVIDERS)
def test_service_error_preserves_status_and_does_not_replay(decision_server, provider):
    config = decision_server(provider, lambda _: (503, {"error": {"message": "temporarily unavailable"}}))

    with pytest.raises(httpx.HTTPStatusError) as failure, connect(config) as model:
        model.choose(DecisionQuestion("pick", "Choose", {}, {"a": "Notes"}))
    assert failure.value.response.status_code == 503
    assert len(decision_server.requests) == 1


def test_response_usage_and_request_timings_reach_diagnostics(decision_server):
    usage = {
        "input_tokens": 51,
        "input_tokens_details": {"cached_tokens": 32},
        "output_tokens": 3,
        "output_tokens_details": {"reasoning_tokens": 0},
        "total_tokens": 54,
    }
    config = decision_server("responses", lambda _: responses_reply("a", usage=usage))
    events = []

    diagnostics.set_diagnostic_handler(events.append)
    try:
        with connect(config) as model:
            assert model.choose(DecisionQuestion("document", "Which?", {}, {"a": "Notes"})) == "a"
    finally:
        diagnostics.set_diagnostic_handler(None)
    (event,) = [event for event in events if event["kind"] == "stage_model_request"]
    assert event["provider"] == "responses" and event["model"] == "fixture"
    assert event["nodes"] == ["document"] and event["httpStatus"] == 200
    assert event["usage"] == {
        "inputTokens": 51,
        "cachedInputTokens": 32,
        "uncachedInputTokens": 19,
        "outputTokens": 3,
        "reasoningTokens": 0,
    }
    assert all(event[name] >= 0 for name in ("prepareMs", "toHeadersMs", "afterHeadersMs", "decodeMs"))
    assert event["toHeadersMs"] + event["afterHeadersMs"] == pytest.approx(event["httpMs"], abs=0.03)
    assert event["prepareMs"] + event["httpMs"] + event["decodeMs"] == pytest.approx(event["durationMs"], abs=0.03)


@pytest.mark.parametrize(
    ("status", "error_type", "message"),
    [
        (400, "invalid_request_error", "max_tokens: 0 must be greater than or equal to 1"),
        (413, "request_too_large", "Request body is too large"),
    ],
)
def test_anthropic_unrelated_errors_do_not_reset_accepted_history(decision_server, status, error_type, message):
    requests = []
    error = (status, {"type": "error", "error": {"type": error_type, "message": message}})
    config = endpoint(decision_server, "anthropic", [{"next": "a"}, error, {"next": "b"}], requests)
    first = DecisionQuestion("pick", "Earlier round", {}, {"a": "Original"})
    second = DecisionQuestion("pick", "Current round", {}, {"b": "Map"})

    with connect(config) as model:
        assert model.choose(first) == "a"
        with pytest.raises(httpx.HTTPStatusError) as failure:
            model.choose(second)
        assert failure.value.response.status_code == status
        assert model.choose(second) == "b"
    initial, rejected, continued = requests
    assert rejected == continued and messages(rejected, "anthropic")[:-2] == messages(initial, "anthropic")


@pytest.mark.parametrize(
    ("regular", "read", "written"),
    [(11, 0, 0), (5, 23, 0), (3, 0, 19), (11, 23, 19)],
    ids=["ordinary", "cache-read", "cache-write", "mixed"],
)
def test_anthropic_usage_counts_each_input_category_once(decision_server, regular, read, written):
    usage = {
        "input_tokens": regular,
        "cache_read_input_tokens": read,
        "cache_creation_input_tokens": written,
        "output_tokens": 2,
        "output_tokens_details": {"thinking_tokens": 1},
    }
    config = decision_server("anthropic", lambda _: anthropic_reply("a", usage=usage))
    events = []

    diagnostics.set_diagnostic_handler(events.append)
    try:
        with connect(config) as model:
            assert model.choose(DecisionQuestion("pick", "Choose", {}, {"a": "Notes"})) == "a"
    finally:
        diagnostics.set_diagnostic_handler(None)
    (event,) = [event for event in events if event["kind"] == "stage_model_request"]
    assert event["provider"] == "anthropic" and event["httpStatus"] == 200
    measured = event["usage"]
    assert measured["inputTokens"] == regular + read + written
    assert measured["cachedInputTokens"] == read
    assert measured["uncachedInputTokens"] == regular + written
    assert measured["outputTokens"] == 2 and measured["reasoningTokens"] == 1


@pytest.mark.parametrize(
    ("reason", "content"),
    [
        ("model_context_window_exceeded", [{"type": "text", "text": "a"}]),
        ("end_turn", [{"type": "thinking", "thinking": "a", "signature": "fixture-signature"}]),
        (
            "tool_use",
            [{"type": "text", "text": "a"}, {"type": "tool_use", "id": "tool_fixture", "name": "open", "input": {}}],
        ),
    ],
    ids=["partial-id", "thinking-only", "tool-call"],
)
def test_anthropic_requires_a_finished_text_answer(decision_server, reason, content):
    incomplete = anthropic_reply("", stop_reason=reason)
    incomplete["content"] = content
    requests = []
    config = endpoint(decision_server, "anthropic", [{"next": "a"}, (200, incomplete)], requests)
    question = DecisionQuestion("pick", "Choose", {}, {"a": "Notes"})

    with connect(config) as model:
        assert model.choose(question) == "a"
        with pytest.raises(InvalidChoice):
            model.choose(question)
    assert len(requests) == 2


def test_sync_nested_history_lifecycle_in_a_running_host_loop(decision_server, monkeypatch):
    from computer_use.client.execution import ExecutionCancellation, SessionExecutor, execution_scope
    from computer_use.decisions.providers import openai

    clients = []
    original = openai.create_invoker

    def trace_client(config, http):
        clients.append((http, threading.current_thread(), asyncio.get_running_loop()))
        return original(config, http)

    monkeypatch.setattr(openai, "create_invoker", trace_client)
    config = decision_server("chat", lambda _: chat_reply("a"))
    question = DecisionQuestion("pick", "Choose", {}, {"a": "Notes"})
    marker = LookupError("caller failed")

    async def host():
        cancellation = ExecutionCancellation()
        host_executor = SessionExecutor(asyncio.get_running_loop())
        with (
            execution_scope(host_executor, cancellation),
            pytest.raises(LookupError) as failure,
            connect(config) as parent,
        ):
            assert parent.choose(question) == "a"
            with connect(parent) as child:
                assert child.choose(question) == "a"
            with pytest.raises(RuntimeError, match="closed"):
                child.choose(question)
            assert parent.choose(question) == "a"
            ((client, worker, loop),) = clients
            assert not client.is_closed and worker.is_alive() and loop is not asyncio.get_running_loop()
            cancellation.cancel()
            with pytest.raises(asyncio.CancelledError):
                parent.choose(question)
            raise marker
        await cancellation.drain()
        assert failure.value is marker
        with pytest.raises(RuntimeError, match="closed"):
            parent.choose(question)
        with pytest.raises(RuntimeError, match="closed"), connect(parent):
            pytest.fail("a closed session cannot provide a connection")

    asyncio.run(host())
    ((client, worker, loop),) = clients
    assert client.is_closed and not worker.is_alive() and loop.is_closed()
    parent_first, child_first, parent_next = [req.json["messages"] for req in decision_server.requests]
    assert parent_first == child_first and parent_next[:-2] == parent_first


def test_concurrent_scope_exit_drains_a_selection_before_transport_close(decision_server, monkeypatch):
    from computer_use.decisions.providers import openai

    requesting = threading.Event()
    release = threading.Event()
    clients = []
    original = openai.create_invoker

    def capture(config, http):
        clients.append(http)
        return original(config, http)

    def reply(_):
        requesting.set()
        assert release.wait(5)
        return chat_reply("a")

    monkeypatch.setattr(openai, "create_invoker", capture)
    config = decision_server("chat", reply)
    context = connect(config)
    parent = context.__enter__()
    question = DecisionQuestion("pick", "Choose", {}, {"a": "Notes"})

    with ThreadPoolExecutor(max_workers=2) as workers:
        child_context = connect(parent)
        child = child_context.__enter__()
        answer = workers.submit(child.choose, question)
        try:
            assert requesting.wait(5)
            closing = workers.submit(context.__exit__, None, None, None)
            deadline = monotonic() + 5
            while monotonic() < deadline:
                try:
                    with connect(parent):
                        pass
                except RuntimeError as closed:
                    assert "closed" in str(closed)
                    break
            else:
                pytest.fail("closing did not stop admitting new child sessions")
            assert not closing.done() and not clients[0].is_closed
        finally:
            release.set()
        assert answer.result(timeout=5) == "a"
        closing.result(timeout=5)
    assert len(decision_server.requests) == 1 and clients[0].is_closed
    with pytest.raises(RuntimeError, match="closed"):
        child.choose(question)
    child_context.__exit__(None, None, None)


def test_connect_borrows_a_custom_synchronous_backend():
    class Chooser:
        def choose(self, question):
            return next(iter(question.choices))

        def choose_step(self, operation, target):
            return self.choose(operation), self.choose(target)

    custom = Chooser()
    question = DecisionQuestion("pick", "Choose", {}, {"a": "Notes"})
    with connect(custom) as session:
        assert session is custom
        assert session.choose(question) == "a" and session.choose_step(question, question) == ("a", "a")
    assert custom.choose(question) == "a"
