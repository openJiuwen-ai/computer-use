# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""CLI configuration; model objects use openJiuwen's native configuration."""

import json
import os
from importlib.resources import files
from pathlib import Path

from .models import ModelCatalog, SelectionError

ASR_MODEL_DIR_ENV = "JIUWEN_CUA_ASR_MODEL_DIR"


class MissingModel(ValueError):
    """The configuration is readable, but no model has been selected."""


def config_path() -> Path:
    default = Path.home() / ".computer-use" / "agent" / "config.yaml"
    legacy = default.with_suffix(".json")
    # Initialization must not hide an existing configuration behind an empty template.
    return legacy if not default.exists() and legacy.exists() else default


def _is_yaml(path: Path) -> bool:
    return path.suffix.lower() in {".yaml", ".yml"}


def initialize(path: Path):
    template = files("computer_use_agent.cli").joinpath("config.example.yaml").read_text(encoding="utf-8")
    if not _is_yaml(path):
        template = json.dumps(_parse_yaml(template, "config.example.yaml"), indent=2) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open("x", encoding="utf-8") as stream:
        path.chmod(0o600)
        stream.write(template)


def _parse_yaml(text: str, path: Path | str):
    import yaml

    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as error:
        # Parser excerpts may contain credentials before CLI redaction is available.
        mark = getattr(error, "problem_mark", None)
        location = f"{path}:{mark.line + 1}:{mark.column + 1}" if mark else str(path)
        raise ValueError(f"Invalid YAML configuration at {location}") from None


def _document(path: Path | None = None):
    selected = path or config_path()
    if path is None and not selected.exists():
        return {}
    return parse_document(selected, selected.read_text(encoding="utf-8"))


def parse_document(path: Path, text: str) -> dict:
    value = _parse_yaml(text, path) if _is_yaml(path) else json.loads(text)
    if not isinstance(value, dict):
        raise TypeError("Agent configuration must be a mapping.")
    return value


def serialize_document(path: Path, document: dict) -> str:
    if _is_yaml(path):
        import yaml

        return yaml.safe_dump(document, allow_unicode=True, sort_keys=False)
    return json.dumps(document, ensure_ascii=False, indent=2) + "\n"


def read(path: Path | None = None):
    # Host preferences must not change the default panel or enter model settings.
    value = _document(path)
    value.pop("async_agent", None)
    value.pop("asr", None)
    return value


def asr_model_dir(path: Path | None = None, *, document: dict | None = None) -> str | None:
    """Resolve relative to the active configuration before launching the dictation worker."""
    if document is None:
        try:
            document = _document(path)
        except (OSError, TypeError, ValueError):
            # A separate realtime profile remains usable even if the ordinary file cannot be read.
            return ""
    section = document.get("asr", {})
    if isinstance(section, dict) and "model_dir" not in section:
        return None
    directory = section.get("model_dir") if isinstance(section, dict) else None
    # An explicit but invalid setting must fail only in dictation, never select the download path.
    if not isinstance(directory, str) or not directory.strip() or "\0" in directory:
        return ""
    try:
        return str((path or config_path()).resolve().parent / Path(directory).expanduser())
    except (OSError, RuntimeError, ValueError):
        return ""


def desktop_by_default():
    preferences = _document().get("async_agent")
    return isinstance(preferences, dict) and preferences.get("start_by_default") is True


def load(path: Path | None = None, *, overrides=None, model_id=None):
    value = read(path)
    catalog = ModelCatalog.parse(value)
    supplied = {key: content for key, content in (overrides or {}).items() if content is not None}
    if catalog:
        settings = catalog.ordinary(model_id)
        if any(key in supplied and supplied[key] != settings.get(key) for key in ("provider", "api_base")):
            raise SelectionError("请通过 --model-id 切换服务或地址，以免混用其他模型的凭据。")
        return {**settings, **supplied}
    if model_id is not None:
        raise SelectionError("--model-id 需要配置 models。")
    environment = {
        "model": os.getenv("MODEL_NAME") or os.getenv("OPENAI_MODEL"),
        "provider": os.getenv("MODEL_PROVIDER"),
        "api_base": os.getenv("API_BASE") or os.getenv("OPENAI_BASE_URL"),
        "api_key": os.getenv("API_KEY") or os.getenv("OPENAI_API_KEY"),
    }
    for key, content in environment.items():
        if content:
            value[key] = content
    value.update(supplied)
    if not str(value.get("model", "")).strip():
        raise MissingModel(f"Set model in {path or config_path()}, pass --model, or set MODEL_NAME.")
    return value


