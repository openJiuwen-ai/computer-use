# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the return and state seen by a caller of a generated method."""

import asyncio
from types import SimpleNamespace

import pytest

from computer_use_agent.compile import workflow
from computer_use_agent.compile.library import Library


def run_generated(path, desktop, body, verify, *, read_only):
    path.mkdir()
    proposal = {
        "method": "operation",
        "title": "Operation",
        "intent": "Use the displayed result",
        "inputs": {},
        "code": "def operation(computer):\n    " + body,
        "verify": verify,
        "source_execution_ids": [1],
    }
    artifact, metadata, _ = Library.function_draft(path, proposal, read_only=read_only)
    parameters = {workflow.SCOPE: artifact.definition["id"]}
    return artifact, parameters, asyncio.run(workflow._run(desktop, artifact, parameters, metadata))


def test_independent_list_must_match_value_delivered_to_caller(tmp_path):
    desktop = SimpleNamespace(list_apps=lambda: [SimpleNamespace(display_name="Current", is_running=True)])
    step = {"op": "list_apps", "running_only": True}
    _, _, stale = run_generated(tmp_path / "stale", desktop, "return ['Previous']", step, read_only=True)
    assert stale["status"] == "failed"
    assert "value" not in stale
    artifact, parameters, good = run_generated(
        tmp_path / "fresh", desktop, "return [a.display_name for a in computer.list_apps()]", step, read_only=True
    )
    assert good["value"] == ["Current"]
    assert workflow.confirmed(artifact, parameters, good)
    assert not workflow.confirmed(artifact, parameters, {**good, "value": ["Different"]})


def test_existing_button_is_not_evidence_of_a_save(tmp_path):
    calls = []
    app = SimpleNamespace(read=lambda **_: SimpleNamespace(text="Save"))

    def click():
        calls.append("clicked")
        return SimpleNamespace(status="dispatched")

    app.element = lambda *_: SimpleNamespace(click=click)
    desktop = SimpleNamespace(
        list_apps=lambda: [SimpleNamespace(display_name="Editor", is_running=True, id=1)], app=lambda _: app
    )
    _, _, result = run_generated(
        tmp_path / "program",
        desktop,
        'computer.app("Editor").element([{"name": "Save"}]).click()',
        {"op": "read", "app": "Editor", "contains": ["Save"]},
        read_only=False,
    )
    assert result["status"] in {"refused", "stopped"}
    assert result["effect"] == "none"
    assert not calls


@pytest.mark.parametrize("initial", ["already set", "old"])
def test_ensure_exact_target_state_skips_only_an_already_satisfied_write(tmp_path, initial):
    target = tmp_path / "file.txt"
    target.write_text(initial)
    writes = []

    def click():
        writes.append("click")
        target.write_text("already set")
        return SimpleNamespace(status="verified")

    desktop = SimpleNamespace(app=lambda _: SimpleNamespace(element=lambda *_: SimpleNamespace(click=click)))
    _, _, reply = run_generated(
        tmp_path / "program",
        desktop,
        'computer.app("Editor").element([{"name": "Save"}]).click()',
        {"op": "read_file", "path": str(target), "equals": "already set", "mode": "ensure"},
        read_only=False,
    )
    assert reply["status"] == "succeeded"
    assert writes == ([] if initial == "already set" else ["click"])
    assert reply["effect"] == ("none" if initial == "already set" else "confirmed")


def test_paged_text_does_not_verify_a_truncated_result(tmp_path):
    page = SimpleNamespace(text="123", next="more")
    app = SimpleNamespace(element=lambda *args, **kw: SimpleNamespace(read_text=lambda **_: page))
    desktop = SimpleNamespace(
        list_apps=lambda: [SimpleNamespace(display_name="Editor", id=9, is_running=True)], app=lambda _: app
    )
    _, _, result = run_generated(
        tmp_path / "program",
        desktop,
        'return "123"',
        {"op": "read_text", "app": "Editor", "element": [{"role": "textArea", "name": "Body"}]},
        read_only=True,
    )
    assert result["status"] == "unconfirmed"
    assert "value" not in result


def test_scoped_choice_verifier_ignores_an_option_still_visible_under_the_control():
    app = SimpleNamespace()
    app.read = lambda: None
    labels = iter(("Standard", "Express"))

    def element(path, *, fresh):
        assert path == ["Delivery"] and fresh
        return SimpleNamespace(
            read=lambda: SimpleNamespace(
                text=f"Element 19:\nTree: full\n19 combo box Delivery, Value: {next(labels)}\n\t20 menu item Express"
            )
        )

    app.element = element
    desktop = SimpleNamespace(
        list_apps=lambda: [SimpleNamespace(display_name="Shop", is_running=True, id=1)], app=lambda _: app
    )
    step = {"op": "read", "app": "Shop", "element": ["Delivery"], "contains": ["Express"]}
    assert not workflow._read(desktop, step).matches(step)
    assert workflow._read(desktop, step).matches(step)
