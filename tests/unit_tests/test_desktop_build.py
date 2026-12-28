# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Panel rebuilds reuse a matching Electron runtime instead of downloading it again."""

import json
from pathlib import Path

from computer_use_agent.cli import desktop_build


def _runtime(root: Path, version: str, marker: bytes) -> None:
    module = root / "node_modules" / "electron"
    binary = module / "dist" / "electron"
    binary.parent.mkdir(parents=True)
    binary.write_bytes(marker)
    (module / "path.txt").write_text("electron", encoding="utf-8")
    (module / "package.json").write_text(json.dumps({"version": version}), encoding="utf-8")
    (root / "dist").mkdir()
    (root / "dist" / "main.js").write_text("panel", encoding="utf-8")


def test_rebuild_reuses_matching_cached_electron(tmp_path):
    cache = tmp_path / "desktop"
    previous = cache / "old"
    stage = tmp_path / "stage"
    _runtime(previous, "44.7.0", b"cached-electron")
    target = stage / "node_modules" / "electron"
    target.mkdir(parents=True)
    (target / "package.json").write_text(json.dumps({"version": "44.7.0"}), encoding="utf-8")

    desktop_build._reuse_electron(stage, cache)

    assert (target / "path.txt").read_text(encoding="utf-8") == "electron"
    assert (target / "dist" / "electron").read_bytes() == b"cached-electron"


def test_rebuild_does_not_reuse_a_different_electron_version(tmp_path):
    cache = tmp_path / "desktop"
    previous = cache / "old"
    stage = tmp_path / "stage"
    _runtime(previous, "43.0.0", b"old-electron")
    target = stage / "node_modules" / "electron"
    target.mkdir(parents=True)
    (target / "package.json").write_text(json.dumps({"version": "44.7.0"}), encoding="utf-8")

    desktop_build._reuse_electron(stage, cache)

    assert not (target / "dist").exists()