def client_settings(value, native_client):
    """Translate the documented top-level timeout keys into client settings.

    `model_timeout` used to be accepted and then dropped on the floor, so every
    provider stream kept the SDK's short idle budget.  A gateway that thinks for
    more than that budget aborts the whole task mid-trajectory, which is what
    killed a drawio run after three otherwise fine attempts.  Explicit
    `model_client_config` keys always win; these are only defaults.
    """
    settings = dict(native_client)
    budget = value.get("model_timeout")
    if isinstance(budget, (int, float)) and budget > 0:
        settings.setdefault("timeout", float(budget))
        settings.setdefault("stream_idle_timeout", float(budget))
        # Waiting for the first frame is a different risk from a stalled body:
        # cap it below the whole-call budget so a dead endpoint fails while the
        # task still has time to retry.  The cap was 120s, which was too tight
        # for this gateway on a large history: five scored attempts across the
        # 12-03/12-04 batches died at exactly 120.0s with chunk_count=0 and were
        # discarded as infra, while the identical task passed on the next try.
        # 300s is the library default and still leaves 300s of the 600s call.
        if "stream_first_chunk_timeout" not in settings:
            cap = value.get("stream_first_chunk_timeout") or 300.0
            settings["stream_first_chunk_timeout"] = float(min(float(cap), budget))
    retries = value.get("model_max_retries")
    if isinstance(retries, int) and retries > 0:
        settings.setdefault("max_retries", retries)
    return settings


def build(value, *, workspace):
    from openjiuwen.core.foundation.llm import Model, ModelClientConfig, ModelRequestConfig

    from computer_use_agent import AgentConfig, McpConfig, RoutingConfig

    native_client = dict(value.get("model_client_config") or {})
    native_client.update(
        {
            "client_provider": value.get("provider", native_client.get("client_provider", "OpenAI")),
            "api_key": value.get("api_key", native_client.get("api_key", "")),
        }
    )
    if "api_base" in value:
        native_client["api_base"] = value["api_base"]
    native_client = client_settings(value, native_client)
    native_request = {**value.get("model_request_config", {}), "model": value["model"]}
    # Routine desktop steps do not need a long hidden reasoning trace. A config
    # can still set reasoning explicitly when a task needs it.
    # This relay ignores reasoning_effort=none and thinking.type=disabled, and
    # stops reasoning only when enable_thinking is false.
    if "reasoning" not in value.get("model_request_config", {}):
        native_request.setdefault("reasoning", {"mode": "disabled"})
        native_request.setdefault("enable_thinking", False)
    if "protocol" in value:
        native_client["api_mode"] = value["protocol"]
    model_type = Model
    if native_client.get("api_mode") == "responses":
        from .responses import ResponsesModel

        model_type = ResponsesModel
    model = model_type(
        model_client_config=ModelClientConfig(**native_client),
        model_config=ModelRequestConfig(**native_request),
    )
    # A dropped connection used to end the run: the SDK clients are built with
    # max_retries=0, so nothing between here and the provider tries again.
    # `model_stream_retries: 1` opts out; anything >= 2 sets the attempt count.
    from computer_use_agent.resilience import install_stream_retry

    attempts = value.get("model_stream_retries", 3)
    install_stream_retry(model, attempts=int(attempts) if isinstance(attempts, int) else 3)
    mcp = value.get("mcp")
    routing = value.get("routing")
    config = AgentConfig(
        allow_global_input=value.get("allow_global_input", True),
        input_mode=value.get("input_mode", "default"),
        browser=value.get("browser", False),
        browser_auto=value.get("browser_auto", True),
        browser_local_query=value.get("browser_local_query", True),
        browser_headless=value.get("browser_headless", False),
        browser_executable=value.get("browser_executable"),
        browser_backend=value.get("browser_backend", "playwright"),
        browser_timeout_ms=value.get("browser_timeout_ms", 15000),
        check_desktop=value.get("check_desktop", False),
        continuous_observation=value.get("continuous_observation", False),
        pause_on_user_input=value.get("pause_on_user_input", False),
        max_iterations=value.get("max_iterations", 40),
        context_window=value.get("context_window", 1_000_000),
        workspace=str(workspace),
        mcp=McpConfig(
            command=mcp["command"],
            args=tuple(mcp.get("args", ())),
            env=dict(mcp.get("env", {})),
            cwd=mcp.get("cwd"),
        )
        if mcp
        else None,
        routing=_routing_config(routing) if routing else RoutingConfig(),
    )
    return model, config


def _routing_config(value):
    from computer_use_agent import RoutingConfig

    allowed = {
        "enabled",
        "min_confidence",
        "refuse_floor",
        "refuse_after_attempts",
        "allow_destructive",
        "time_weight",
        "cost_weight",
        "exploration",
        "time_scale_s",
        "cost_scale",
        "gui_ops_estimate",
        "paths_file",
        "metrics_file",
        "auto_record_gui",
    }
    unknown = set(value) - allowed
    if unknown:
        raise ValueError(f"unknown routing settings: {sorted(unknown)}")
    return RoutingConfig(**value)
