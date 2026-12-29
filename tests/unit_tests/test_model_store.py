# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise profile changes against isolated files and a process-local credential backend."""

import json
import sys
from types import SimpleNamespace

import pytest

from computer_use_agent.cli import config
from computer_use_agent.cli.model_store import ModelStore
from computer_use_agent.cli.models import ModelCatalog, SelectionError


@pytest.fixture(autouse=True)
def credentials(monkeypatch):
    for name in ("MODEL_NAME", "OPENAI_MODEL", "API_BASE", "OPENAI_BASE_URL", "API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    values = {}
    backend = SimpleNamespace(
        get_password=lambda service, user: values.get((service, user)),
        set_password=lambda service, user, password: values.__setitem__((service, user), password),
        delete_password=lambda service, user: values.pop((service, user)),
    )
    monkeypatch.setitem(sys.modules, "keyring", backend)
    return values


def open_store(path, settings=None):
    catalog = ModelCatalog.parse(config.read(path)) if path.exists() else None
    return ModelStore(path, catalog, settings=settings)


def form(model_id="", **fields):
    return {
        "modelId": model_id,
        "baseUrl": "https://test.invalid/v1",
        "model": "vision",
        "label": "视觉模型",
        "protocol": "chat_completions",
        "apiKey": "",
        **fields,
    }


@pytest.mark.parametrize("extension", ["yaml", "json"])
def test_setup_save_edit_restart_and_delete(tmp_path, credentials, extension):
    path = tmp_path / "agent" / f"config.{extension}"
    store = open_store(path)
    assert store.catalog is None and store.panel("")["models"] == []
    event = form(apiKey="first-secret", baseUrl="https://test.invalid/v1/chat/completions/")
    assert store.preview(event)["api_key"] == "first-secret"
    assert not path.exists() and not credentials
    first = store.save(event)
    assert store.catalog.default == first
    assert "first-secret" not in path.read_text(encoding="utf-8")
    store = open_store(path)
    assert config.load(path)["api_key"] == "first-secret"
    panel = store.panel(first)
    assert panel["manageModels"] and panel["defaultModel"] == first
    assert panel["models"][0]["hasKey"] and panel["models"][0]["baseUrl"] == "https://test.invalid/v1"
    assert "first-secret" not in str(panel) and "api_key_ref" not in str(panel)
    assert store.save(form(first, protocol="responses", model="other")) == first
    assert config.load(path)["api_key"] == "first-secret"
    assert config.load(path)["protocol"] == "responses"
    store.save(form(first, apiKey="new-secret"))
    assert list(credentials.values()) == ["new-secret"]
    second = store.save(form(model="local", label="", baseUrl="http://localhost:8000/v1"))
    assert config.load(path, model_id=second)["model_client_config"]["auth_mode"] == "none"
    assert store.catalog.default == first
    store.set_default(second)
    assert open_store(path).catalog.default == second
    with pytest.raises(SelectionError):
        store.delete(second, second)
    store.set_default(first)
    store.delete(first, second)
    assert not credentials and open_store(path).catalog.default == second
    assert config.load(path)["model"] == "local"


@pytest.mark.parametrize("flat", [True, False])
def test_model_edits_share_desktop_presets_without_mixing_credentials(tmp_path, flat):
    path = tmp_path / "config.json"
    desktop = {"models": {"deepseek": {"api_key": "desktop-only"}}}
    model = {"model": "legacy", "api_base": form()["baseUrl"]}
    data = model if flat else {"models": {"work": model}}
    path.write_text(json.dumps(dict(data, async_agent=desktop)), encoding="utf-8")
    store = open_store(path, config.load(path))
    key = store.catalog.default
    assert "async_agent" not in store.common
    assert "desktop-only" not in str(store.preview(form(key)))
    store.save(form(key))
    document = json.loads(path.read_text(encoding="utf-8"))
    assert "models" not in document.get("async_agent", {})
    assert config.load(path, model_id="deepseek")["api_key"] == "desktop-only"
    assert "api_key" not in config.load(path)
    assert "desktop-only" not in str(store.panel(key))


def test_empty_template_allows_setup_with_original_desktop_preferences(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text('model: ""\napi_base: https://test.invalid/v1\nallow_global_input: false\nmodel_timeout: 320\n')
    with pytest.raises(config.MissingModel):
        config.load(path)
    store = open_store(path)
    assert not store.preview(form())["allow_global_input"]
    store.save(form())
    settings = config.load(path)
    assert not settings["allow_global_input"] and settings["model_timeout"] == 320


def test_flat_environment_settings_preserve_key_source_and_advanced_fields(tmp_path, monkeypatch, credentials):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "model": "old",
                "api_base": "https://test.invalid/v1",
                "max_iterations": 11,
                "model_request_config": {"temperature": 0.6},
            }
        )
    )
    monkeypatch.setenv("API_KEY", "private-env-value")
    store = open_store(path, config.load(path))
    assert store.catalog.default == "normal"
    store.save(form("normal"))
    assert not credentials
    assert "private-env-value" not in path.read_text(encoding="utf-8")
    assert config.read(path)["models"]["normal"]["api_key_env"] == "API_KEY"
    monkeypatch.setenv("API_KEY", "changed")
    settings = config.load(path)
    assert settings["api_key"] == "changed" and settings["max_iterations"] == 11
    assert settings["model_request_config"] == {"temperature": 0.6}


