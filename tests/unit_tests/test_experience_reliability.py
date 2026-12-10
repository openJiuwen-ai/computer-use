# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Regression coverage for verification, publication and the receiver of a published method."""

import asyncio
import json
import sys
from types import SimpleNamespace

import pytest
from computer_use import App, Computer
from computer_use.compile import ExperienceLibrary
from computer_use.compile.source import digest
from computer_use.compile.store import read_json
from computer_use.compile.verification import verify
from computer_use.compile.workspace import editable_source, locked, publish, rollback
from computer_use.session import events
from computer_use.session.events import action_completed, read_completed
from computer_use.session.interfaces import ApplicationEntry
from computer_use_mcp.session import ExecutionSession
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def working_file(library, key):
    with locked(library.app_directory(key)):
        path, _ = editable_source(library, key, initialize=True)
    return path


def test_verify_uses_one_selected_base_handle_in_each_new_session(tmp_path, monkeypatch):
    library, key = ExperienceLibrary(tmp_path), "test.office"
    path = working_file(library, key)
    path.write_text(path.read_text() + "\n    def read_cell(self):\n        return self.read().text\n")
    check = tmp_path / "check.py"
    check.write_text(
        "from computer_use import App\nfrom computer_use.session.interfaces import ApplicationEntry\n"
        "def select_app(session):\n"
        "    global selected\n    c = session._controller\n"
        "    ref = c.interfaces.references.publish(ApplicationEntry(c.transport.session, "
        '"instance:workbook", "Office", True, "test.office"))\n'
        "    selected = session.app(ref, app_class=App)\n    return selected\n"
        "def check(app, result, args):\n    assert app is selected\n"
        '    assert app.read().text == result == "instance:workbook"\n    return result\n'
    )
    observed = []

    async def read_cell(controller, request):
        read_completed("read_text")
        observed.append(request.owner)
        return SimpleNamespace(text=controller.state(request.owner).selector)

    with Computer() as computer:
        monkeypatch.setattr(type(computer._controller), "run", read_cell)
    verify(library, key, "read_cell", {}, check)
    verify(library, key, "read_cell", {}, check)
    first, first_check, second, second_check = observed
    assert first is first_check and second is second_check
    assert first._controller is not second._controller


def test_candidate_failure_preserves_input_receipt_and_requires_reconciliation(tmp_path, monkeypatch):
    calls = []
    library, key = ExperienceLibrary(tmp_path / "lib", on_call=lambda event: calls.append(dict(event))), "test.pay"
    target = tmp_path / "ledger"
    path = working_file(library, key)
    path.write_text(
        path.read_text()
        + (
            '\n    def pay(self, memo):\n        if not memo: raise ValueError("empty")\n'
            '        self.type_text(memo)\n        if memo == "uncertain": raise TimeoutError("no confirmation")\n'
            "        return memo\n"
        )
    )
    check = tmp_path / "check.py"
    check.write_text("def check(app, value, args, *, output):\n    assert output.decode().splitlines()[-1] == value\n")

    async def native(controller, request):
        with target.open("a") as ledger:
            ledger.write(request.parameters["text"] + "\n")
        action_completed({"status": "dispatched", "target": "private ledger", "detail": "input sent"})

    with Computer(app_provider=library) as computer:
        monkeypatch.setattr(type(computer._controller), "run", native)
        proof = verify(library, key, "pay", {"memo": "authorized"}, check, output=target)
        publish(library, key, proof["revision"])
        for _ in range(2):
            with pytest.raises(ValueError, match="empty"):
                verify(library, key, "pay", {"memo": ""}, check, output=target)
        with pytest.raises(TimeoutError) as failure:
            verify(library, key, "pay", {"memo": "uncertain"}, check, output=target)
        progress = failure.value.experience_verification
        assert progress["action_receipts"] == 1 and progress["last_action"]["status"] == "dispatched"
        with pytest.raises(ValueError, match="rerun"):
            verify(library, key, "pay", {"memo": "uncertain"}, check, output=target)
        with pytest.raises(ValueError, match="failed"):
            publish(library, key, proof["revision"])
        app = computer.app(key)
        with pytest.raises(ValueError):
            app.pay("")
        assert target.read_text().splitlines() == ["authorized", "uncertain"]
        with pytest.raises(TimeoutError):
            app.pay("uncertain")
        assert calls[-1] == {"app": key, "method": "pay", "revision": proof["revision"], "status": "failed"}
        assert target.read_text().splitlines() == ["authorized", "uncertain", "uncertain"]


def test_failed_experience_receipt_listener_preserves_delivery_to_host(monkeypatch):
    delivered = []
    receipt = {"status": "dispatched", "target": "fixture", "detail": "saved"}
    monkeypatch.setattr(events, "_action_handler", delivered.append)

    def unavailable(_):
        raise OSError("journal unavailable")

    with events.listen_to_actions(unavailable), pytest.raises(RuntimeError, match="journal unavailable"):
        events.action_completed(receipt)
    assert delivered == [receipt]


