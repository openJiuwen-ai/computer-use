# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Validate standalone WebKit setup without a browser or network."""

import hashlib
import io
import plistlib
import subprocess
from unittest.mock import Mock

import pytest
from manual.live import lab


@pytest.fixture
def local_lab(monkeypatch, tmp_path):
    monkeypatch.setattr(lab, "HOME", tmp_path)
    monkeypatch.setenv("QWEN_API_KEY", "do-not-share")
    calls = []

    def compile_app(command, **options):
        calls.append((command, options))
        if "-o" in command:
            executable = command[command.index("-o") + 1]
            executable.write_bytes(b"test")
            executable.chmod(0o755)

    monkeypatch.setattr(subprocess, "run", compile_app)
    return calls


def test_webkit_build_does_not_inherit_model_credentials(local_lab):
    assert lab.prepare("studio").name == "studio.html"
    assert lab._executable().is_file()
    assert local_lab
    assert all("QWEN_API_KEY" not in kwargs["env"] for _, kwargs in local_lab)
    assert "--verify" in local_lab[-1][0]


def test_webkit_bundle_uses_usecase_identity(local_lab):
    executable = lab._executable()
    bundle = executable.parents[2]
    assert bundle.name == "Use Case.app"
    info = plistlib.loads((bundle / "Contents/Info.plist").read_bytes())
    assert info["CFBundleName"] == info["CFBundleExecutable"] == executable.name == "Use Case"
    assert info["CFBundleIdentifier"] == "org.openjiuwen.usecase.browser"


def test_failed_fetch_does_not_poison_future_launches(local_lab, monkeypatch):
    data = b'[{"Name":"car"}]'
    fetch = Mock(side_effect=[io.BytesIO(b"error"), io.BytesIO(data)])
    monkeypatch.setattr(lab.urllib.request, "urlopen", fetch)
    monkeypatch.setattr(lab, "DIGEST", hashlib.sha256(data).hexdigest())
    with pytest.raises(RuntimeError, match="摘要"):
        lab.prepare("cars")
    assert not (lab.HOME / "cars.json").exists()
    assert data in lab.prepare("cars").read_bytes()
    assert data in lab.prepare("cars").read_bytes()
    assert fetch.call_count == 2