def test_editing_alias_preserves_the_existing_authentication_method(tmp_path):
    path = tmp_path / "config.json"
    client = {"auth_mode": "openai_account_oauth"}
    entry = {"model": "vision", "protocol": "responses", "api_base": form()["baseUrl"], "model_client_config": client}
    path.write_text(json.dumps({"models": {"work": entry}}))
    store = open_store(path)
    store.save(form("work", protocol="responses", label="办公室"))
    assert config.load(path)["model_client_config"] == client


def test_changed_endpoint_never_inherits_old_credentials(tmp_path, credentials):
    path = tmp_path / "config.yaml"
    store = open_store(path)
    key = store.save(form(apiKey="secret"))
    changed = form(key, baseUrl="https://different.invalid/v1")
    for operation in (store.preview, store.save):
        with pytest.raises(SelectionError):
            operation(changed)
    assert config.load(path)["api_key"] == "secret"
    path.write_text(path.read_text(encoding="utf-8").replace("test.invalid", "different.invalid"), encoding="utf-8")
    with pytest.raises(SelectionError):
        config.load(path)
    with pytest.raises(SelectionError):
        store.save(form(key, apiKey="abc"))
    assert list(credentials.values()) == ["secret"]


def test_clear_nested_key_and_replace_without_sending_old_headers(tmp_path):
    path = tmp_path / "config.json"
    original = {
        "model": "old",
        "model_client_config": {
            "api_key": "first",
            "api_base": "https://test.invalid/v1",
            "custom_headers": {"Authorization": "private"},
        },
    }
    path.write_text(json.dumps({"models": {"existing": original}}))
    store = open_store(path)
    changed = form("existing", baseUrl="https://new.invalid/v1", clearKey=True)
    assert "private" not in str(store.preview(changed))
    store.save(changed)
    assert not store.panel("existing")["models"][0]["hasKey"]
    assert "first" not in path.read_text(encoding="utf-8")
    store.save(dict(changed, apiKey="replacement", clearKey=False))
    settings = config.load(path)
    assert settings["api_key"] == "replacement" and settings.get("model_client_config", {}).get("auth_mode") != "none"


def test_preserve_realtime_entries_and_reject_invalid_requests(tmp_path):
    path = tmp_path / "config.json"
    voice = {"protocol": "realtime", "model": "realtime-a", "region": "cn-beijing"}
    path.write_text(json.dumps({"models": {"voice": voice}, "default_model": "voice"}))
    store = open_store(path)
    assert store.panel("voice")["models"][0]["editable"]
    for field in (
        {"modelId": "unknown"},
        {"protocol": "realtime"},
        {"model": " "},
        {"baseUrl": "https://my-secret@test.invalid/v1"},
        {"baseUrl": "https://test.invalid/v1?key=my-secret"},
        {"baseUrl": "file:///my-secret"},
        {"baseUrl": "http://localhost:badport"},
        {"apiKey": "my-secret\nabc"},
    ):
        with pytest.raises(SelectionError) as error:
            store.save(form(**field))
        assert "my-secret" not in str(error.value)
    store.save(form())
    assert config.read(path)["models"]["voice"] == voice


def test_realtime_uses_dedicated_endpoint_and_supports_alias_changes(tmp_path, credentials):
    path = tmp_path / "config.json"
    store = open_store(path)
    event = form(
        protocol="realtime",
        provider="dashscope",
        baseUrl="wss://ws.test.invalid/realtime",
        workspaceId="test-workspace",
        region="cn-beijing",
        apiKey="rt-secret",
        label="会议",
    )
    assert store.preview(event)["api_key"] == "rt-secret"
    key = store.save(event)
    store = open_store(path)
    settings = store.catalog.realtime(key)
    assert "protocol" not in settings and settings["api_key"] == "rt-secret"
    assert settings["workspace_id"] == "test-workspace" and settings["api_base"] == event["baseUrl"]
    visible = store.panel(key)["models"][0]
    assert visible["provider"] == "dashscope" and visible["workspaceId"] == "test-workspace"
    assert "rt-secret" not in str(visible)
    event.update(modelId=key, label="会议语音", apiKey="")
    store.save(event)
    assert store.panel(key)["models"][0]["label"] == "会议语音"
    with pytest.raises(SelectionError):
        store.save(dict(event, provider="openai"))
    store.save(dict(event, provider="openai", apiKey="new-rt", baseUrl="ws://localhost:8000/realtime"))
    assert list(credentials.values()) == ["new-rt"]
    assert "workspace_id" not in store.catalog.realtime(key)
    store.save(form(key, apiKey="text-key"))
    assert "region" not in store.catalog.ordinary(key)
    assert list(credentials.values()) == ["text-key"]


