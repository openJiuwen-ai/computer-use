# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Test a synthetic image request or a realtime handshake without desktop or microphone input."""

import asyncio
import base64
import io
import json
from random import sample

import httpx
from PIL import Image

from .models import SelectionError

_TIMEOUT = 20
_MAX_BYTES = 256 * 1024
_PATHS = {"chat_completions": "/chat/completions", "responses": "/responses"}


def _payload(model, protocol):
    image = io.BytesIO()
    Image.new("RGB", (64, 64), "blue").save(image, "PNG")
    url = "data:image/png;base64," + base64.b64encode(image.getvalue()).decode("ascii")
    question = "请用一个词回答图片的颜色。"
    if protocol == "responses":
        field = "input"
        parts = [{"type": "input_text", "text": question}, {"type": "input_image", "image_url": url}]
    else:
        field = "messages"
        parts = [{"type": "text", "text": question}, {"type": "image_url", "image_url": {"url": url}}]
    return {"model": model, "stream": True, field: [{"role": "user", "content": parts}]}


def _headers(settings, protocol):
    client = settings.get("model_client_config") or {}
    headers = httpx.Headers({"Accept": "application/json"})
    custom = client.get("custom_headers")
    if custom:
        from openjiuwen.core.common.utils.header_utils import sanitize_headers

        if not isinstance(custom, dict):
            raise SelectionError("请检查模型配置中的自定义请求头。")
        headers.update(sanitize_headers(custom))
    key = "" if client.get("auth_mode") == "none" else settings.get("api_key")
    if protocol == "responses":
        # openJiuwen's Responses transport retains the SDK placeholder for keyless clients.
        headers["Accept"] = "application/json"
        key = key or "EMPTY"
    if key:
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _http_error(status):
    if 300 <= status < 400:
        return "服务返回重定向，请填写最终服务地址。"
    if status in (401, 403):
        return "认证失败，请检查 API Key 和模型访问权限。"
    if status in (404, 405):
        return "找不到模型或接口，请检查服务地址、协议和模型名。"
    if status in (400, 415, 422):
        return "请求被拒绝，请检查模型名、协议和图片输入支持。"
    if status == 429:
        return "服务限流或额度不足，请稍后重试。"
    if status in (408, 504):
        return "模型服务响应超时，请稍后重试。"
    return f"模型服务返回 HTTP {status}，请检查服务状态。"


async def _events(response):
    # Bound even an unterminated SSE line. Heartbeats count against the same budget.
    pending = b""
    size = 0
    async for chunk in response.aiter_bytes():
        size += len(chunk)
        if size > _MAX_BYTES:
            raise SelectionError("测试响应过长，请检查服务协议。")
        *lines, pending = (pending + chunk).split(b"\n")
        for line in lines:
            if not line.startswith(b"data:"):
                continue
            data = line[5:].strip()
            if data == b"[DONE]":
                return
            if data:
                try:
                    event = json.loads(data)
                except (ValueError, RecursionError):
                    raise SelectionError("无法解析流式回复，请检查服务协议。") from None
                if isinstance(event, dict):
                    yield event


def _has_text(event, protocol):
    if event.get("error") or event.get("type") in ("response.failed", "error"):
        raise SelectionError("模型返回错误，请检查模型名、权限和图片输入支持。")
    if protocol == "responses":
        text = event.get("delta") if event.get("type") == "response.output_text.delta" else None
    else:
        choices = event.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            return False
        delta = choices[0].get("delta")
        text = delta.get("content") if isinstance(delta, dict) else None
    return isinstance(text, str) and bool(text.strip())


async def _realtime(settings):
    from ..realtime.diagnostics import ServiceError
    from .realtime_config import ProfileError, profile_from_settings

    try:
        from websockets.exceptions import InvalidStatus, WebSocketException
    except ImportError:
        raise SelectionError("请安装实时模型所需的 websockets 组件。") from None

    try:
        profile = profile_from_settings({key: value for key, value in settings.items() if key != "protocol"})
        # Entering the session waits for session.updated. Leave without starting a turn.
        async with asyncio.timeout(_TIMEOUT), profile.session(timeout=_TIMEOUT):
            return "连接成功，实时服务已确认会话配置。"
    except TimeoutError:
        raise SelectionError("实时连接或等待会话确认超时。") from None
    except ProfileError as error:
        raise SelectionError(str(error)) from None
    except InvalidStatus as error:
        status = error.response.status_code
        if status in (400, 415, 422):
            raise SelectionError("实时连接被拒绝，请检查地址和模型名。") from None
        raise SelectionError(_http_error(status)) from None
    except ServiceError as error:
        if error.code in ("401", "403", "invalid_api_key", "InvalidApiKey", "AccessDenied"):
            raise SelectionError(_http_error(401)) from None
        raise SelectionError(error.message) from None
    except (WebSocketException, OSError, TypeError, ValueError, KeyError, RuntimeError):
        raise SelectionError("实时连接失败，请检查服务地址和实时协议。") from None


