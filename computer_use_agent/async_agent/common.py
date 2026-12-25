"""Public request serialization, client and archive utilities."""

import gzip
import hashlib
import json
import os
from pathlib import Path

import httpx

API = "https://api.deepseek.com/beta/chat/completions"


MODEL = "deepseek-flash"


def pack(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def load(path):
    return json.loads(gzip.decompress(Path(path).read_bytes()))


def error(exc):
    if isinstance(exc, BaseExceptionGroup):
        return [error(e) for e in exc.exceptions]
    return type(exc).__name__ + (": " + str(exc)[:130] if isinstance(exc, (RuntimeError, ValueError)) else "")


def client(api_key=None):
    token = (api_key or os.getenv("DEEPSEEK_API_KEY") or "").strip()
    if not token:
        raise ValueError("Set DEEPSEEK_API_KEY or pass api_key to AsyncAgent.")
    return httpx.AsyncClient(
        headers={"Authorization": "Bearer " + token},
        timeout=httpx.Timeout(35, connect=8),
        trust_env=False,
        follow_redirects=False,
        limits=httpx.Limits(max_connections=16, max_keepalive_connections=16, keepalive_expiry=40),
    )
