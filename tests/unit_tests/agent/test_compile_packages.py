# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Verified methods are importable together and update independently in a running Python host."""

import asyncio
import importlib
import inspect
import json
import logging
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest
from computer_use.client.execution import SessionExecutor

from computer_use_agent.compile import workflow
from computer_use_agent.compile.artifact import fingerprint
from computer_use_agent.compile.compiler import Compiler
from computer_use_agent.compile.library import Library


@pytest.fixture
def desktop():
    executor = SessionExecutor()
    yield SimpleNamespace(
        _executor=executor,
        list_apps=lambda: [SimpleNamespace(display_name="Live", is_running=True)],
    )
    executor.close()


def _ready(library, desktop, method, *, comment="", revision=None):
    evidence = {"task_id": "source", "calls": []}
    if revision is not None:
        evidence["revision"] = revision
    path = library.record_source(evidence)
    proposal = {
        "package": "sample_apps",
        "method": method,
        "title": method,
        "intent": "List the currently running apps",
        "inputs": {},
        "code": f"def {method}(computer):\n    {comment}\n"
        "    return [row.display_name for row in computer.list_apps()]",
        "verify": {"op": "list_apps", "running_only": True},
        "source_execution_ids": [1],
    }
    artifact, metadata, _ = library.function_draft(path, proposal, read_only=True)
    parameters = {workflow.SCOPE: artifact.definition["id"]}
    check = asyncio.run(workflow._run(desktop, artifact, parameters, metadata))
    assert check["status"] == "succeeded", check
    return artifact, {
        "definition": artifact.definition,
        "source": {"status": "succeeded", "evidence_sha256": fingerprint(evidence)},
        "cases": [{**check, "case": "live_read"}],
    }


def test_git_ignores_generated_library_files(tmp_path, desktop):
    git = shutil.which("git")
    if git is None:
        pytest.skip("Git is required to check repository ignore rules")
    subprocess.run([git, "init", "--quiet"], cwd=tmp_path, check=True)
    shutil.copyfile(Path(__file__).resolve().parents[3] / ".gitignore", tmp_path / ".gitignore")

    compiler = Compiler(tmp_path / "local-library", None, lambda *_: None)
    method = compiler.library.publish(*_ready(compiler.library, desktop, "list_running"))
    compiler.history.discuss("test", method.definition["id"], method.definition["version"])
    note = compiler.library.root / "drafts" / "design.md"
    note.touch()

    visible = subprocess.check_output(
        [git, "ls-files", "--others", "--exclude-per-directory=.gitignore", "--", "local-library"],
        cwd=tmp_path,
        text=True,
    ).splitlines()
    assert visible == [note.relative_to(tmp_path).as_posix()]


def test_catalog_skips_modified_legacy_draft_and_explicit_run_reports_digest_error(tmp_path, desktop, caplog):
    compiler = Compiler(tmp_path, None, lambda *_: None)
    library = compiler.library
    good, report = _ready(library, desktop, "list_running")
    library.save_check(good.path, {**report, "status": "ready_to_validate"})
    changed, report = _ready(library, desktop, "old_method")
    library.save_check(changed.path, {**report, "status": "ready_to_validate"})
    (changed.path / "program.py").write_bytes(changed.source + b"\n# local edit\n")

    with caplog.at_level(logging.WARNING):
        methods = compiler.catalog(query="list running apps", include_drafts=True)
    assert [method["program_id"] for method in methods] == [f"draft-{good.path.name}"]
    assert not caplog.records
    result = asyncio.run(compiler.run(f"draft-{changed.path.name}", {}))
    assert (result["status"], result["effect"]) == ("refused", "none")
    assert "source digest" in result["detail"]


def test_package_grows_and_pins_one_validated_revision_per_call(tmp_path, monkeypatch, desktop):
    library = Library(tmp_path)
    first = library.publish(*_ready(library, desktop, "list_running"))
    assert first.definition["id"] == "sample_apps.list_running"
    monkeypatch.syspath_prepend(str(tmp_path))
    package_name = "compiled_apps.sample_apps"
    try:
        cls = importlib.import_module(package_name).SampleApps
        app = cls(desktop)
        pinned = app.list_running
        assert str(inspect.signature(pinned)) == "()"
        assert pinned() == ["Live"]
        second, checks = _ready(library, desktop, "list_running", comment="# Supporting a new layout")
        library.publish(second, checks)
        assert second.definition["id"] == first.definition["id"]
        assert second.definition["version"] != first.definition["version"]
        assert library.lookup(first.definition["id"], first.definition["version"]).definition == first.definition
        assert app.list_running.__version__ == second.definition["version"]
        assert pinned.__version__ == first.definition["version"]
        assert pinned() == app.list_running() == ["Live"]

        additions = [_ready(library, desktop, name) for name in ("show_apps", "read_apps")]
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda case: library.publish(*case), additions))
        assert set(library.entries()) == {"sample_apps.list_running", "sample_apps.show_apps", "sample_apps.read_apps"}
        assert app.show_apps() == app.read_apps() == cls.read_apps(app) == ["Live"]
        assert {"show_apps", "read_apps", "list_running"} <= set(dir(app))

        bad, report = _ready(library, desktop, "list_running")
        report["cases"][0]["acceptance"]["value"] = "FALSE"
        with pytest.raises(ValueError, match="verify"):
            library.publish(bad, report)
        assert app.list_running.__version__ == second.definition["version"]
        records = dict(library.catalog_records())
        assert records["sample_apps.list_running"]["catalog"]["method"] == "list_running"
    finally:
        sys.modules.pop(package_name, None)
        sys.modules.pop("compiled_apps", None)


