"""Project the public transcript to each protocol, normalize only public text and usage back."""

import re

from .history import SUMMARY_LIMIT
from .providers import capabilities, reasoning


def _part(part, protocol):
    kind = part["type"]
    if kind == "text":
        if protocol == "gemini":
            return {"text": part["text"]}
        return {"type": "input_text" if protocol == "responses" else "text", "text": part["text"]}
    if kind == "file":
        fid = part["file_id"]
        if protocol == "gemini":
            return {"fileData": {"mimeType": "image/jpeg", "fileUri": fid}}
        if protocol == "anthropic":
            return {"type": "image", "source": part}
        if protocol == "responses":
            return {"type": "input_image", "file_id": fid}
        return {"type": "image_url", "image_url": {"file_id": fid}}
    url = part["image_url"]["url"]
    if protocol == "responses":
        return {"type": "input_image", "image_url": url}
    if protocol == "chat_completions":
        return part
    header, data = url.split(",", 1)
    mime = header.removeprefix("data:").removesuffix(";base64")
    if protocol == "gemini":
        return {"inlineData": {"mimeType": mime, "data": data}}
    return {"type": "image", "source": {"type": "base64", "media_type": mime, "data": data}}


def _message(message, protocol):
    role, parts = message["role"], message["content"]
    if isinstance(parts, list):
        parts = [_part(p, protocol) for p in parts]
    elif protocol == "gemini":
        parts = [{"text": parts}]
    if protocol == "gemini":
        return {"role": "model" if role == "assistant" else role, "parts": parts}
    return {"role": role, "content": parts}


def completion(provider, actor, messages):
    protocol, model = provider.protocol, provider.model
    caps = capabilities(provider)
    vendor = caps["vendor"]
    effort = reasoning(provider, actor == "fast")
    summary = actor == "summary"
    if protocol == "chat_completions":
        if caps["images"] == "ark":
            messages = [_message(m, protocol) for m in messages]
        body = {"model": model, "messages": messages, "stream": True}
        if caps["usage"]:
            body["stream_options"] = {"include_usage": True}
        body.update(effort)
        if vendor in ("deepseek", "dashscope") and caps["vision"] == "supported":
            body["stop"] = ["\nEND"]
            if actor in ("think", "fast"):
                body["stop"].extend(["\nuser实际回执：", "\n实际回执：{"])
        if summary:
            body["max_completion_tokens" if vendor == "openai" else "max_tokens"] = SUMMARY_LIMIT
        return body
    if protocol == "responses":
        body = {"model": model, "input": [_message(m, protocol) for m in messages], "stream": True, **effort}
        if vendor in ("openai", "dashscope", "ark"):
            body["store"] = False
        if summary:
            body["max_output_tokens"] = SUMMARY_LIMIT
        return body
    system = None
    if messages and messages[0]["role"] == "system":
        system, messages = messages[0]["content"], messages[1:]
    items = [_message(m, protocol) for m in messages]
    if protocol == "anthropic":
        body = {"model": model, "messages": items, "stream": True, "max_tokens": SUMMARY_LIMIT, **effort}
        if system:
            body["system"] = system
        return body
    config = {"thinkingConfig": effort} if effort else {}
    if summary:
        config["maxOutputTokens"] = SUMMARY_LIMIT
    body = {"contents": items}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if config:
        body["generationConfig"] = config
    return body


def _usage(usage):
    details = usage.get("output_tokens_details") or {}
    return {
        "prompt_tokens": usage.get("input_tokens"),
        "prompt_tokens_details": usage.get("input_tokens_details"),
        "completion_tokens": usage.get("output_tokens"),
        "completion_tokens_details": {
            "reasoning_tokens": details.get("reasoning_tokens", details.get("thinking_tokens"))
        },
        "total_tokens": usage.get("total_tokens"),
    }


def _delta(text=None, reason=False, end=None, *, usage=None, model=None):
    delta = {"content": text, "reasoning_content": bool(reason)}
    return {"choices": [{"delta": delta, "finish_reason": end}], "usage": usage, "model": model}