@pytest.fixture
def published(tmp_path):
    library, key = ExperienceLibrary(tmp_path / "library"), "test.editor"
    target = tmp_path / "document"
    target.write_text("value")
    path = working_file(library, key)
    path.write_text(
        path.read_text()
        + (
            "\n    def read_value(self, document):\n        from pathlib import Path\n"
            "        return Path(document).read_text()\n"
        )
    )
    check = tmp_path / "check.py"
    check.write_text("def check(app, result, args, *, output):\n    assert output.decode() == result\n")
    proof = verify(library, key, "read_value", {"document": str(target)}, check, output=target)
    return library, publish(library, key, proof["revision"]), path, target, check


def test_plain_mcp_client_discovers_and_calls_a_published_method(published):
    library, card, _, document, _ = published
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "computer_use_mcp"],
        env={"COMPUTER_USE_EXPERIENCE_DIR": str(library.root)},
    )

    async def use_method():
        async with stdio_client(params) as streams, ClientSession(*streams) as client:
            await client.initialize()
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            assert 'computer.document("compile")' in tools["computer_use"].description
            assert "App.begin_drag" in tools["computer_use"].description
            templates = (await client.list_resource_templates()).resourceTemplates
            uri = next(t.uriTemplate for t in templates if t.uriTemplate.startswith("computer-use://experience/"))
            resource = await client.read_resource(uri.replace("{?text}", "?text=" + card["app"]))
            entry, = json.loads(resource.contents[0].text)
            assert entry["methods"][0]["signature"] == "read_value(document)"
            code = (
                "try:\n    Editor\nexcept NameError:\n    pass\nelse:\n"
                "    raise AssertionError('Published classes must not occupy script globals')\n"
                "from computer_use.session.events import drag_result_completed\n"
                "drag_result_completed({'state': 'released'}, scope='app')\n"
                f"print(computer.app({entry['app']!r}).read_value({str(document)!r}))"
            )
            result = await client.call_tool("computer_use", {"title": "Read document", "code": code})
            assert not result.isError
            assert any(document.read_text() in item.text.splitlines() for item in result.content if item.type == "text")
            drag, = result.meta["computer-use"]["dragResults"]
            assert drag["scope"] == "app" and drag["gesture"]["state"] == "released"
            call, = result.meta["computer-use"]["experienceCalls"]
            assert call == {
                "app": card["app"], "method": "read_value", "revision": card["revision"], "status": "succeeded"
            }

    asyncio.run(use_method())


def test_discovery_reads_legacy_cards_without_loading_application_source(published):
    library, card, _, _, _ = published
    key = card["app"]
    del card["class_name"]
    (library.app_directory(key) / "active.json").write_text(json.dumps(card))
    (library.snapshot(key, card["revision"]) / "experience.py").unlink()
    assert library.mentioned("Editor") == [
        {"app": key, "methods": [{"signature": "read_value(document)", "summary": ""}]}
    ]


def test_editing_a_helper_requires_rechecking_direct_and_transitive_callers(published):
    library, card, path, document, check = published
    key, args = card["app"], {"document": str(document)}
    source = path.read_text() + (
        "\n    def _label(self, document):\n        return self.read_value(document).strip()\n"
        "    def label(self, document):\n        return self._label(document)\n"
        "    def summary(self, document):\n        return self.label(document)\n"
    )
    path.write_text(source)
    for method in ("label", "summary"):
        verify(library, key, method, args, check, output=document)
    original = publish(library, key, digest(source))

    with Computer(app_provider=library) as computer:
        old_handle = computer.app(key)
        updated = source.replace(".strip()", ".upper()")
        path.write_text(updated)
        with pytest.raises(ValueError, match="label, summary"):
            publish(library, key, digest(updated))
        check.write_text("def check(app, result, args, *, output):\n    assert result == output.decode().upper()\n")
        proof = verify(library, key, "label", args, check, output=document)
        with pytest.raises(ValueError, match="summary"):
            publish(library, key, proof["revision"])
        assert library.active(key)["revision"] == original["revision"]
        proof = verify(library, key, "summary", args, check, output=document)
        publish(library, key, proof["revision"])
        assert old_handle.summary(**args) == "value"

    with Computer(app_provider=ExperienceLibrary(library.root)) as new_session:
        assert new_session.app(key).summary(**args) == "VALUE"


def test_false_result_requires_independent_evidence_before_publication(published):
    library, card, path, document, check = published
    key, args = card["app"], {"document": str(document)}
    document.write_bytes(b"")
    source = path.read_text() + "\n    def has_text(self, document):\n        return bool(self.read_value(document))\n"
    path.write_text(source)
    check.write_text("def check(app, result, args):\n    assert result is False\n")
    with pytest.raises(ValueError, match="Missing independent observation"):
        verify(library, key, "has_text", args, check)
    with pytest.raises(ValueError, match="failed or unfinished"):
        publish(library, key, digest(source))
    check.write_text("def check(app, result, args, *, output):\n    assert result is bool(output)\n")
    proof = verify(library, key, "has_text", args, check, output=document)
    assert proof["returned"] is False
    publish(library, key, proof["revision"])
    with Computer(app_provider=library) as computer:
        assert computer.app(key).has_text(**args) is False


