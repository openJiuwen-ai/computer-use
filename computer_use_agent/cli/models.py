# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The desktop and CLI share a catalog. Only the host resolves credential references."""

import hashlib
import os
import re
from dataclasses import dataclass


class SelectionError(ValueError):
    """Configuration diagnostic safe to display without echoing user input."""


MODE_MIGRATION = "请删除配置中的 interaction_mode。新版实时模型按服务能力处理语音，开启桌面操作后可提前执行明确的指令。"
_MODES = {
    "chat_completions": "normal",
    "responses": "normal",
    "anthropic": "normal",
    "gemini": "normal",
    "realtime": "realtime",
}
_CONNECTION_KEYS = {
    "protocol",
    "max_calls",
    "provider",
    "model",
    "label",
    "region",
    "workspace_id",
    "api_base",
    "api_key",
    "api_key_env",
    "api_key_ref",
    "model_client_config",
    "model_request_config",
}
_MODEL_KEYS = _CONNECTION_KEYS | {
    "model_timeout",
    "model_max_retries",
    "model_stream_retries",
    "stream_first_chunk_timeout",
    "context_window",
}


def _name(value):
    return isinstance(value, str) and bool(value.strip()) and value.isprintable()


def credential(action, key, entry, password=None):
    """Bind each local credential to its model ID and connection, including the derived DashScope address."""
    ref = entry.get("api_key_ref")
    if not isinstance(ref, str) or not re.fullmatch("[0-9a-f]{32}", ref):
        raise SelectionError("模型的系统凭据引用无效，请重新填写 API Key。")
    scope = hashlib.sha256(f"{key}\0{entry.get('provider')}\0{entry.get('api_base')}".encode()).hexdigest()
    service = f"openJiuwen CUA/{ref}/{scope}"
    try:
        import keyring

        if action == "get":
            return keyring.get_password(service, "api_key")
        if action == "set":
            return keyring.set_password(service, "api_key", password)
        if action == "delete":
            return keyring.delete_password(service, "api_key")
    except Exception:  # noqa: BLE001 - redact platform-specific credential errors before displaying them
        raise SelectionError("无法访问系统凭据库，请检查权限和本机凭据服务。") from None
    raise ValueError("Unknown credential operation")


@dataclass(frozen=True)
class ModelCatalog:
    entries: dict
    default: str
    common: dict

    @classmethod
    def parse(cls, data):
        if "interaction_mode" in data:
            raise SelectionError(MODE_MIGRATION)
        if "models" not in data:
            if "protocol" not in data:
                return None  # Legacy flat Agent configuration retains its environment overrides.
            data = {
                "models": {"default": {k: v for k, v in data.items() if k in _MODEL_KEYS}},
                **{k: v for k, v in data.items() if k not in _MODEL_KEYS},
            }
        entries = data["models"]
        if not isinstance(entries, dict) or not entries:
            raise SelectionError("models 必须是以模型 ID 为键的非空对象。")
        default = data.get("default_model", next(iter(entries)))
        if not _name(default) or default not in entries:
            raise SelectionError("default_model 必须指向已配置的模型 ID。")
        if _CONNECTION_KEYS.intersection(data):
            raise SelectionError("请将模型连接和认证配置分别放入 models 的对应条目。")
        for key, entry in entries.items():
            if not _name(key) or not isinstance(entry, dict) or not _name(entry.get("model")):
                raise SelectionError("模型 ID 和 model 必须是非空字符串。")
            if "interaction_mode" in entry:
                raise SelectionError(MODE_MIGRATION)
            if "label" in entry and not _name(entry["label"]):
                raise SelectionError("模型显示名称 label 必须是非空字符串。")
            protocol = entry.get("protocol", "chat_completions")
            if not isinstance(protocol, str) or protocol not in _MODES:
                raise SelectionError("请选择有效的模型协议。")
            if "api_key_ref" in entry and ("api_key" in entry or "api_key_env" in entry):
                raise SelectionError("同一模型只能指定一种 API Key 来源。")
            if "max_calls" in entry and protocol != "realtime":
                raise SelectionError("max_calls 仅适用于实时模型。")
            if entry.keys() - _MODEL_KEYS:
                raise SelectionError("请检查模型条目中的字段，桌面权限和 MCP 应在顶层设置。")
        return cls(entries, default, {k: v for k, v in data.items() if k not in {"models", "default_model"}})

    def mode(self, key):
        return _MODES[self.entries[key].get("protocol", "chat_completions")]

    def protocol(self, key):
        entry = self.entries[key]
        if "protocol" in entry:
            return entry["protocol"]
        client = entry.get("model_client_config")
        if isinstance(client, dict) and client.get("api_mode") == "responses":
            return "responses"
        return "chat_completions"

    def select(self, model_id=None, *, mode=None):
        if model_id is not None:
            if not isinstance(model_id, str) or model_id not in self.entries:
                raise SelectionError("找不到所选模型，请检查模型 ID。")
            if mode is None or self.mode(model_id) == mode:
                return model_id
        elif mode is None or self.mode(self.default) == mode:
            return self.default
        else:
            for key in self.entries:
                if self.mode(key) == mode:
                    return key
        raise SelectionError("当前入口需要实时模型。" if mode == "realtime" else "当前入口需要普通模型。")

    def panel(self, selected):
        return {
            "modelId": selected,
            "models": [
                {
                    "id": key,
                    "label": entry.get("label", entry["model"]),
                    "mode": self.mode(key),
                    "model": entry["model"],
                    "protocol": self.protocol(key),
                }
                for key, entry in self.entries.items()
            ],
        }

    def _connection(self, key, mode):
        key = self.select(key, mode=mode)
        settings = self.entries[key].copy()
        settings.pop("label", None)
        if "api_key_ref" in settings:
            secret = credential("get", key, settings)
            if not secret:
                raise SelectionError("找不到匹配的系统凭据，请重新填写 API Key。")
            settings.pop("api_key_ref")
            settings["api_key"] = secret
        elif "api_key_env" in settings:
            name = settings.pop("api_key_env")
            if not _name(name) or not os.getenv(name):
                raise SelectionError("请设置所选模型的 api_key_env 指定的环境变量。")
            settings["api_key"] = os.environ[name]
        return settings

    def ordinary(self, key):
        return {**self.common, **self._connection(key, "normal")}

    def realtime(self, key):
        settings = self._connection(key, "realtime")
        settings.pop("protocol")
        return settings
