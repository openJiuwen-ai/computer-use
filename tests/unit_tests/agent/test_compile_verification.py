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


@pytest.mark.parametrize(
    ("displayed", "returned", "status"),
    [
        ("Express", "Express", "succeeded"),
        ("Local", "Express", "failed"),
        ("Express Plus", "Express", "failed"),
        ("Express", "Local", "failed"),
    ],
)
def test_choice_return_is_checked_against_the_fixed_control_value(tmp_path, displayed, returned, status):
    chosen = ["Standard"]

    def click():
        chosen[0] = displayed
        return SimpleNamespace(status="dispatched")

    def read():
        return SimpleNamespace(
            text=f"Element 19:\nTree: full\n19 combo box Delivery, Description: {chosen[0]}, "
            "Actions: Open\n\t20 menu item Express"
        )

    app = SimpleNamespace(read=lambda: None, element=lambda *a, **kw: SimpleNamespace(click=click, read=read))
    desktop = SimpleNamespace(
        app=lambda _: app, list_apps=lambda: [SimpleNamespace(display_name="Shop", id=1, is_running=True)]
    )
    proposal = {
        "method": "choose",
        "title": "Delivery",
        "intent": "Choose service",
        "inputs": {"service": {"value": "Standard", "meaning": "requested service"}},
        "code": (
            "def choose(computer, *, service):\n    app = computer.app('Shop')\n"
            f"    app.element([{{'name': service}}]).click()\n    return {returned!r}"
        ),
        "verify": {"op": "read", "app": "Shop", "element": ["Delivery"], "contains": [{"input": "service"}]},
        "source_execution_ids": [1],
    }
    artifact, metadata, _ = Library.function_draft(tmp_path, proposal, read_only=False)
    params = {workflow.SCOPE: artifact.definition["id"], "service": "Express"}
    result = asyncio.run(workflow._run(desktop, artifact, params, metadata))
    assert result["status"] == status
    if status == "succeeded":
        assert result["value"] == "Express" and workflow.confirmed(artifact, params, result)
    else:
        assert "value" not in result


def test_explicit_field_checks_the_same_property_in_history_and_at_runtime():
    step = {
        "op": "read",
        "element": ["Delivery"],
        "app": "Shop",
        "field": "description",
        "equals": {"input": "service"},
    }
    metadata = {"method": "choose", "read_only": False, "verify": step}

    def call(value):
        return {
            "code": "app.element(['Delivery']).click()",
            "is_error": False,
            "progress": {"completion": "finished", "executionId": 1, "receipts": [{"status": "dispatched"}]},
            "content": f'App: "Shop".\nTree: full\nWindow 1: "Order"\n19 combo box Delivery, Description: {value}\n\t20 menu item Express',
        }

    params = {"service": "Express"}
    workflow.check_history(metadata, params, {"calls": [call("Express")]}, [1])
    with pytest.raises(ValueError, match="do not establish"):
        workflow.check_history(metadata, params, {"calls": [call("Express Plus")]}, [1])
    resolved = workflow.verification(metadata, params)
    read = lambda: SimpleNamespace(
        text="Element 19:\nTree: full\n19 combo box Delivery, Description: Express, Actions: Open"
    )
    app = SimpleNamespace(read=lambda: None, element=lambda *a, **kw: SimpleNamespace(read=read))
    desktop = SimpleNamespace(
        list_apps=lambda: [SimpleNamespace(display_name="Shop", id=1, is_running=True)], app=lambda _: app
    )
    result = workflow._read(desktop, resolved)
    assert result.returned_value(resolved) == "Express" and result.matches(resolved)
    with pytest.raises(ValueError):
        workflow.verification({**metadata, "verify": {**step, "field": "actions"}}, params)