def test_official_realtime_environment_kept_only_for_unchanged_endpoint(tmp_path, monkeypatch):
    monkeypatch.setenv("DASHSCOPE_WORKSPACE_ID", "demo-workspace")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "env-secret")
    path = tmp_path / "config.yaml"
    path.write_text("models:\n  voice: {protocol: realtime, model: test, provider: dashscope}\n")
    store = open_store(path)
    old = store.panel("voice")["models"][0]
    assert old["hasKey"] and old["baseUrl"].startswith("wss://demo-workspace.cn-beijing.")
    edit = form("voice", provider="dashscope", protocol="realtime", baseUrl=old["baseUrl"])
    assert store.preview(edit)["api_key"] == "env-secret"
    store.save(edit)
    assert "env-secret" not in path.read_text(encoding="utf-8")
    assert store.catalog.entries["voice"]["api_key_env"] == "DASHSCOPE_API_KEY"
    with pytest.raises(SelectionError):
        store.save(dict(edit, workspaceId="secret@example.invalid"))
    with pytest.raises(SelectionError):
        store.preview(dict(edit, baseUrl="wss://other.invalid", clearKey=True))
    local = dict(edit, baseUrl="ws://127.0.0.1:8100/v1/realtime", clearKey=True)
    assert not store.preview(local).get("api_key")


def test_rename_existing_preserves_provider_and_advanced_request(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_KEY", "private")
    path = tmp_path / "config.yaml"
    path.write_text(
        "models:\n  text:\n    model: test\n    provider: dashscope\n    api_base: https://test.invalid/v1\n"
        "    api_key_env: TEST_KEY\n    model_client_config: {timeout: 120}\n    model_timeout: 300\n"
    )
    store = open_store(path)
    store.save(form("text", label="新名称"))
    settings = config.load(path)
    assert settings["provider"] == "dashscope"
    assert settings["model_client_config"]["timeout"] == 120 and settings["model_timeout"] == 300


def test_realtime_endpoint_edit_keeps_key_after_reload(tmp_path):
    path = tmp_path / "config.yaml"
    store = open_store(path)
    item = form(protocol="realtime", provider="openai", baseUrl="", apiKey="secret")
    key = store.save(item)
    entry = store.panel(key)["models"][0]
    assert entry["baseUrl"] == "wss://api.openai.com/v1/realtime"
    store.save(dict(item, modelId=key, label="new", apiKey="", baseUrl=entry["baseUrl"]))
    assert open_store(path).catalog.realtime(key)["api_key"] == "secret"


def test_write_failure_does_not_orphan_new_key_or_mutate_catalog(tmp_path, monkeypatch, credentials):
    path = tmp_path / "config.yaml"
    store = open_store(path)
    key = store.save(form(apiKey="old-secret"))
    original = path.read_bytes()

    def fail(*args, **kwargs):
        raise PermissionError("sensitive")

    monkeypatch.setattr("os.replace", fail)
    with pytest.raises(SelectionError) as error:
        store.save(form(key, apiKey="new-secret"))
    assert "sensitive" not in str(error.value)
    assert store.catalog.ordinary(key)["api_key"] == "old-secret"
    assert list(credentials.values()) == ["old-secret"]
    assert path.read_bytes() == original and list(tmp_path.iterdir()) == [path]


def test_no_plaintext_fallback_if_system_storage_unavailable(tmp_path, monkeypatch):
    path = tmp_path / "config.yaml"
    store = open_store(path)
    monkeypatch.setitem(sys.modules, "keyring", None)
    with pytest.raises(SelectionError) as error:
        store.save(form(apiKey="must-not-be-written"))
    assert "must-not-be-written" not in str(error.value) and not path.exists()
    store.save(form())
    assert config.load(path)["model"] == "vision"


def test_realtime_mixed_case_provider_uses_only_its_own_environment_key(tmp_path, monkeypatch):
    path = tmp_path / "config.yaml"
    path.write_text("models:\n  voice: {protocol: realtime, model: chat, provider: OpenAI}\n")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "other-service")
    monkeypatch.setenv("OPENAI_REALTIME_API_KEY", "selected-service")
    store = open_store(path)
    entry = store.panel("voice")["models"][0]
    edit = form("voice", protocol="realtime", provider="openai", baseUrl=entry["baseUrl"])
    assert store.preview(edit)["api_key"] == "selected-service"
    assert entry["provider"] == "openai"


def test_flat_native_protocol_and_invalid_url_do_not_leak_credentials(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("model: demo\nmodel_client_config: {api_mode: responses, api_base: 'https://token@test.invalid'}\n")
    store = open_store(path, config.load(path))
    entry = store.panel("normal")["models"][0]
    assert entry["protocol"] == "responses"
    assert entry["baseUrl"] == "" and "token" not in str(entry)


def test_reject_stale_catalog_if_replaced_while_starting(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("models:\n  profile: {model: original}\n")
    catalog = ModelCatalog.parse(config.read(path))
    path.write_text("models:\n  profile: {model: changed}\n")
    with pytest.raises(SelectionError):
        ModelStore(path, catalog)
