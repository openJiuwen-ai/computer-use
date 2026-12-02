# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Protocol and conversation contracts for a Decisions client used without a desktop."""

import asyncio
import base64
import json

import httpx
import pytest
from computer_use.decisions import DecisionQuestion, DecisionRefusal, DecisionsConfig, InvalidChoice, connect
from computer_use.decisions.backend import HTTPDecisions

PROVIDERS = ("decisions", "systemone", "chat", "responses")
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAAAAAA6fptVAAAACklEQVR4nGNgAAAAAgABSK+kcQAAAABJRU5ErkJggg==")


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
    if provider == "chat":
        message = {"content": text} if text else {"content": None, "refusal": "declined"}
        return {"choices": [{"finish_reason": "stop", "message": message}]}
    part = {"type": "output_text", "text": text} if text else {"type": "refusal", "refusal": "declined"}
    return {"status": "completed", "output": [{"type": "message", "content": [part]}]}


def endpoint(provider, replies, requests, *, images=True):
    replies = iter(replies)

    def reply(request):
        assert request.method == "POST" and request.url.path == "/choose"
        assert request.headers["authorization"] == "Bearer fixture-key"
        requests.append(json.loads(request.content))
        item = next(replies)
        return item if isinstance(item, httpx.Response) else httpx.Response(200, json=response(provider, item))

    config = DecisionsConfig(
        provider=provider,
        model="fixture",
        endpoint="https://fixture.invalid/choose",
        api_key="fixture-key",
        images=images,
    )
    return HTTPDecisions(config, httpx.AsyncClient(transport=httpx.MockTransport(reply)))


def messages(payload, provider):
    return payload["messages" if provider == "chat" else "input"]


@pytest.mark.parametrize("provider", PROVIDERS)
def test_single_choice_wire_and_paired_choice_within_one_conversation(provider):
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
    backend = endpoint(provider, [{"next": "a"}, {"operation": "open", "target": "b"}, {"next": "a"}], requests)

    async def run():
        async with backend.client:
            async with connect(backend) as first:
                assert await first.choose(request) == "a"
                assert await first.choose_step(operation, target) == ("open", "b")
            async with connect(backend) as second:
                assert await second.choose(request) == "a"

    asyncio.run(run())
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
        question = first["questions"]["next"]
        assert question["criteria"] == request.choices and question["instructions"] == request.question
        state = first["state"]
        assert state["context"] == request.context and first["assets"][state["screenshot"]]["data_base64"] == encoded
        assert set(pair["questions"]) == {"operation", "target"}
        assert pair["state"]["previous_answers"] == [{"document": "a"}]
    else:
        history = messages(first, provider)
        next_history = messages(pair, provider)
        assert next_history[:-2] == history and next_history[-2] == {"role": "assistant", "content": "a"}
        prompt, image = history[-1]["content"]
        assert all(value in prompt["text"] for value in ("Which document?", "Notes", "Map", "Drafts"))
        url = image["image_url"]["url"] if provider == "chat" else image["image_url"]
        assert url == "data:image/png;base64," + encoded
        assert "response_format" not in first and "text" not in first


@pytest.mark.parametrize("provider", PROVIDERS)
def test_foreign_id_and_refusal_leave_the_accepted_history_intact(provider):
    request = DecisionQuestion("pick", "Choose", {}, {"valid": "Offered option"})
    requests = []
    replies = [{"next": "valid"}, {"next": "foreign"}, {"next": None}, {"next": "valid"}]
    backend = endpoint(provider, replies, requests)

    async def run():
        async with backend.client, connect(backend) as model:
            assert await model.choose(request) == "valid"
            with pytest.raises(InvalidChoice):
                await model.choose(request)
            with pytest.raises(DecisionRefusal):
                await model.choose(request)
            assert await model.choose(request) == "valid"

    asyncio.run(run())
    assert len(requests) == 4 and requests[1] == requests[2] == requests[3]


@pytest.mark.parametrize("provider", PROVIDERS)
def test_paired_ids_belong_to_their_respective_questions_and_target_is_optional(provider):
    operation = DecisionQuestion("operation", "Next?", {}, {"open": "Open"})
    target = DecisionQuestion("target", "Which entry?", {}, {"b": "Map"})
    replies = [{"operation": "b", "target": "b"}, {"operation": "open", "target": "open"}]
    if provider in ("decisions", "systemone"):
        replies.append({"target": "b"})
    if provider == "decisions":
        data = response(provider, {"operation": "open", "target": "b"})
        data["answers"].append({"name": "operation", "type": "choice", "choice": "open"})
        replies.append(httpx.Response(200, json=data))
    replies.append({"operation": "open", "target": None})
    requests = []
    backend = endpoint(provider, replies, requests)

    async def run():
        async with backend.client, connect(backend) as model:
            for _ in replies[:-1]:
                with pytest.raises(InvalidChoice):
                    await model.choose_step(operation, target)
            assert await model.choose_step(operation, target) == ("open", None)

    asyncio.run(run())
    assert len(requests) == len(replies) and all(body == requests[0] for body in requests)


