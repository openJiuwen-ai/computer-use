# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Select the realtime transport independently of the ordinary Agent's model and credentials."""

import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..realtime import dashscope_realtime, openai_realtime
from . import config
from .models import MODE_MIGRATION, ModelCatalog, SelectionError


class ProfileError(ValueError):
    """Safe to display in the panel. Never include file contents or service diagnostics."""


def _dashscope(profile, **options):
    return dashscope_realtime.DashScopeRealtime(
        workspace_id=os.getenv("DASHSCOPE_WORKSPACE_ID", ""),
        api_key=os.getenv("DASHSCOPE_API_KEY", ""),
        model=profile.model,
        region=profile.region,
        **options,
    )


def _openai(profile, **options):
    return openai_realtime.OpenAIRealtime(
        api_key=os.getenv("OPENAI_REALTIME_API_KEY", ""), model=profile.model, **options
    )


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

    @property
    def label(self):
        return f"{ADAPTERS[self.provider].label} · {self.model}"

    @property
    def supports_incremental(self):
        return ADAPTERS[self.provider].supports_incremental

    def session(self, **options):
        adapter = ADAPTERS[self.provider]
        try:
            return adapter.create(self, **options)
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
        return config.read(file) if legacy or file.exists() else {}
    except (ProfileError, SelectionError) as error:
        raise ProfileError(str(error)) from None
    except (OSError, RuntimeError, TypeError, ValueError):
        raise ProfileError("无法读取实时模型配置，请检查文件路径和 YAML 或 JSON 格式。") from None


def load_profile(path=None, *, unified=None, model_id=None, provider=None, model=None, region=None):
    return profile_from_settings(_settings(path, unified, model_id), provider=provider, model=model, region=region)


def profile_from_settings(settings, *, provider=None, model=None, region=None):
    if isinstance(settings, dict) and "interaction_mode" in settings:
        raise ProfileError(MODE_MIGRATION)
    fields = {"provider", "model", "region", "max_calls"}
    if not isinstance(settings, dict) or settings.keys() - fields:
        raise ProfileError("实时配置仅支持 provider、model、region、max_calls，密钥请通过环境变量设置。")
    max_calls = None
    if "max_calls" in settings:
        settings = settings.copy()
        max_calls = settings.pop("max_calls")
        if isinstance(max_calls, bool) or not isinstance(max_calls, int) or max_calls < 1:
            raise ProfileError("实时模型的 max_calls 须为正整数，省略时不限制工具调用次数。")
    if not all(isinstance(item, str) and item.strip() for item in settings.values()):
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
    return RealtimeProfile(provider, model, region, max_calls)
