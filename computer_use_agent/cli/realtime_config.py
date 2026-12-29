# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Select the realtime transport independently of the ordinary Agent's model and credentials."""

import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from ..realtime import dashscope_realtime, openai_realtime
from . import config
from .models import MODE_MIGRATION, ModelCatalog, SelectionError


class ProfileError(ValueError):
    """Safe to display in the panel. Never include file contents or service diagnostics."""


def realtime_url(provider, base_url=None, workspace_id=None, region=None):
    """The transport appends the selected model as a query parameter."""
    if not base_url:
        if provider == "openai":
            return "wss://api.openai.com/v1/realtime"
        workspace = workspace_id or os.getenv("DASHSCOPE_WORKSPACE_ID", "")
        if not re.fullmatch(r"[a-zA-Z0-9-]{1,63}", workspace):
            raise ProfileError("请填写百炼工作空间 ID 或完整 WebSocket 地址。")
        base_url = f"wss://{workspace}.{region or 'cn-beijing'}.maas.aliyuncs.com/api-ws/v1/realtime"
    try:
        address = urlsplit(base_url)
        local = address.hostname in {"localhost", "127.0.0.1", "::1"}
        if address.scheme != "wss" and not (local and address.scheme == "ws"):
            raise ValueError
        if not address.hostname or address.username is not None or address.port == 0:
            raise ValueError
        if any(c in base_url for c in ("?", "#", "\\")) or any(c.isspace() for c in base_url):
            raise ValueError
    except ValueError:
        raise ProfileError("请填写完整的 wss:// 地址，本机也可使用 ws://，无需添加查询参数。") from None
    return base_url


def _dashscope(profile, **options):
    return dashscope_realtime.DashScopeRealtime(
        workspace_id=profile.workspace_id or os.getenv("DASHSCOPE_WORKSPACE_ID", ""),
        model=profile.model,
        region=profile.region,
        **options,
    )


def _openai(profile, **options):
    return openai_realtime.OpenAIRealtime(model=profile.model, **options)


@dataclass(frozen=True)
class Adapter:
    label: str
    default_model: str
    create: Callable
    credentials: str
    supports_incremental: bool
    regions: tuple[str, ...] = ()


ADAPTERS = {
    "dashscope": Adapter(
        "百炼",
        dashscope_realtime.DEFAULT_MODEL,
        _dashscope,
        "DASHSCOPE_API_KEY 和 DASHSCOPE_WORKSPACE_ID",
        dashscope_realtime.DashScopeRealtime.supports_incremental,
        ("cn-beijing", "ap-southeast-1"),
    ),
    "openai": Adapter(
        "OpenAI",
        openai_realtime.DEFAULT_MODEL,
        _openai,
        "OPENAI_REALTIME_API_KEY",
        openai_realtime.OpenAIRealtime.supports_incremental,
    ),
}


@dataclass(frozen=True)
class RealtimeProfile:
    provider: str
    model: str
    region: str | None
    max_calls: int | None = None
    api_base: str | None = None
    api_key: str | None = field(default=None, repr=False)
    workspace_id: str | None = None

    @property
    def label(self):
        return f"{ADAPTERS[self.provider].label} · {self.model}"

    @property
    def supports_incremental(self):
        return ADAPTERS[self.provider].supports_incremental

    def session(self, **options):
        adapter = ADAPTERS[self.provider]
        key = self.api_key
        if key is None and not self.api_base:
            env = "OPENAI_REALTIME_API_KEY" if self.provider == "openai" else "DASHSCOPE_API_KEY"
            key = os.getenv(env, "")
        if self.api_base and not key and urlsplit(self.api_base).hostname not in {"127.0.0.1", "::1", "localhost"}:
            raise ProfileError("请为该实时服务单独填写 API Key。")
        try:
            return adapter.create(self, api_key=key or "", endpoint=self.api_base, **options)
        except ValueError:
            raise ProfileError(f"请检查 {adapter.credentials}，然后重新启动。") from None


def _settings(path, unified, model_id):
    legacy = path or os.getenv("JIUWEN_CUA_REALTIME_CONFIG")
    try:
        if unified is not None or model_id is not None or not legacy:
            catalog = ModelCatalog.parse(config.read(unified))
            if catalog:
                return catalog.realtime(model_id)
            if unified is not None or model_id is not None:
                raise ProfileError("请在 --config 中配置实时模型，旧文件请用 --realtime-config。")
        file = Path(legacy).expanduser() if legacy else config.config_path().with_name("realtime.json")
        data = config.read(file) if legacy or file.exists() else {}
        if "api_key" in data:
            raise ProfileError("请在模型管理中保存密钥，或使用实时服务的环境变量。")
        return data
    except (ProfileError, SelectionError) as error:
        raise ProfileError(str(error)) from None
    except (OSError, RuntimeError, TypeError, ValueError):
        raise ProfileError("无法读取实时模型配置，请检查文件路径和 YAML 或 JSON 格式。") from None


def load_profile(path=None, *, unified=None, model_id=None, provider=None, model=None, region=None):
    return profile_from_settings(_settings(path, unified, model_id), provider=provider, model=model, region=region)


def profile_from_settings(settings, *, provider=None, model=None, region=None):
    if isinstance(settings, dict) and "interaction_mode" in settings:
        raise ProfileError(MODE_MIGRATION)
    fields = {"provider", "model", "region", "max_calls", "api_base", "api_key", "workspace_id"}
    if not isinstance(settings, dict) or settings.keys() - fields:
        raise ProfileError("实时配置含不支持的字段，请检查模型设置。")
    max_calls = None
    if "max_calls" in settings:
        settings = settings.copy()
        max_calls = settings.pop("max_calls")
        if isinstance(max_calls, bool) or not isinstance(max_calls, int) or max_calls < 1:
            raise ProfileError("实时模型的 max_calls 须为正整数，省略时不限制工具调用次数。")
    if not all(isinstance(item, str) and (item.strip() or name == "api_key") for name, item in settings.items()):
        raise ProfileError("实时模型配置值须为非空字符串。")
    configured = settings.get("provider", "dashscope").lower()
    if provider is not None and provider != configured:
        # A CLI provider override must not accidentally borrow another provider's model or region.
        settings = {}
    provider = provider if provider is not None else configured
    if provider not in ADAPTERS:
        raise ProfileError("未知实时模型服务，请将 provider 设为 " + " 或 ".join(ADAPTERS) + "。")
    adapter = ADAPTERS[provider]
    if model is None:
        model = settings.get("model", adapter.default_model)
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,127}", model):
        raise ProfileError("请检查实时模型名称 model。")
    if region is None:
        region = settings.get("region", adapter.regions[0] if adapter.regions else None)
    if region is not None and region not in adapter.regions:
        raise ProfileError("当前实时模型服务不支持该 region，请检查地域配置。")
    workspace = settings.get("workspace_id")
    if workspace and (provider != "dashscope" or not re.fullmatch(r"[a-zA-Z0-9-]{1,63}", workspace)):
        raise ProfileError("请检查百炼工作空间 ID。")
    endpoint = settings.get("api_base")
    if endpoint:
        endpoint = realtime_url(provider, endpoint, workspace, region)
    return RealtimeProfile(provider, model, region, max_calls, endpoint, settings.get("api_key"), workspace)