def test_generated_control_reader_must_return_the_value_it_can_verify(tmp_path):
    proposal = {
        "method": "delivery",
        "title": "Delivery",
        "intent": "Read the selected delivery service",
        "inputs": {},
        "verify": {"op": "read", "app": "Shop", "element": ["Delivery"], "field": "description"},
        "source_execution_ids": [1],
    }
    helper = (
        "def delivery(computer):\n"
        "    def parse(control):\n"
        "        return {'actual': control.read().text.split('Description: ')[1]}\n"
        "    value = parse(computer.app('Shop').element(['Delivery']))['actual']\n"
    )
    with pytest.raises(TypeError, match="return.*observed value"):
        invalid = {**proposal, "code": helper + "    return {'ok': True, 'actual': value}"}
        Library.function_draft(tmp_path, invalid, read_only=True)
    Library.function_draft(tmp_path, {**proposal, "code": helper + "    return value"}, read_only=True)


def test_appended_line_is_verified_at_eof_in_recording_and_on_disk(tmp_path):
    path = tmp_path / "fixture.txt"
    inputs = {"path": str(path), "line": "ticket-105"}
    metadata = {
        "method": "append",
        "read_only": False,
        "verify": {
            "op": "read_file",
            "path": {"input": "path"},
            "field": "last_line",
            "equals": {"input": "line"},
        },
    }
    step = workflow.verification(metadata, inputs)
    code = f"print(repr(open({str(path)!r}, 'rb').read()))"
    for data, expected in [
        (b"ticket-105\r\nother\r\n", False),
        (b"other\r\nticket-105\r\n", True),
        (b"other\nticket-105\n\n", False),
    ]:
        path.write_bytes(data)
        assert workflow._recorded_observation(step, {"code": code, "content": repr(data)}) == expected
        observed = workflow._read(None, step)
        assert observed.matches(step) == expected
        assert (observed.returned_value(step) == inputs["line"]) == expected
    assert not workflow._recorded_observation(step, {"code": code, "content": "path read; expected ticket-105"})
    path.write_text("前" * 50000 + "\n" + inputs["line"])
    assert workflow._read(None, step).matches(step)
    path.write_text(inputs["line"] + "\n" + "后" * 50000)
    with pytest.raises(ValueError, match="incomplete"):
        workflow._read(None, step).returned_value(step)


def test_returned_count_is_read_from_a_unique_observed_label_in_the_target_window():
    check = {
        "method": "filter",
        "read_only": False,
        "verify": {
            "op": "read",
            "app": "Viewer",
            "window": "Capture",
            "contains": ["selected-filter"],
            "integer_after": "Displayed:",
        },
    }
    step = workflow.verification(check, {})
    body = "selected-filter\n174 text Total: 10 · Displayed: 2 (20%)"
    observed = workflow._Readback(body)
    assert observed.matches(step) and observed.returned_value(step) == 2
    assert not workflow._matches_return(check, step, observed, 3)
    for bad in ("selected-filter", body + "\n6 text Displayed: 7", "selected-filter\nDisplayed: 2.5"):
        assert not workflow._Readback(bad).matches(step)
    assert not workflow._recorded_observation(
        step, {"code": "app.read()", "content": body.replace("Displayed:", "old:")}
    )