def test_rollback_rejects_corrupted_snapshot_and_preserves_active_method(published):
    library, card, path, document, _ = published
    key = card["app"]
    updated = path.read_text() + "\n"
    path.write_text(updated)
    current = publish(library, key, digest(updated))
    (library.snapshot(key, card["revision"]) / path.name).write_bytes(b"# damaged snapshot\n")
    with pytest.raises(ValueError, match="differs from the verified revision"):
        rollback(library, key, card["revision"])
    assert library.active(key)["revision"] == current["revision"]
    with Computer(app_provider=ExperienceLibrary(library.root)) as computer:
        assert computer.app(key).read_value(str(document)) == "value"


@pytest.mark.parametrize("monitor", [False, True])
def test_published_method_refuses_known_other_receiver_before_business_code(published, monitor):
    library, card, _, target, _ = published
    calls = []
    provider = ExperienceLibrary(library.root, on_call=(lambda call: calls.append(dict(call))) if monitor else None)
    with Computer(app_provider=provider) as computer:
        controller = computer._controller
        ref = controller.interfaces.references.publish(
            ApplicationEntry(controller.transport.session, "instance:other", "Other", True, "test.other")
        )
        cls = type(computer.app(card["app"]))
        wrong = computer.app(ref, app_class=App)
        with pytest.raises(ValueError, match=r"test.editor.*test.other"):
            cls.from_app(wrong).read_value(str(target.with_name("would-fail-if-executed")))
        if monitor:
            assert calls[-1]["app"] == card["app"] and calls[-1]["status"] == "failed"


def test_existing_library_seeds_once_and_new_method_inherits_unaffected_proof(published, monkeypatch):
    library, card, path, target, check = published
    key = card["app"]
    path.unlink()
    (path.parent / ".compile" / "base.json").unlink()
    original = working_file(library, key).read_bytes()
    assert original == (library.snapshot(key, card["revision"]) / path.name).read_bytes()
    path.write_bytes(original + b"\n    def duplicate(self, document):\n        return self.read_value(document)\n")
    assert working_file(library, key).read_bytes() != original
    with pytest.raises(ValueError, match="Verify the current source for: duplicate"):
        publish(library, key, digest(path.read_text()))
    proof = verify(library, key, "duplicate", {"document": str(target)}, check, output=target)
    updated = publish(library, key, proof["revision"])
    checks = read_json(library.snapshot(key, updated["revision"]) / "checks.json")
    assert checks["read_value"][0]["revision"] == card["revision"]

    monkeypatch.setenv("COMPUTER_USE_EXPERIENCE_DIR", str(library.root))

    async def new_session():
        worker = ExecutionSession(10000)
        try:
            response = await worker.execute(f"print(computer.app({key!r}).duplicate({str(target)!r}))")
            assert not response.get("isError")
            (call,) = response["_meta"]["computer-use"]["experienceCalls"]
            assert (call["method"], call["revision"], call["status"]) == ("duplicate", updated["revision"], "succeeded")
        finally:
            await worker.close()

    asyncio.run(new_session())
    working = path.read_bytes()
    rollback(library, key, card["revision"])
    with pytest.raises(ValueError, match="Merge"):
        publish(library, key, updated["revision"])
    assert path.read_bytes() == working and library.active(key)["revision"] == card["revision"]


def test_python_only_host_delivers_check_failure_and_reconciles_in_a_new_worker(published, monkeypatch):
    library, card, _, target, check_file = published
    monkeypatch.setenv("COMPUTER_USE_EXPERIENCE_DIR", str(library.root))
    check_file.write_text('def check(app, result, args, *, output):\n    raise ValueError("unavailable")\n')
    command = [
        "verify",
        card["app"],
        "read_value",
        "--args",
        json.dumps({"document": str(target)}),
        "--check",
        str(check_file),
        "--output",
        str(target),
    ]
    code = f"from computer_use.compile.__main__ import main\nprint(main({command!r}))"

    async def run():
        worker = ExecutionSession(10000)
        try:
            return await worker.execute(code)
        finally:
            await worker.close()

    failed = asyncio.run(run())
    progress = failed["_meta"]["computer-use"]["verification"]
    assert failed["isError"] and progress["phase"] == "check" and progress["execution"] == 1
    assert any("Candidate already returned" in part.get("text", "") for part in failed["content"])
    check_file.write_text("def check(app, result, args, *, output):\n    assert result == output.decode()\n")
    accepted = asyncio.run(run())
    assert not accepted.get("isError")
    proof = json.loads(next(part["text"] for part in accepted["content"] if '"execution"' in part.get("text", "")))
    assert proof["execution"] == 1 and proof["returned"] == "value"
