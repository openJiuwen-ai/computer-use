# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""CLI configuration; model objects use openJiuwen's native configuration."""

import json
import os
from importlib.resources import files
from pathlib import Path


def config_path() -> Path:
    return Path.home() / ".computer-use" / "agent" / "config.json"


def initialize(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open("x", encoding="utf-8") as stream:
        path.chmod(0o600)
        stream.write(files("computer_use_agent.cli").joinpath("config.example.json").read_text(encoding="utf-8"))


def load(path: Path | None = None, *, overrides=None):
    selected = path or config_path()
    value = json.loads(selected.read_text(encoding="utf-8")) if selected.exists() else {}
    if path is not None and not path.exists():
        raise FileNotFoundError(path)
    if not isinstance(value, dict):
        raise TypeError("Agent configuration must be a JSON object.")
    environment = {
        "model": os.getenv("MODEL_NAME") or os.getenv("OPENAI_MODEL"),
        "provider": os.getenv("MODEL_PROVIDER"),
        "api_base": os.getenv("API_BASE") or os.getenv("OPENAI_BASE_URL"),
        "api_key": os.getenv("API_KEY") or os.getenv("OPENAI_API_KEY"),
    }
    for key, content in environment.items():
        if content:
            value[key] = content
    value.update({key: content for key, content in (overrides or {}).items() if content is not None})
    model = value.get("model")
    # build() hands the raw value to the model request, and str() used to turn
    # None, False and [] into the non-empty text "None", "False" and "[]".
    if not isinstance(model, str) or not model.strip():
        raise ValueError(f"Set model in {selected}, pass --model, or set MODEL_NAME.")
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
    model = Model(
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
        browser=value.get("browser", False),
        browser_headless=value.get("browser_headless", False),
        browser_executable=value.get("browser_executable"),
        browser_backend=value.get("browser_backend", "playwright"),
        browser_timeout_ms=value.get("browser_timeout_ms", 15000),
        check_desktop=value.get("check_desktop", False),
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
