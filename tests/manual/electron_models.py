# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Validate the two installed panel layouts against local model services, with isolated settings."""

import json
import runpy
import threading
from pathlib import Path

import keyring
import pytest
from websockets.sync.server import serve

from computer_use_agent.cli import config, live


@pytest.mark.parametrize("desktop", [False, True], ids=["full", "desktop"])
def test_model_setup_and_management(tmp_path, monkeypatch, desktop):
    fixture = runpy.run_path(str(Path(__file__).parents[1] / "unit_tests/agent/conftest.py"))
    server = fixture["ModelServer"]([fixture["answer"]("DONE")])
    handshakes = []
    authorizations = []
    identities = set()
    handler = server.server.RequestHandlerClass
    post = handler.do_POST

    def record_auth(request):
        authorizations.append(request.headers.get("Authorization"))
        post(request)

    monkeypatch.setattr(handler, "do_POST", record_auth)

    def realtime(socket):
        socket.send(json.dumps({"type": "session.created"}))
        request = json.loads(socket.recv(timeout=5))
        handshakes.append((socket.request.path, request["type"], socket.request.headers.get("Authorization")))
        socket.send(json.dumps({"type": "session.updated"}))
        for message in socket:
            handshakes.append(json.loads(message)["type"])

    path = tmp_path / "config.yaml"
    if not desktop:
        path.write_text("allow_global_input: false\ncontinuous_observation: false\n", encoding="utf-8")
    monkeypatch.setattr(config, "config_path", lambda: path)
    for name in (
        "MODEL_NAME",
        "OPENAI_MODEL",
        "QWEN_BASE_URL",
        "API_KEY",
        "OPENAI_API_KEY",
        "OPENAI_REALTIME_API_KEY",
        "DASHSCOPE_API_KEY",
        "DEEPSEEK_API_KEY",
        "JIUWEN_CUA_REALTIME_CONFIG",
    ):
        monkeypatch.delenv(name, raising=False)
    vault = {}
    monkeypatch.setattr(keyring, "set_password", lambda service, user, key: vault.update({(service, user): key}))
    monkeypatch.setattr(keyring, "get_password", lambda service, user: vault.get((service, user)))
    monkeypatch.setattr(keyring, "delete_password", lambda service, user: vault.pop((service, user)))
    command, build = live.desktop_command, live.build
    monkeypatch.setattr(live, "build", lambda value, *, workspace: build(value, workspace=tmp_path))
    monkeypatch.setattr(live, "_driver_permissions", lambda guide: {"ready": True, "desktopState": "available"})

    def window(**options):
        binary, root, *flags = command(**options)
        runner = str(Path(__file__).with_suffix(".cjs").resolve())
        if phase == "shared":
            flags.append("--test-shared")
        elif desktop:
            flags.append("--test-assistant")
        return [binary, runner, root, str(report), str(server.server.server_port), str(ws_port), *flags]

    monkeypatch.setattr(live, "desktop_command", window)
    try:
        with serve(realtime, "127.0.0.1", 0) as socket_server:
            ws_port = socket_server.socket.getsockname()[1]
            thread = threading.Thread(target=socket_server.serve_forever, daemon=True)
            thread.start()
            launches = [("setup", []), ("restart", ["--async-agent", "--dev"] if desktop else ["--dev"])]
            if desktop:
                launches.append(("shared", ["--legacy", "--dev"]))
            for phase, args in launches:
                report = tmp_path / f"{phase}.json"
                status = live.main(args)
                assert report.exists(), status
                result = json.loads(report.read_text(encoding="utf-8"))
                assert status == 0 and result.get("ok"), result
                assert "sample-key" not in path.read_text(encoding="utf-8")
                assert config.load()["api_key"] == "sample-key"
                if desktop:
                    ((model_id, entry),) = config.read()["models"].items()
                    identities.add((model_id, entry["api_key_ref"]))
            socket_server.shutdown()
            thread.join(timeout=5)
        if desktop:
            from computer_use_agent.cli.async_session import AsyncModels

            restored = AsyncModels()
            model_id = restored.catalog.default
            assert identities == {(model_id, restored.catalog.entries[model_id]["api_key_ref"])}
            assert restored.catalog.entries[model_id]["label"] == "共享助手"
            assert restored.catalog.ordinary(model_id)["api_key"] == "sample-key"
            assert handshakes == []
            assert [req["model"] for req in server.requests] == ["chat-one"] * 3
            assert authorizations == ["Bearer sample-key"] * 3
            return
        assert handshakes == [
            ("/v1/realtime?model=dash-voice", "session.update", "Bearer dash-test-key"),
            ("/v1/realtime?model=live-one", "session.update", None),
        ]
        assert [req["model"] for req in server.requests] == ["chat-one", "chat-one"]
        assert server.requests[0]["messages"][0]["content"][1]["type"] == "image_url"
        assert len(config.read()["models"]) == 1
        assert config.load()["protocol"] == "responses"
    finally:
        server.close()
