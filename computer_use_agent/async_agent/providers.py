"""Known endpoints and model capabilities. Recognition never chooses credentials."""

import re
from functools import lru_cache

import httpx

_HOSTS = {
    "api.deepseek.com": "deepseek",
    "dashscope.aliyuncs.com": "dashscope",
    "dashscope-intl.aliyuncs.com": "dashscope",
    "dashscope-us.aliyuncs.com": "dashscope",
    "cn-hongkong.dashscope.aliyuncs.com": "dashscope",
    "api.openai.com": "openai",
    "ark.cn-beijing.volces.com": "ark",
    "api.anthropic.com": "anthropic",
    "generativelanguage.googleapis.com": "gemini",
    "openrouter.ai": "openrouter",
}
_BASES = {
    "dashscope": "/compatible-mode/v1",
    "openai": "/v1",
    "ark": "/api/v3",
    "anthropic": "/v1",
    "gemini": "/v1beta",
    "openrouter": "/api/v1",
}
_ENDINGS = {"chat_completions": "/chat/completions", "responses": "/responses", "anthropic": "/messages"}


def _vendor(url):
    if url.scheme != "https" or url.port is not None:
        return "custom"
    if re.fullmatch(r"[\w-]+\.[\w-]+\.maas\.aliyuncs\.com", url.host):
        return "dashscope"
    return _HOSTS.get(url.host, "custom")


def endpoint(url, model, protocol):
    """Accept a base or an entire method URL, preserving any user-supplied gateway prefix."""
    if protocol not in (None, "auto", *_ENDINGS, "gemini"):
        raise ValueError("请选择支持的模型协议。")
    path, vendor = url.path.rstrip("/"), _vendor(url)
    method = next((p for p, suffix in _ENDINGS.items() if path.endswith(suffix)), None)
    if path.endswith((":streamGenerateContent", ":generateContent")):
        method = "gemini"
    if protocol in (None, "auto"):
        if vendor == "gemini" and not path.endswith("/openai"):
            default = "gemini"
        elif vendor == "anthropic" or path.removesuffix("/v1").endswith("/anthropic"):
            default = "anthropic"
        else:
            default = "chat_completions"
        protocol = method or default
    if method and protocol != method:
        raise ValueError("模型接口地址和协议不一致。")
    if method and method != "gemini":
        return str(url), protocol
    base = str(url).rstrip("/")
    if not path:
        base += _BASES.get(vendor, "")
    if protocol == "gemini":
        name = model.removeprefix("models/")
        if not re.fullmatch(r"[\w-][\w.-]*", name):
            raise ValueError("请填写 Gemini 模型名称。")
        if method:
            if path.rsplit(":", 1)[0].rsplit("/", 1)[-1] != name:
                raise ValueError("Gemini 地址中的模型和所填模型名称不一致。")
            base = base.rsplit("/", 1)[0]
        elif not path.endswith("/models"):
            if not path and vendor != "gemini":
                base += "/v1beta"
            base += "/models"
        return f"{base}/{name}:streamGenerateContent?alt=sse", protocol
    if protocol == "anthropic" and not base.endswith("/v1"):
        if vendor == "deepseek" and not path:
            base += "/anthropic"
        base += "/v1"
    if vendor == "gemini" and not base.endswith("/openai"):
        base += "/openai"
    return base + _ENDINGS[protocol], protocol


def _model(vendor, model):
    """Return visual input support and the fastest supported reasoning setting."""
    if vendor == "deepseek":
        if model in ("deepseek-flash", "deepseek-v4-flash", "deepseek-v4-flash-vision-exp"):
            return "supported", "switch"
        if model in ("deepseek-v4-pro", "deepseek-chat", "deepseek-reasoner"):
            return "unsupported", None
    if vendor == "dashscope":
        if model.startswith(("qwen4-", "qwen3.8-")):
            return "supported", "none"
        if model.startswith(("qwen3.5-", "qwen3.6-", "qwen3.7-", "qwen3-vl-")):
            fixed = any(tag in model for tag in ("instruct", "thinking", "preview"))
            return "supported", None if fixed else "switch"
        if model.startswith(("qwen-vl-", "qwen2.5-vl-")):
            return "supported", None
    if vendor == "ark":
        if model.startswith(("doubao-seed-1-6", "doubao-seed-2-", "doubao-seed-evolving")):
            return "supported", "switch"
        if model.startswith("deepseek-v4-1-flash-"):
            return "supported", "none"
    if vendor == "anthropic" and model.startswith("claude-"):
        if re.search(r"-(?:opus|sonnet|haiku)-[5-9]", model):
            return "supported", "low"
        if re.search(r"-4(?:[.-]|$)|-3[.-]7", model):
            return "supported", "switch"
        if model.startswith("claude-3-"):
            return "supported", None
    if vendor == "gemini":
        if model.startswith(("gemini-3", "gemini-4", "gemini-helium", "gemini-2.5-pro")):
            return "supported", "low"
        if model.startswith("gemini-2.5-flash"):
            return "supported", "switch"
        if model.startswith(("gemini-1.5-", "gemini-2.0-")):
            return "supported", None
    if vendor == "openai":
        if model.startswith(("gpt-3.5", "text-embedding-", "o1-mini", "o1-preview", "o3-mini")):
            return "unsupported", None
        if re.match(r"gpt-5(?:\.|-|$)", model):
            if any(tag in model for tag in ("-pro", "-chat", "-codex")):
                return "supported", None
            if model.startswith("gpt-5."):
                return "supported", "none" if re.match(r"gpt-5\.[1-5]\b", model) else "low"
            return "supported", "minimal"
        if re.match(r"(?:gpt-6|o[13]|o4-mini)\b", model):
            return "supported", "low"
        if model.startswith(("gpt-4o", "gpt-4.1", "gpt-4-turbo")):
            return "supported", None
    if vendor == "openrouter":
        brand, _, name = model.partition("/")
        if brand in {"google", "qwen", "anthropic", "openai", "deepseek"}:
            origin = {"google": "gemini", "qwen": "dashscope"}.get(brand, brand)
            return _model(origin, name.split(":")[0])
    return "unknown", None


