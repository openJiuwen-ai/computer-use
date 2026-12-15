# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep the hosted UT entry point and the explicit regression entry point separate."""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_unit_tests_collect_without_caio(tmp_path, monkeypatch):
    # Shadow only caio with a missing wheel. Even fetching its metadata must fail.
    package = tmp_path / "caio"
    package.mkdir()
    wheel = "caio-1.0.0-py3-none-any.whl"
    (package / "index.html").write_text(f'<a href="{wheel}">{wheel}</a>', encoding="utf-8")
    monkeypatch.setenv("UV_INDEX", tmp_path.as_uri(), prepend=" ")
    command = ["uv", "run", "--no-project", "tests/run_unit_tests.py"]
    result = subprocess.run(
        [*command, "-o", "addopts=", "-p", "no:cacheprovider", "--collect-only", "-q"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr + result.stdout
    assert "tests/unit_tests/" in result.stdout


@pytest.mark.parametrize(
    ("path", "collect_unit_tests", "collect_regressions"),
    [
        ("tests", True, False),
        ("tests/regression", False, True),
    ],
)
def test_pytest_collection_scope(path, collect_unit_tests, collect_regressions):
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-o", "addopts=", "-p", "no:cacheprovider", "--collect-only", "-q", path],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    node_ids = result.stdout.splitlines()
    assert any(node.startswith("tests/unit_tests/") for node in node_ids) == collect_unit_tests
    assert any(node.startswith("tests/regression/") for node in node_ids) == collect_regressions
