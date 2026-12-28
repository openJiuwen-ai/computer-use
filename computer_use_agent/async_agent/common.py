"""Public request serialization, client and archive utilities."""

import hashlib
import json
import os
from dataclasses import dataclass

import httpx


@dataclass(frozen=True)
class Provider:
    name: str
    endpoint: str
    model: str
    key_env: str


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


def pack(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def error(exc):
    if isinstance(exc, BaseExceptionGroup):
        return [error(e) for e in exc.exceptions]
    return type(exc).__name__ + (": " + str(exc)[:130] if isinstance(exc, (RuntimeError, ValueError)) else "")


def client(provider, api_key=None):
    token = (api_key or os.getenv(provider.key_env) or "").strip()
    if not token:
        raise ValueError(f"Set {provider.key_env} or pass api_key to AsyncAgent.")
    return httpx.AsyncClient(
        headers={"Authorization": "Bearer " + token},
        timeout=httpx.Timeout(35, connect=8),
        trust_env=False,
        follow_redirects=False,
        limits=httpx.Limits(max_connections=16, max_keepalive_connections=16, keepalive_expiry=40),
    )
