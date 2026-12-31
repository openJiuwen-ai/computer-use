# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Edit desktop profiles without exposing secrets or changing the current session."""

import os
import tempfile
from contextlib import suppress
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from . import config
from .models import _CONNECTION_KEYS, ModelCatalog, SelectionError, credential

DEFAULT_EXECUTION = "foreground"
_CHANGED = "模型配置已被其他程序更改，请重新启动后再编辑。"


def execution_fields(execution=DEFAULT_EXECUTION):
    return {"executionMode": execution, "globalInput": execution == "foreground"}


def _text(value, name, limit, *, required=False):
    if not isinstance(value, str) or not value.isprintable() or len(value) > limit:
        raise SelectionError(f"请检查{name}。")
    text = value.strip()
    if required and not text:
        raise SelectionError(f"请检查{name}。")
    return text


def _base_url(value):
    try:
        url = urlsplit(value)
        valid = url.scheme in {"http", "https"} and url.hostname and url.username is None and url.port != 0
    except ValueError:
        valid = False
    if not valid or any(char.isspace() or char in "?#\\" for char in value):
        raise SelectionError("请填写 HTTP 或 HTTPS 服务地址，地址中请勿包含凭据、查询参数或片段。")
    # The client supplies the operation path, including when the user changes protocols.
    value = value.rstrip("/")
    for suffix in ("/chat/completions", "/responses"):
        if url.path.rstrip("/").endswith(suffix):
            return value.removesuffix(suffix).rstrip("/")
    return value


def _realtime(entry):
    from .realtime_config import ProfileError, profile_from_settings, realtime_url

    try:
        fields = ("provider", "model", "api_base", "workspace_id", "region")
        profile = profile_from_settings({k: entry[k] for k in fields if k in entry})
        return profile.api_base or realtime_url(profile.provider, None, profile.workspace_id, profile.region)
    except ProfileError as error:
        raise SelectionError(str(error)) from None


def _client(entry):
    value = entry.get("model_client_config")
    return value if isinstance(value, dict) else {}


def _provider(entry):
    if entry.get("protocol") == "realtime":
        value = entry.get("provider", "dashscope")
        return value.lower() if isinstance(value, str) else ""
    return entry.get("provider", _client(entry).get("client_provider", "OpenAI"))


def _endpoint(entry):
    address = entry.get("api_base", _client(entry).get("api_base"))
    try:
        if entry.get("protocol") == "realtime":
            return _realtime(entry)
        return _base_url(address) if isinstance(address, str) and address else ""
    except SelectionError:
        # A malformed address can contain a credential. Let the user replace it in the editor.
        return ""


def _key_source(entry):
    if entry.get("api_key_ref"):
        return {"api_key_ref": entry["api_key_ref"]}
    if entry.get("api_key_env"):
        return {"api_key_env": entry["api_key_env"]}
    value = entry.get("api_key", _client(entry).get("api_key"))
    if value:
        return {"api_key": value}
    if entry.get("protocol") == "realtime" and not entry.get("api_base"):
        name = {"openai": "OPENAI_REALTIME_API_KEY", "dashscope": "DASHSCOPE_API_KEY"}.get(_provider(entry))
        if name and os.getenv(name):
            return {"api_key_env": name}
    return {}


def _flat_model(settings):
    entry = {k: v for k, v in settings.items() if k in _CONNECTION_KEYS}
    for name in ("API_KEY", "OPENAI_API_KEY", "QWEN_API_KEY"):
        if entry.get("api_key") and os.getenv(name) == entry["api_key"]:
            entry.pop("api_key")
            entry["api_key_env"] = name
            break
    return entry