def _responses(event):
    kind = event.get("type", "")
    if kind == "response.incomplete":
        response = event.get("response") or {}
        if (response.get("incomplete_details") or {}).get("reason") == "max_output_tokens":
            return _delta(end="length", usage=_usage(response.get("usage") or {}))
    if kind == "response.output_text.delta":
        return _delta(event["delta"])
    if kind.startswith("response.reasoning") and kind.endswith(".delta"):
        return _delta(reason=event.get("delta"))
    if kind in ("response.output_item.added", "response.output_item.done") and event["item"]["type"] not in (
        "reasoning",
        "message",
    ):
        raise ValueError("Unexpected response output")
    if kind == "response.completed":
        response = event.get("response") or {}
        if response.get("error") or response.get("status", "completed") != "completed":
            raise ValueError("Incomplete response")
        for item in response.get("output") or ():
            if item.get("type") not in ("reasoning", "message") or item.get("status") not in (None, "completed"):
                raise ValueError("Unexpected response output")
        usage = response.get("usage")
        return _delta(end="stop", usage=_usage(usage) if usage else None, model=response.get("model"))
    if kind in ("response.failed", "response.incomplete", "response.cancelled") or re.search(
        r"\.(?:function_call|refusal|tool_call)", kind
    ):
        raise ValueError("Invalid response stream")
    return {}


def _anthropic(event, meta):
    kind, delta = event.get("type"), event.get("delta") or {}
    if kind == "content_block_start" and event["content_block"]["type"] not in (
        "text",
        "thinking",
        "redacted_thinking",
    ):
        raise ValueError("Unexpected content block")
    if kind == "content_block_delta":
        if delta.get("type") == "text_delta":
            return _delta(delta["text"])
        if delta.get("type") == "thinking_delta":
            return _delta(reason=True)
        if delta.get("type") == "input_json_delta":
            raise ValueError("Unexpected tool call")
    if kind in ("message_start", "message_delta"):
        message = event.get("message") or event
        if delta.get("stop_reason"):
            meta["stop_reason"] = delta["stop_reason"]
        raw = meta.setdefault("message_usage", {})
        raw.update(message.get("usage") or {})
        usage = _usage(raw)
        hit = raw.get("cache_read_input_tokens")
        if usage["prompt_tokens"] is not None:
            usage["prompt_tokens"] += (hit or 0) + (raw.get("cache_creation_input_tokens") or 0)
        usage["prompt_cache_hit_tokens"] = hit
        return _delta(usage=usage, model=message.get("model"))
    if kind == "message_stop":
        if meta.get("stop_reason") == "max_tokens":
            return _delta(end="length")
        if meta.get("stop_reason") not in ("end_turn", "stop_sequence"):
            raise ValueError("Incomplete message")
        return _delta(end="stop")
    return {}


def _gemini(event):
    candidates = event.get("candidates", [])
    if len(candidates) > 1 or (event.get("promptFeedback") or {}).get("blockReason"):
        raise ValueError("Invalid candidate stream")
    item = candidates[0] if candidates else {}
    if item.get("index", 0) != 0:
        raise ValueError("Unexpected candidate")
    text, reason = [], False
    for part in (item.get("content") or {}).get("parts", []):
        if part.get("thought"):
            reason = True
        elif "text" in part:
            text.append(part["text"])
        elif set(part) != {"thoughtSignature"}:
            raise ValueError("Unexpected candidate part")
    finish = item.get("finishReason")
    if finish not in (None, "STOP", "MAX_TOKENS"):
        raise ValueError("Incomplete candidate")
    raw, usage = event.get("usageMetadata"), None
    if raw:
        usage = {
            "prompt_tokens": raw.get("promptTokenCount"),
            "prompt_cache_hit_tokens": raw.get("cachedContentTokenCount"),
            "completion_tokens": raw.get("candidatesTokenCount"),
            "completion_tokens_details": {"reasoning_tokens": raw.get("thoughtsTokenCount")},
            "total_tokens": raw.get("totalTokenCount"),
        }
    end = {"STOP": "stop", "MAX_TOKENS": "length"}.get(finish)
    return _delta("".join(text), reason, end, usage=usage, model=event.get("modelVersion"))


def stream_chunk(provider, event, meta):
    """Return one Chat-shaped event for both the connection probe and the production stream."""
    if not isinstance(event, dict) or event.get("error") is not None or event.get("type") == "error":
        raise ValueError("Invalid completion stream")
    if provider.protocol == "chat_completions":
        return event
    try:
        if provider.protocol == "responses":
            return _responses(event)
        if provider.protocol == "anthropic":
            return _anthropic(event, meta)
        return _gemini(event)
    except (KeyError, TypeError, AttributeError, IndexError):
        raise ValueError("Invalid completion stream") from None
