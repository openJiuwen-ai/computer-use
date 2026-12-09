# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Packaging tests for the optional JiuwenSwarm extension."""

import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from interface_adapter.plugins.jiuwenswarm.build_plugin import build_plugin


def _wheel(path: Path, *, backend: bool = True) -> Path:
    with ZipFile(path, "w") as runtime:
        runtime.writestr("openjiuwen_computeruse-0.0.1.dist-info/WHEEL", "Tag: cp312-cp312-macosx_14_0_arm64\n")
        runtime.writestr("computer_use_mcp/session.py", "worker_env = {}")
        if backend:
            runtime.writestr("computer_use/_resources/backend.json", "{}")
    return path


def test_built_archive_contains_agentserver_extension_and_runtime(tmp_path):
    output = tmp_path / "computer-use.zip"
    build_plugin(_wheel(tmp_path / "desktop.whl"), output)

    with ZipFile(output) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["package"]["domain"] == "agentserver"
        assert manifest["extensions"][0]["module"] in archive.namelist()
        assert "vendor/computer_use/_resources/backend.json" in archive.namelist()
        assert json.loads(archive.read("wheel-tags.json")) == ["cp312-cp312-macosx_14_0_arm64"]


def test_wheel_without_prebuilt_driver_cannot_be_published_as_plugin(tmp_path):
    output = tmp_path / "computer-use.zip"
    with pytest.raises(ValueError, match="prebuilt desktop backend"):
        build_plugin(_wheel(tmp_path / "desktop.whl", backend=False), output)
    assert not output.exists()
