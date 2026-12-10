# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the Skill commands in independent interpreters sharing only the user library."""

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from computer_use import Computer
from computer_use.compile.__main__ import cli
from computer_use.skills import compile_skill_directory


def invoke(root, *args, succeeds=True):
    process = subprocess.run(
        [sys.executable, "-m", "computer_use.compile", *map(str, args)],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "COMPUTER_USE_EXPERIENCE_DIR": str(root)},
    )
    if succeeds:
        assert process.returncode == 0, process.stderr
        return process.stdout.strip()
    assert process.returncode != 0
    return process.stderr


def test_existing_computer_reads_the_same_guide_as_the_skill(tmp_path, monkeypatch):
    library = tmp_path / "unused-library"
    monkeypatch.setenv("COMPUTER_USE_EXPERIENCE_DIR", str(library))
    skill = Path(invoke(library, "skill")) / "SKILL.md"
    with Computer() as computer:
        assert computer.document("compile") == skill.read_text(encoding="utf-8")
        with pytest.raises(ValueError, match="compile"):
            computer.document("../compile")
    assert not library.exists()


def test_cli_writes_one_result_line_to_its_output_stream(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["computer_use.compile", "skill"])
    stream = io.StringIO()
    cli(stream)
    assert stream.getvalue() == f"{compile_skill_directory()}\n"
    assert capsys.readouterr() == ("", "")


def test_check_after_process_exit_observes_original_effect_and_publish_pins_bytes(tmp_path):
    root = tmp_path / "library"
    app = "test.ledger"
    path = Path(invoke(root, "path", app))
    assert path.parent.parent.parent == root and path.name == "experience.py"
    path.write_text(
        "from computer_use import App\n\nclass Ledger(App):\n"
        '    def record(self, target):\n        with open(target, "a") as output: output.write("5")\n'
        '        return (5, "paid")\n'
    )
    output, check = tmp_path / "ledger", tmp_path / "check.py"
    check.write_text('def check(app, result, args, *, output):\n    raise ValueError("wrong assertion")\n')
    command = [
        "verify",
        app,
        "record",
        "--args",
        json.dumps({"target": str(output)}),
        "--check",
        check,
        "--output",
        output,
    ]
    assert "wrong assertion" in invoke(root, *command, succeeds=False)
    assert output.read_text() == "5"
    check.write_text(
        "def check(app, result, args, *, output):\n"
        '    assert result == (5, "paid") and output == b"5"\n    return output.decode()\n'
    )
    proof = json.loads(invoke(root, *command))
    assert proof["observed"] == "5" and proof["execution"] == 1
    source = path.read_bytes()
    path.write_bytes(source + b"\n")
    assert "revision" in invoke(root, "publish", app, proof["revision"], succeeds=False)
    assert not (path.parent / "active.json").exists()
    path.write_bytes(source)
    card = json.loads(invoke(root, "publish", app, proof["revision"]))
    assert card["revision"] == proof["revision"] and output.read_text() == "5"
    assert Path(invoke(root, "path", app)).read_bytes() == source


def test_plain_mcp_namespace_contains_no_authoring_objects(monkeypatch, tmp_path):
    from computer_use_mcp.runtime import Runtime

    monkeypatch.setenv("COMPUTER_USE_EXPERIENCE_DIR", str(tmp_path))
    host = Runtime.__new__(Runtime)
    host.computer_factory = object
    scope = host.namespace()
    for name in ("experience", "draft"):
        with pytest.raises(KeyError):
            scope[name]


def test_interrupted_candidate_keeps_possible_effect_until_explicit_rerun(tmp_path):
    root, app = tmp_path / "library", "test.ledger"
    source = Path(invoke(root, "path", app))
    source.write_text(
        "from computer_use import App\nclass Ledger(App):\n"
        '    def add(self, target):\n        with open(target, "a") as f: f.write("1")\n'
        "        raise KeyboardInterrupt()\n"
    )
    check, target = tmp_path / "check.py", tmp_path / "ledger"
    check.write_text("def check(app, result, args): pass\n")
    args = ["verify", app, "add", "--args", json.dumps({"target": str(target)}), "--check", check]
    assert "KeyboardInterrupt" in invoke(root, *args, succeeds=False)
    assert "rerun" in invoke(root, *args, succeeds=False) and target.read_text() == "1"