def test_concurrent_edits_of_same_version_preserve_winner_and_other_execution_receipt(tmp_path, desktop):
    library = Library(tmp_path)
    method = "list_running"
    first = library.publish(*_ready(library, desktop, method))
    base = {"version": first.definition["version"], "id": first.definition["id"]}
    edits = [_ready(library, desktop, method, comment=f"# Layout {i}", revision=base) for i in range(2)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = [pool.submit(library.publish, *edit) for edit in edits]
    failed = [index for index, future in enumerate(attempts) if future.exception()]
    assert len(failed) == 1
    other, original_check = edits[failed[0]]
    assert isinstance(attempts[failed[0]].exception(), ValueError)
    winner = attempts[1 - failed[0]].result()
    assert library.lookup(base["id"]).definition == winner.definition
    assert not (winner.path.parent / other.definition["version"]).exists()
    saved = json.loads((other.path / "check.json").read_text())
    assert saved["status"] == "superseded"
    assert saved["cases"] == json.loads(json.dumps(original_check["cases"]))


def test_interrupted_pointer_switch_can_resume_without_replacing_subsequent_revision(tmp_path, desktop, monkeypatch):
    library = Library(tmp_path)
    first = _ready(library, desktop, "list_running")
    previous = library.publish(*first)
    second = _ready(library, desktop, "list_running", comment="# Updated")
    replace = os.replace

    def fail_pointer(source, destination):
        if destination.name == "current.json":
            raise OSError("interrupted publication")
        return replace(source, destination)

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", fail_pointer)
        with pytest.raises(OSError, match="interrupted"):
            library.publish(*second)
    program_id = previous.definition["id"]
    assert library.lookup(program_id).definition == previous.definition
    assert json.loads((second[0].path / "check.json").read_text())["status"] == "verified"
    assert not library.lookup_draft("draft-" + second[0].definition["version"])
    assert list(library.draft_records()) == []
    library = Library(tmp_path)
    library.recover_publications()
    updated = second[0]
    assert library.lookup(program_id).definition == updated.definition
    assert json.loads((updated.path / "check.json").read_text())["status"] == "published"
    assert library.publish(*first).definition == previous.definition
    assert library.lookup(program_id).definition == updated.definition


def test_calc_facade_uses_saved_workbook_verification(tmp_path, monkeypatch, desktop):
    from computer_use_agent.compile import calc
    from computer_use_agent.compile.packages import CompiledMethodError
    from computer_use_agent.compile.worker import make_fixture

    from .test_compile import _parameters, _report

    workbook = tmp_path / "book.xlsx"
    make_fixture(workbook, "Samples", ("B2", "B3"))
    parameters = _parameters(workbook)
    library = Library(tmp_path / "library")
    artifact = library.draft("source", parameters)
    library.publish(artifact, _report(artifact, parameters))
    monkeypatch.syspath_prepend(str(library.root))
    try:
        app = importlib.import_module("compiled_apps.calc").Calc(desktop)
        assert library.lookup(calc.ID).definition == artifact.definition
        with pytest.raises(CompiledMethodError) as failure:
            app.format_number_range(**{**parameters, "sheet": "Missing"})
        assert failure.value.result["status"] == "refused"
        assert failure.value.result["effect"] == "none"

        from openpyxl import load_workbook

        book = load_workbook(workbook)
        for cell in ("B2", "B3"):
            book["Samples"][cell].number_format = "0.000"
        book.save(workbook)
        book.close()
        assert app.format_number_range(**{**parameters, "range": "b2:b3"}) is None
    finally:
        sys.modules.pop("compiled_apps.calc", None)
        sys.modules.pop("compiled_apps", None)


def test_discovery_omits_incompatible_cached_drafts_and_current_methods(tmp_path, desktop, monkeypatch):
    compiler = Compiler(tmp_path, None, lambda *_: None)
    library = compiler.library
    published = library.publish(*_ready(library, desktop, "list_running"))
    draft, report = _ready(library, desktop, "show_apps")
    library.save_check(draft.path, {**report, "status": "ready_to_validate", "catalog": library.method_info(draft)})
    malformed, check = _ready(library, desktop, "damaged")
    library.save_check(
        malformed.path, {**check, "status": "ready_to_validate", "definition": {**malformed.definition, "id": None}}
    )

    def ids():
        return {row["program_id"] for row in compiler.catalog(include_drafts=True) or []}

    original = {published.definition["id"], f"draft-{draft.path.name}"}
    assert ids() == original
    # Legacy current.json files cache the catalogue but predate indexed runtime constraints.
    index = published.path.parent / "current.json"
    entry = json.loads(index.read_text())
    entry.pop("constraints", None)
    index.write_text(json.dumps(entry))
    assert ids() == original
    monkeypatch.setattr(workflow, "revision", lambda *_: "changed-runtime")
    assert not ids()
    for identity in original:
        reply = asyncio.run(compiler.run(identity, {}))
        assert reply["status"] == "refused" and reply["effect"] == "none"


def test_discovery_reports_the_verifier_used_by_the_published_method(tmp_path, desktop):
    compiler = Compiler(tmp_path, None, lambda *_: None)
    artifact, checks = _ready(compiler.library, desktop, "list_running")
    compiler.library.publish(artifact, checks)
    [entry] = compiler.catalog(query="list running apps")
    assert entry["verifies"] == {"op": "list_apps"}