def _tiles():
    # The answer varies with each request and appears only in the generated pixels.
    palette = {"红": "red", "绿": "lime", "蓝": "blue", "黄": "yellow", "白": "white", "黑": "black"}
    (left, left_color), (right, right_color) = sample(list(palette.items()), 2)
    image = Image.new("RGB", (128, 128), left_color)
    image.paste(right_color, (64, 0, 128, 128))
    data = io.BytesIO()
    image.save(data, "JPEG")
    return data.getvalue(), left + right


async def _check_tiles(trace, actor, part, expected):
    from ..async_agent.pictures import image_usage
    from ..async_agent.wire import check_chunk, completion, file_rejection, request_headers, stream_chunk

    question = {"type": "text", "text": "按从左到右的顺序说出两个色块的颜色。仅回复两个汉字，每种颜色一个字。"}
    messages = [{"role": "user", "content": [part, question]}]
    spec = trace.provider
    body = completion(spec, actor, messages)
    images = image_usage(messages)
    headers = request_headers(spec, images)
    meta, pieces, end = {}, [], None
    async with trace.http.stream("POST", spec.endpoint, headers=headers, json=body) as response:
        if not response.is_success:
            if images.get("current_files") and await file_rejection(response):
                return False
            raise SelectionError(_http_error(response.status_code))
        async for event in _events(response):
            try:
                chunk = stream_chunk(spec, event, meta)
                check_chunk(chunk, end)
            except ValueError:
                raise SelectionError("流式回复异常，请检查协议和模型支持。") from None
            for choice in chunk.get("choices", []):
                pieces.append((choice.get("delta") or {}).get("content") or "")
                end = choice.get("finish_reason") or end
    if end != "stop":
        raise SelectionError("未收到完整的流式回复。")
    answer = "".join(pieces).strip().translate(str.maketrans("", "", "色，,、 。"))
    if answer != expected:
        raise SelectionError("模型已回复，但色块识别结果不符，未确认视觉能力。")
    return True


async def _desktop(settings):
    from ..async_agent.common import client
    from ..async_agent.pictures import ScreenFiles
    from ..async_agent.providers import capabilities
    from ..async_agent.wire import Trace
    from .async_session import AsyncModels

    spec, key = AsyncModels.connection(settings)
    files = ScreenFiles(spec, key)
    levels = capabilities(spec)["effort"] != "default"
    image_status = "使用内联图像"
    phase = "内联图像"
    try:
        async with client(spec, key) as http:
            trace = Trace(http, spec)
            files.begin(trace)
            actors = ("fast", "think") if levels or files.enabled else ("fast",)
            for actor in actors:
                phase = ("快速档" if actor == "fast" else "深度档") if levels else "服务默认档位"
                raw, expected = _tiles()
                url = "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")
                inline = {"type": "image_url", "image_url": {"url": url}}
                part = None
                if actor == "think" and files.enabled:
                    part = await files.upload(trace, raw)
                    if part:
                        phase += "文件引用"
                        image_status = "文件引用通过"
                    else:
                        image_status = "上传未确认，已改用内联图像"
                async with asyncio.timeout(_TIMEOUT):
                    if not await _check_tiles(trace, actor, part or inline, expected):
                        image_status = "文件引用被拒，已改用内联图像"
                        phase = "内联图像复测"
                        await _check_tiles(trace, actor, inline, expected)
    except SelectionError as error:
        raise SelectionError(f"{phase}测试未通过。{error}") from None
    except (TimeoutError, httpx.TimeoutException):
        raise SelectionError(f"{phase}测试超时。") from None
    except (httpx.HTTPError, httpx.InvalidURL, UnicodeError):
        raise SelectionError(f"{phase}连接失败，请检查服务地址和网络。") from None
    finally:
        await files.finish()
        await files.close()
    effort = "快慢档参数请求均通过" if levels else "使用服务默认档位"
    return f"连接成功，图像识别与流式回复通过。{effort}，{image_status}。"


async def test_connection(settings: dict, *, desktop=False) -> str:
    """Use the normalized settings from ModelStore.preview for a single explicit test."""
    protocol = settings.get("protocol", "chat_completions")
    if protocol == "realtime":
        return await _realtime(settings)
    if desktop:
        return await _desktop(settings)
    if protocol not in _PATHS:
        raise SelectionError("请选择模型服务支持的协议。")
    payload = _payload(settings["model"], protocol)
    try:
        url = settings["api_base"].rstrip("/") + _PATHS[protocol]
        transport = httpx.AsyncClient(headers=_headers(settings, protocol), follow_redirects=False, timeout=_TIMEOUT)
        async with asyncio.timeout(_TIMEOUT), transport, transport.stream("POST", url, json=payload) as response:
            if not response.is_success:
                raise SelectionError(_http_error(response.status_code))
            async for event in _events(response):
                if _has_text(event, protocol):
                    return "连接成功，已收到图文请求的流式回复。"
    except (TimeoutError, httpx.TimeoutException):
        raise SelectionError("连接或等待模型回复超时，请检查服务状态。") from None
    except (httpx.HTTPError, httpx.InvalidURL, UnicodeError):
        raise SelectionError("连接失败，请检查服务地址和网络。") from None
    raise SelectionError("未收到流式文本，请检查协议和模型的流式输出能力。")