@pytest.mark.parametrize("provider", ["chat", "responses"])
def test_truncated_valid_id_is_incomplete(provider):
    data = response(provider, {"next": "a"})
    if provider == "chat":
        data["choices"][0]["finish_reason"] = "length"
    else:
        data["status"] = "incomplete"
    requests = []
    backend = endpoint(provider, [httpx.Response(200, json=data)], requests)

    async def run():
        async with backend.client, connect(backend) as model:
            with pytest.raises(InvalidChoice):
                await model.choose(DecisionQuestion("pick", "Choose", {}, {"a": "Notes", "aa": "Map"}))

    asyncio.run(run())
    assert len(requests) == 1


@pytest.mark.parametrize("provider", ["chat", "responses"])
def test_context_length_rejection_resends_the_complete_current_question_once(provider):
    length_error = httpx.Response(400, json={"error": {"code": "context_length_exceeded"}})
    requests = []
    backend = endpoint(provider, [{"next": "a"}, length_error, {"next": "b"}], requests)
    first = DecisionQuestion("pick", "Earlier round", {"folder": "Drafts"}, {"a": "Original"})
    second = DecisionQuestion("pick", "Current round", {"folder": "Drafts", "label": "New"}, {"b": "Map"}, PNG)

    async def run():
        async with backend.client, connect(backend) as model:
            assert await model.choose(first) == "a"
            assert await model.choose(second) == "b"

    asyncio.run(run())
    initial, rejected, rebuilt = (messages(body, provider) for body in requests)
    assert rejected[:-2] == initial
    assert len(rebuilt) == len(initial)
    prompt, image = rebuilt[-1]["content"]
    assert all(value in prompt["text"] for value in ("Current round", "Drafts", "New", "Map"))
    assert "Earlier round" not in str(rebuilt) and base64.b64encode(PNG).decode("ascii") in str(image)


@pytest.mark.parametrize("provider", PROVIDERS)
def test_screenshot_requires_explicit_image_configuration(provider):
    requests = []
    backend = endpoint(provider, [], requests, images=False)
    question = DecisionQuestion("document", "Which?", {}, {"a": "Notes"}, PNG)

    async def run():
        async with backend.client, connect(backend) as model:
            with pytest.raises(ValueError):
                await model.choose(question)

    asyncio.run(run())
    assert not requests


@pytest.mark.parametrize("provider", ["chat", "responses"])
def test_paired_update_preserves_json_types_and_republishes_a_changed_target_page(provider):
    requests = []
    backend = endpoint(provider, [{"operation": "open", "target": "a"}] * 2, requests)

    async def run():
        async with backend.client, connect(backend) as model:
            for value, node in [(0, "draft"), (False, "published")]:
                state = {"flag": value, "filters": {"items": [value]}}
                operation = DecisionQuestion("operation", "Which operation?", state, {"open": "Open"})
                target = DecisionQuestion(node, "Which document?", state, {"a": "Notes"})
                assert await model.choose_step(operation, target) == ("open", "a")

    asyncio.run(run())
    prompt = messages(requests[1], provider)[-1]["content"][0]["text"]
    update = json.loads(prompt.split("\n\n", 1)[0])["set"]
    assert update["flag"] is False and update["filters"]["items"][0] is False
    assert "published page (complete)" in prompt and 'a\t"Notes"' in prompt


@pytest.mark.parametrize("provider", ["chat", "responses"])
def test_single_question_replacing_a_paired_page_republishes_its_candidates(provider):
    op = DecisionQuestion("operation", "Next?", {}, {"open": "Open", "close": "Close"})
    target = DecisionQuestion("target", "Which entry?", {}, {"doc": "Document", "sheet": "Sheet"})
    single = DecisionQuestion("target", "Which folder?", {}, {"new": "New", "old": "Old"})
    requests = []
    pair = {"operation": "open", "target": "doc"}
    backend = endpoint(provider, [pair, {"next": "new"}, pair], requests)

    async def run():
        async with backend.client, connect(backend) as model:
            await model.choose_step(op, target)
            await model.choose(single)
            await model.choose_step(op, target)

    asyncio.run(run())
    prompt = messages(requests[-1], provider)[-1]["content"][0]["text"]
    assert "Document" in prompt and "Sheet" in prompt