def _file_endpoint(vendor, url):
    if vendor == "deepseek":
        return re.fullmatch(r"/(?:(?:v1|beta)/)?(?:chat/completions|responses)", url.path)
    if vendor == "dashscope":
        return url.host in {"dashscope.aliyuncs.com", "dashscope-intl.aliyuncs.com"} and (
            url.path == "/compatible-mode/v1/chat/completions"
        )
    if vendor == "ark":
        return url.path in ("/api/v3/chat/completions", "/api/v3/responses")
    if vendor == "openai":
        return url.path == "/v1/responses"
    if vendor == "anthropic":
        return url.path == "/v1/messages"
    return vendor == "gemini" and url.path.startswith("/v1beta/models/") and url.path.endswith(":streamGenerateContent")


@lru_cache(maxsize=128)
def _profile(provider):
    url = httpx.URL(provider.endpoint)
    vendor, protocol = _vendor(url), provider.protocol
    vision, mode = _model(vendor, provider.model.lower().removeprefix("models/"))
    images = vendor if vision == "supported" and _file_endpoint(vendor, url) else "inline"
    foreign_messages = protocol == "anthropic" and vendor not in ("anthropic", "deepseek")
    foreign_gemini = protocol == "gemini" and vendor != "gemini"
    claude_compat = vendor == "anthropic" and protocol != "anthropic"
    if foreign_messages or foreign_gemini or claude_compat:
        mode = None
    if mode == "switch" and (protocol == "responses" or vendor == "openrouter"):
        mode = "minimal" if vendor == "ark" else "none"
    return vendor, vision, mode, images


def capabilities(provider):
    vendor, vision, mode, images = _profile(provider)
    return {
        "vendor": vendor,
        "protocol": provider.protocol,
        "vision": vision,
        "images": images,
        "effort": "switch" if mode == "switch" else "levels" if mode else "default",
        "usage": vendor != "custom",
    }


def reasoning(provider, fast):
    """Translate a Serial role to the same provider fields used by the desktop background agent."""
    if provider.reasoning_modes is not None:
        return desktop_reasoning(provider, provider.reasoning_modes[int(fast)])
    return _reasoning_fields(provider, not fast, compatible=False)


def desktop_reasoning(provider, enabled):
    return _reasoning_fields(provider, enabled, compatible=True)


def _reasoning_fields(provider, enabled, *, compatible):
    vendor, vision, mode, _ = _profile(provider)
    protocol = provider.protocol
    fast = not enabled
    use_standard_effort = compatible and protocol in ("chat_completions", "responses")
    if use_standard_effort and not mode and vision == "unknown":
        # Unlisted models use the OpenAI-compatible effort field. Known fixed models omit it.
        mode = "none"
    if not mode:
        return {}
    if protocol == "anthropic":
        if mode == "switch" and fast:
            return {"thinking": {"type": "disabled"}}
        if vendor != "deepseek" and mode == "switch" and not re.search(r"-4[.-][6-9]\b", provider.model):
            return {"thinking": {"type": "enabled", "budget_tokens": 2048}}
        return {"thinking": {"type": "adaptive"}, "output_config": {"effort": "low" if fast else "high"}}
    if protocol == "gemini":
        if "gemini-2.5-" in provider.model:
            return {"thinkingBudget": (128 if mode == "low" else 0) if fast else 8192}
        return {"thinkingLevel": "LOW" if fast else "HIGH"}
    if mode == "switch" and protocol == "chat_completions":
        if vendor in ("deepseek", "ark"):
            result = {"thinking": {"type": "disabled" if fast else "enabled"}}
            if not fast and (vendor == "deepseek" or provider.model.startswith("doubao-seed-2-")):
                result["reasoning_effort"] = "high"
            return result
        if vendor == "dashscope":
            return {"enable_thinking": not fast}
    level = ("none" if mode == "switch" else mode) if fast else "high"
    if protocol == "responses" or vendor == "openrouter":
        return {"reasoning": {"effort": level}}
    return {"reasoning_effort": level}