def test_workbook_replay_checks_each_saved_formula_at_the_current_input_rows(tmp_path):
    from openpyxl import Workbook

    path = tmp_path / "Example.xlsx"
    meta = {
        "read_only": False,
        "method": "calculate_costs",
        "verify": {
            "op": "read_workbook",
            "path": {"input": "document"},
            "sheet": "Data",
            "end_row": {"input": "last"},
            "rows": [
                {"first": 2, "last": "end", "cells": {"D": "=B{row}*C{row}"}},
                {"first": "end+2", "cells": {"A": "Total", "D": "=SUM(D2:D{end})"}},
            ],
        },
    }
    for last in (3, 5):
        step = workflow.verification(meta, {"document": str(path), "last": last})
        book = Workbook()
        sheet = book.active
        sheet.title = "Data"
        saved = {f"D{n}": f"=B{n}*C{n}" for n in range(2, last + 1)}
        saved.update({f"A{last + 2}": "Total", f"D{last + 2}": f"=SUM(D2:D{last})"})
        for address, value in saved.items():
            sheet[address] = value
        code = (
            f"wb = openpyxl.load_workbook({str(path)!r})\nws = wb['Data']\n"
            f"for c in {list(saved)!r}: print(c, repr(ws[c].value))"
        )
        output = "\n".join(f"{k} {v!r}" for k, v in saved.items())
        assert workflow._recorded_observation(step, {"code": code, "content": output})
        assert not workflow._recorded_observation(step, {"code": code.replace("'Data'", "'Other'"), "content": output})
        assert not workflow._recorded_observation(step, {"code": code, "content": output.split("\n", 1)[1]})
        book.save(path)
        assert workflow._read(None, step).matches(step)
        sheet["D2"] = saved["D2"]
        sheet["D2"].data_type = "s"
        book.save(path)
        assert not workflow._read(None, step).matches(step)
        sheet["D2"] = 7
        book.save(path)
        assert not workflow._read(None, step).matches(step)
        book.close()


def test_generated_type_text_rejects_literal_newline_insertion_and_accepts_return_key():
    import ast

    from computer_use_agent.compile.locators import validate_program

    def check(body):
        tree = ast.parse("def append(computer, *, line):\n    app = computer.app('Editor')\n    " + body)
        validate_program(tree, "append", ["line"])

    with pytest.raises(ValueError, match="single-line"):
        check(r'app.type_text("\n" + line)')
    check("app.press_key('Return')\n    app.type_text(line)")
    check(r'app.type_text(line.replace("\n", " "))')


def test_file_last_line_check_can_also_prove_the_complete_text_returned_by_the_function(tmp_path):
    path = tmp_path / "doc.txt"
    step = {"op": "read_file", "path": str(path), "field": "last_line", "equals": "next"}
    meta = {"verify": step, "read_only": False}
    for prefix in ("original\n", "abcde\n" * 10000):
        path.write_bytes((prefix + "next\n").replace("\n", "\r\n").encode())
        for returned, valid in [(prefix + "next\n", True), ("wrong\nnext\n", False)]:
            read = workflow._read(None, step, returned_text=returned)
            assert read.matches(step)
            assert workflow._matches_return(meta, step, read, returned) == valid


def test_compiled_workbook_deadline_accounts_for_the_verified_cell_count_and_remains_bounded():
    assert workflow._execution_timeout({"op": "read_file"}) == 40
    small = workflow._execution_timeout({"op": "read_workbook", "cells": {"A1": 1}})
    medium = workflow._execution_timeout({"op": "read_workbook", "cells": dict.fromkeys(range(9))})
    assert 40 <= small < medium and medium > 80
    assert workflow._execution_timeout({"op": "read_workbook", "cells": dict.fromkeys(range(4096))}) <= 240


def test_workbook_source_accepts_the_recorded_print_separator_only():
    step = {"op": "read_workbook", "path": "/tmp/example.xlsx", "sheet": "Data", "cells": {"D2": "=B2*C2"}}
    code = (
        "wb = load_workbook('/tmp/example.xlsx')\nws = wb['Data']\n"
        "for addr in ['D2']: print(addr, '=>', repr(ws[addr].value))"
    )
    assert workflow._recorded_observation(step, {"code": code, "content": "D2 => '=B2*C2'"})
    assert not workflow._recorded_observation(step, {"code": code, "content": "D2 -> '=B2*C2'"})
    assert not workflow._recorded_observation(step, {"code": code, "content": "D2 => '=B1*C1'"})
    assert not workflow._recorded_observation(
        step, {"code": code.replace("ws[addr]", "ws['D3']"), "content": "D2 => '=B2*C2'"}
    )