def _read_bytes(path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _realtime_entry(event, previous, model, address):
    provider = event.get("provider")
    if provider not in ("openai", "dashscope"):
        raise SelectionError("请选择有效的实时模型服务。")
    entry = {"protocol": "realtime", "model": model, "provider": provider}
    if provider == "dashscope":
        entry["region"] = event.get("region") or "cn-beijing"
        workspace = _text(event.get("workspaceId", ""), "工作空间 ID", 63)
        if workspace:
            entry["workspace_id"] = workspace
    if address:
        entry["api_base"] = address
    # Persist the exact endpoint that was validated, even if a workspace came from the environment.
    entry["api_base"] = _realtime(entry)
    if "max_calls" in previous:
        entry["max_calls"] = previous["max_calls"]
    return entry


def _ordinary_options(entry, previous, clear, *, replace_key):
    # Keep provider options for an edit, but don't forward custom headers to a new endpoint.
    client = _client(previous).copy()
    entry["provider"] = _provider(previous)
    entry.update((k, v) for k, v in previous.items() if k not in _CONNECTION_KEYS)
    if "model_request_config" in previous:
        entry["model_request_config"] = previous["model_request_config"]
    for field in ("api_key", "api_base", "api_mode"):
        client.pop(field, None)
    if clear:
        client.pop("custom_headers", None)
    has_auth = _key_source(entry) or client.get("custom_headers")
    if replace_key:
        client.pop("auth_mode", None)
    elif clear or (not has_auth and client.get("auth_mode") in (None, "api_key")):
        client["auth_mode"] = "none"
    if client:
        entry["model_client_config"] = client


def _import_desktop_models(entries, preferences, *, seed):
    """Expand key-only presets into shared connections on the first explicit save."""
    from computer_use_agent.async_agent.common import PROVIDERS

    saved = preferences.pop("models", {})
    if not isinstance(saved, dict):
        raise SelectionError("请检查桌面助手的模型列表。")
    if seed and not saved:
        saved = {k: {"api_key_env": v.key_env} for k, v in PROVIDERS.items() if os.getenv(v.key_env, "").strip()}
    for name, item in saved.items():
        if not isinstance(item, dict) or item.get("protocol", "chat_completions") != "chat_completions":
            raise SelectionError("独立桌面助手需要 Chat Completions 模型。")
        entry = dict(item, protocol="chat_completions")
        if name in PROVIDERS and "api_base" not in entry:
            spec = PROVIDERS[name]
            entry.update(model=spec.model, api_base=spec.endpoint)
        if isinstance(entry.get("api_base"), str):
            entry["api_base"] = entry["api_base"].rstrip("/").removesuffix("/chat/completions")
        entry.setdefault("provider", "OpenAI")
        if not _key_source(entry):
            entry.setdefault("model_client_config", {"auth_mode": "none"})
        key = name
        while key in entries and entries[key] != entry:
            key = f"desktop-{key}"
        if preferences.get("default_model") == name:
            preferences["default_model"] = key
        entries[key] = entry


def _desktop_spec(address, model, protocol):
    from computer_use_agent.async_agent.common import resolve_provider

    try:
        spec = resolve_provider("custom", base_url=address, model=model, protocol=protocol)
    except ValueError as error:
        raise SelectionError(str(error)) from None
    if spec.protocol not in ("chat_completions", "responses"):
        raise SelectionError("桌面助手仅支持 Chat Completions 和 Responses 协议。")
    return spec


def inspect_profile(event):
    """Pure local discovery, including for unsaved profiles. Never resolve or accept credentials."""
    from computer_use_agent.async_agent.providers import capabilities

    return capabilities(_desktop_spec(event.get("baseUrl"), event.get("model"), event.get("protocol")))


def _available(catalog, key):
    protocol = catalog.protocol(key)
    if protocol == "realtime":
        return True
    if protocol not in ("chat_completions", "responses"):
        return False
    entry = catalog.entries[key]
    address = _endpoint(entry)
    if address and "protocol" not in entry:
        try:
            _desktop_spec(address, entry["model"], _client(entry).get("api_mode"))
        except SelectionError:
            return False
    return protocol == "chat_completions" or bool(address)


class ModelStore:
    """Keep a host-only catalog snapshot and commit a validated replacement atomically."""

    def __init__(self, path: Path, catalog: ModelCatalog | None, *, settings=None, realtime=None, desktop=False):
        try:
            self.path = path.resolve()
            self._snapshot = _read_bytes(self.path)
            data = self._snapshot_document()
        except (OSError, TypeError, ValueError):
            raise SelectionError("请检查配置文件的格式和读取权限。") from None
        self.desktop = desktop
        self._preferences = data.pop("async_agent", {})
        self.asr_model_dir = config.asr_model_dir(self.path, document=data)
        self._asr = {"asr": data.pop("asr")} if "asr" in data else {}
        if not isinstance(self._preferences, dict):
            raise SelectionError("请检查桌面助手的 async_agent 配置。")
        root = ModelCatalog.parse(data)
        if not desktop and root != catalog:
            raise SelectionError(_CHANGED)
        if not data and (desktop or self._preferences.get("models")):
            self._preferences["start_by_default"] = True
        if root:
            self._shared_common = root.common
            entries = root.entries.copy()
        else:
            self._shared_common = {k: v for k, v in data.items() if k not in _CONNECTION_KEYS}
            entries = {}
            ordinary = settings or data
            if ordinary.get("model"):
                entries["normal"] = _flat_model(ordinary)
            if realtime:
                entry = {"protocol": "realtime", "provider": realtime.provider, "model": realtime.model}
                for field in ("region", "workspace_id", "api_base", "max_calls"):
                    value = getattr(realtime, field)
                    if value is not None:
                        entry[field] = value
                entries["realtime"] = entry
        default = root.default if root else next(iter(entries), None)
        if "models" in self._preferences or (desktop and not entries):
            _import_desktop_models(entries, self._preferences, seed=desktop and not entries)
        if entries and default is None:
            default = self._preferences.get("default_model")
            if not isinstance(default, str) or default not in entries:
                default = next(iter(entries))
        self.common = {} if desktop else self._shared_common
        self._full = (
            ModelCatalog.parse(dict(self._shared_common, models=entries, default_model=default)) if entries else None
        )
        self.catalog = self._visible_catalog()

    def _visible_catalog(self):
        if not self.desktop or not self._full:
            return self._full
        entries = {k: v for k, v in self._full.entries.items() if _available(self._full, k)}
        if not entries:
            return None
        # Older configurations may have a separate default for the desktop assistant.
        default = self._preferences.get("default_model")
        if not isinstance(default, str) or default not in entries:
            default = self._full.default if self._full.default in entries else next(iter(entries))
        return ModelCatalog(entries, default, self.common)

    def panel(self, selected):
        fields = {"manageModels": True}
        if self.desktop:
            fields.update(asyncAgent=True, chatOnly=False, **execution_fields())
        if not self.catalog:
            return dict(fields, defaultModel="", modelId="", models=[])
        result = self.catalog.panel(selected)
        for item in result["models"]:
            entry = self.catalog.entries[item["id"]]
            item.update(
                baseUrl=_endpoint(entry),
                provider=_provider(entry),
                region=entry.get("region", ""),
                workspaceId=entry.get("workspace_id", ""),
                hasKey=bool(_key_source(entry)),
                editable=True,
            )
            if self.desktop and item["mode"] == "normal":
                with suppress(SelectionError):
                    item["capabilities"] = inspect_profile(item)
        return dict(result, **fields, defaultModel=self.catalog.default)

    def _existing(self, key):
        if not isinstance(key, str) or not self.catalog or key not in self.catalog.entries:
            raise SelectionError("找不到所选模型。")
        return self.catalog.entries[key]

    def _draft(self, event):
        key = event.get("modelId", "")
        previous = self._existing(key) if key != "" else {}
        protocol = event.get("protocol")
        if protocol not in ("chat_completions", "responses", "realtime") and not (self.desktop and protocol == "auto"):
            raise SelectionError("请选择有效的模型协议。")
        if self.desktop and previous and (protocol == "realtime") != (previous.get("protocol") == "realtime"):
            raise SelectionError("请选择有效的模型协议。")
        model = _text(event.get("model"), "模型名称", 512, required=True)
        label = _text(event.get("label", ""), "模型别名", 128)
        address = _text(event.get("baseUrl", ""), "服务地址", 2048)
        secret = _text(event.get("apiKey", ""), "API Key", 4096)
        if secret and (not secret.isascii() or " " in secret):
            raise SelectionError("请检查 API Key。")
        clear = event.get("clearKey") is True
        if protocol == "realtime":
            entry = _realtime_entry(event, previous, model, address)
        else:
            if self.desktop:
                protocol = _desktop_spec(address, model, protocol).protocol
            entry = {"protocol": protocol, "model": model, "api_base": _base_url(address)}
        if label:
            entry["label"] = label
        same = entry["api_base"] == _endpoint(previous)
        if protocol == "realtime":
            same = same and _provider(previous) == entry["provider"]
        source = _key_source(previous)
        if secret:
            entry["api_key"] = secret
        elif not clear and source:
            if not same:
                raise SelectionError("服务地址已更改，请重新输入 API Key 或选择清除密钥。")
            entry.update(source)
        if protocol == "realtime":
            if not _key_source(entry) and urlsplit(entry["api_base"]).hostname not in {"localhost", "127.0.0.1", "::1"}:
                raise SelectionError("请为该实时服务单独填写 API Key。")
        else:
            _ordinary_options(entry, previous if same else {}, clear, replace_key=bool(secret))
        return key, entry

    def preview(self, event):
        key, entry = self._draft(event)
        draft = ModelCatalog({key: entry}, key, self.common)
        if entry["protocol"] == "realtime":
            return dict(draft.realtime(key), protocol="realtime")
        return draft.ordinary(key)

    def save(self, event):
        key, entry = self._draft(event)
        key = key or uuid4().hex
        entries = self.catalog.entries.copy() if self.catalog else {}
        previous = entries.get(key, {})
        entries[key] = entry
        secret = entry.pop("api_key", None)
        if secret:
            entry["api_key_ref"] = uuid4().hex
        try:
            if secret:
                credential("set", key, entry, secret)
                if credential("get", key, entry) != secret:
                    raise SelectionError("系统凭据库未能保存 API Key。")
            self._write(entries, self.catalog.default if self.catalog else key)
        except SelectionError:
            if secret:
                self._forget(key, entry)
            raise
        if previous.get("api_key_ref") != entry.get("api_key_ref"):
            self._forget(key, previous)
        return key

    @staticmethod
    def _forget(key, entry):
        if entry.get("api_key_ref"):
            # An unavailable backend must not invalidate the already committed catalog.
            with suppress(SelectionError):
                credential("delete", key, entry)

    def set_default(self, key):
        self._existing(key)
        self._write(self.catalog.entries, key)

    def delete(self, key, selected):
        previous = self._existing(key)
        if key == selected or len(self.catalog.entries) == 1:
            raise SelectionError("请先切换到其他模型。")
        entries = self.catalog.entries.copy()
        del entries[key]
        default = self.catalog.default
        if default == key:
            default = selected if selected in entries else next(iter(entries))
        self._write(entries, default)
        self._forget(key, previous)

    def set_asr_model_dir(self, directory: str | None):
        """Edit only the host setting, without migrating a flat profile or saving inferred credentials."""
        if directory == self.asr_model_dir:
            # Reload sends the resolved path. Keep the original relative or home-relative spelling.
            self.check_snapshot()
            return
        document = self._snapshot_document()
        previous = document.pop("asr", None)
        section = dict(previous) if isinstance(previous, dict) else {}
        if directory is None:
            section.pop("model_dir", None)
        else:
            section["model_dir"] = directory
        asr = {"asr": section} if section else {}
        document.update(asr)
        self._replace(document)
        self._asr = asr
        self.asr_model_dir = directory

    def _snapshot_document(self):
        # Only a missing file starts a new profile. An empty file must still pass format validation.
        if self._snapshot is None:
            return {}
        return config.parse_document(self.path, self._snapshot.decode("utf-8"))

    def check_snapshot(self):
        if _read_bytes(self.path) != self._snapshot:
            raise SelectionError(_CHANGED)

    def _write(self, entries, default):
        preferences = self._preferences.copy()
        desktop_default = preferences.pop("default_model", None)
        if self.desktop and self._full:
            # Apply just the visible edits, retaining hidden profiles and their order.
            visible = self.catalog.entries if self.catalog else {}
            merged = {k: v for k, v in self._full.entries.items() if k not in visible or k in entries}
            merged.update(entries)
            entries = merged
            # Keep an existing desktop override or a shared default hidden from this panel.
            previous = self.catalog.default if self.catalog else None
            if self._full.default in entries and self._full.default != previous:
                desktop_default, default = default, self._full.default
            else:
                desktop_default = None
        document = dict(self._shared_common, models=entries, default_model=default)
        catalog = ModelCatalog.parse(document)
        # Editing a shared profile alone must not reset a separate desktop choice.
        if not self.desktop and self._full and default != self._full.default:
            if _available(catalog, default):
                desktop_default = None
            elif _available(self._full, self._full.default):
                desktop_default = self._full.default
        known = isinstance(desktop_default, str) and desktop_default in entries
        if known and desktop_default != default and _available(catalog, desktop_default):
            preferences["default_model"] = desktop_default
        if preferences:
            document["async_agent"] = preferences
        document.update(self._asr)
        self._replace(document)
        self._preferences = preferences
        self._full = catalog
        self.catalog = self._visible_catalog()

    def _replace(self, document):
        encoded = config.serialize_document(self.path, document).encode("utf-8")
        temporary = None
        try:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as output:
                temporary = Path(output.name)
                output.write(encoded)
            self.check_snapshot()
            temporary.replace(self.path)
            self._snapshot = encoded
        except OSError:
            raise SelectionError("无法写入模型配置，请检查目录权限和磁盘空间。") from None
        finally:
            if temporary:
                with suppress(OSError):
                    temporary.unlink(missing_ok=True)
