"""Public request serialization, client and archive utilities."""

import hashlib
import json
import os
from dataclasses import dataclass

import httpx


class ModelTimeout(TimeoutError):
    """The model stopped making observable progress. No unconfirmed decision can dispatch."""


@dataclass(frozen=True)
class Provider:
    name: str
    endpoint: str
    model: str
    key_env: str | None = None


PROVIDERS = {
    "deepseek": Provider(
        "deepseek", "https://api.deepseek.com/beta/chat/completions", "deepseek-flash", "DEEPSEEK_API_KEY"
    ),
    "bailian": Provider(
        "bailian",
        "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
        "qwen4-35b-a3b",
        "DASHSCOPE_API_KEY",
    ),
}


def resolve_provider(name=None, *, base_url=None, model=None):
    """Presets own their credentials and request extensions, even for look-alike model IDs."""
    if name is None:
        name = "deepseek" if base_url is None and model is None else "custom"
    if name in PROVIDERS and base_url is None and model is None:
        return PROVIDERS[name]
    if name != "custom":
        raise ValueError("Use a preset or choose custom with base_url and model.")
    if not isinstance(model, str) or not model.strip() or not model.isprintable():
        raise ValueError("请输入模型 ID。")
    if not isinstance(base_url, str) or not base_url.strip():
        raise ValueError("请输入模型服务的 Base URL。")
    try:
        url = httpx.URL(base_url.strip().rstrip("/"))
    except httpx.InvalidURL:
        raise ValueError("模型服务地址无效。") from None
    if (
        url.scheme not in {"http", "https"}
        or not url.host
        or url.userinfo
        or any(char in base_url.strip() for char in ("?", "#", "\\", " "))
    ):
        raise ValueError("请使用不含凭据、查询参数和片段的 HTTP(S) 地址。")
    endpoint = str(url)
    if not endpoint.endswith("/chat/completions"):
        endpoint += "/chat/completions"
    return Provider("custom", endpoint, model.strip())


def pack(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def error(exc):
    if isinstance(exc, BaseExceptionGroup):
        return [error(e) for e in exc.exceptions]
    return type(exc).__name__ + (": " + str(exc)[:130] if isinstance(exc, (RuntimeError, ValueError)) else "")


def client(provider, api_key=None):
    token = (api_key or "").strip()
    if not token and provider.key_env:
        token = os.getenv(provider.key_env, "").strip()
    if provider.key_env and not token:
        raise ValueError(f"Set {provider.key_env} or pass api_key to AsyncAgent.")
    return httpx.AsyncClient(
        headers={"Authorization": "Bearer " + token} if token else {},
        timeout=httpx.Timeout(35, connect=8),
        trust_env=False,
        follow_redirects=False,
        limits=httpx.Limits(max_connections=16, max_keepalive_connections=16, keepalive_expiry=40),
    )
