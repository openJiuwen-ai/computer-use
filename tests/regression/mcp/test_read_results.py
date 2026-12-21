# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Public reads display their results in both Python and the persistent MCP worker."""

import asyncio
import io
import json
import sys
from contextlib import redirect_stdout
from textwrap import dedent
from unittest.mock import AsyncMock

import pytest
from computer_use import App, Computer
from computer_use.client.computer import Element, observation_state
from computer_use.client.result_presentation import captured_text
from computer_use.client.visual import VisualElement
from computer_use.compile import __main__ as compile_command
from computer_use.identity import FrozenRecord
from computer_use.visual.model import VisualElementInfo
from computer_use_mcp.output import OutputBuffer
from computer_use_mcp.session import ExecutionSession


def test_standalone_reads_print_once_and_return_the_original_values(capsys):
    class Editor(App):
        pass

    apps = [FrozenRecord({"id": 0}, display="app=0 'Editor'")]
    windows = FrozenRecord({"windows": ()}, display="No visible windows for Editor.")
    tree = observation_state({"text": "Editor tree"})
    image = observation_state({"text": "Editor window", "screenshot": b"raw-pixels"})
    page = captured_text({"text": "first\nsecond", "total": 18, "next": "part2"}, {"ref": 7})
    with Computer() as computer:
        controller = computer._controller
        controller.run = AsyncMock(side_effect=[apps, windows, tree, image, tree, page])
        app = Editor.from_app(computer.app("Editor"))
        element = Element(controller, app, {}, _internal=True)
        region = VisualElementInfo(ref=1, label="Export", rect=(0, 0, 20, 10))
        visual = VisualElement(controller, app, region, _internal=True)

        assert computer.list_apps() is apps
        assert computer.list_windows(app_name="Editor") is windows
        assert computer.read(view="tree", visual="always") is tree
        assert app.read(view="image") is image
        assert element.read(cursor="next") is tree
        assert element.read_text() is page
        assert visual.read_text().text == "Export"
        details = tree.read_details(length=8)
        guide = Computer.document("compile")

    output = capsys.readouterr().out
    assert output.splitlines()[:4] == [
        "[app=0 'Editor']", "No visible windows for Editor.", "Editor tree", "Editor window",
    ]
    assert output.count("Editor tree") == 2 and output.count("Editor window") == 1
    assert "10 bytes" in output and "raw-pixels" not in output and image.screenshot == b"raw-pixels"
    assert "Captured text from element 7.\nfirst\nsecond\nNext cursor: 'part2'\nExport\n" in output
    assert f"{details.text}\nNext cursor: {details.next!r}\n" in output
    assert output.endswith(guide + "\n")


def test_terminal_encoding_preserves_the_returned_native_characters():
    data = io.BytesIO()
    text = "Field \ud800"
    with io.TextIOWrapper(data, encoding="ascii", write_through=True) as stream, redirect_stdout(stream):
        page = observation_state({"text": text}).read_details()
        assert page.text.endswith(text) and data.getvalue().endswith(b"Field \\ud800\n")


def test_gui_python_read_returns_its_value_without_a_console(monkeypatch):
    monkeypatch.setattr(sys, "stdout", None)
    assert Computer.document("compile").strip()


def test_compile_verify_cli_emits_one_json_record_when_an_example_reads(monkeypatch, capsys):
    def verify(*args, **kwargs):
        observation = observation_state({"text": "verified state"})
        return {"text": observation.read_details().text}

    monkeypatch.setattr(compile_command, "verify", verify)
    monkeypatch.setattr(sys, "argv", ["compile", "verify", "app", "example", "--check", "check.py"])
    compile_command.cli()
    captured = capsys.readouterr()
    assert "verified state" in captured.err
    (record,) = captured.out.splitlines()
    assert json.loads(record)["text"].endswith("verified state")
    guide = Computer.document("compile")
    assert capsys.readouterr().out == guide + "\n"


def test_compile_help_uses_stdout(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["compile", "--help"])
    with pytest.raises(SystemExit) as exit_status:
        compile_command.cli()
    output = capsys.readouterr()
    assert exit_status.value.code == 0 and "usage:" in output.out and not output.err


def test_public_reads_display_in_order_and_keep_their_python_values(tmp_path, monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(allow_global_input=False)
        try:

            async def execute(code):
                result = await session.execute(dedent(code))
                text = "\n".join(block["text"] for block in result["content"])
                assert not result.get("isError"), text
                return text

            await execute("""
                from unittest.mock import AsyncMock
                from computer_use.client.computer import Element, observation_state
                from computer_use.client.result_presentation import captured_text
                from computer_use.client.visual import VisualElement
                from computer_use.identity import FrozenRecord
                from computer_use.visual.model import VisualElementInfo
                controller = computer._controller
                app = computer.app("Editor")
                field = Element(controller, app, {}, _internal=True)
                region = VisualElementInfo(ref=1, label="Export", rect=(0, 0, 20, 10))
                visual = VisualElement(controller, app, region, _internal=True)
                observation = observation_state({"text": "editor tree", "details": "editor details"})
                apps_fixture = [FrozenRecord({"id": 0}, display="app=0 'Editor'")]
                catalog = FrozenRecord({"windows": ()}, display="No visible windows for Editor.")
                controller.run = AsyncMock(side_effect=[apps_fixture, catalog])
            """)
            directories = await execute("""
                choices = computer.list_apps()
                computer.list_windows(app_name="Editor")
                assert choices[0].id == 0
            """)
            assert directories.splitlines() == ["[app=0 'Editor']", "No visible windows for Editor."]

            pages = await execute("""
                def read_field(request):
                    return captured_text(dict(text="first line", total=12, next="part2"), {"ref": 7})
                controller.run = AsyncMock(side_effect=read_field)
                page = field.read_text()
                print(page)
                visual.read_text()
                first = observation.read_details(length=8)
                assert page.next == "part2" and first.next
            """)
            assert pages.count("first line") == 1
            assert "Captured text from element 7." in pages and "Next cursor: 'part2'" in pages
            assert "Export" in pages and "Next cursor: 'details_" in pages
            tail = await execute("observation.read_details(cursor=first.next)")
            assert "editor details" in tail
            guide = await execute('guide = computer.document("compile")\nassert isinstance(guide, str)')
            assert guide == await execute("print(guide)")

            legacy = await execute("""
                controller.run = AsyncMock(return_value=choices)
                print(computer.list_apps())
                choices.clear()
                print(choices)
            """)
            assert legacy.splitlines() == ["[app=0 'Editor']", "[]"]

            failed = await session.execute(
                'computer.list_apps()\ncomputer.list_apps()\nraise ValueError("after reads")'
            )
            assert failed.get("isError")
            assert "\n".join(block["text"] for block in failed["content"]).splitlines() == [
                "[]",
                "[]",
                "ValueError: after reads",
            ]
        finally:
            await session.close()

    asyncio.run(run())


def test_paged_reads_leave_room_for_explicit_output_and_keep_their_values(tmp_path, monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(allow_global_input=False)
        try:
            result = await session.execute(dedent("""
                from computer_use.client.computer import observation_state
                source = "界" * 100_000
                observation = observation_state({"text": source})
                page = observation.read_details(length=16384)
                parts = [page.text]
                while page.next:
                    page = observation.read_details(cursor=page.next, length=16384)
                    parts.append(page.text)
                assert "".join(parts).endswith(source)
                print("summary", len(parts))
            """))
            text = "\n".join(block["text"] for block in result["content"])
            assert not result.get("isError"), text[-300:]
            assert "界" in text and text.endswith("summary 7")
            assert text.count("MCP output limit") == 1
            assert len(text.encode()) <= 256 * 1024

            result = await session.execute('observation.read_details(length=16384)\nprint("z" * (256 * 1024))')
            assert not result.get("isError")
            assert result["content"] == [{"type": "text", "text": "z" * (256 * 1024)}]
        finally:
            await session.close()

    asyncio.run(run())


@pytest.fixture
def run_read_script(tmp_path, monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def execute(code, timeout_ms):
        session = ExecutionSession(allow_global_input=False)
        try:
            if timeout_ms is not None:
                await session.execute("pass")
                session.timeout_ms = timeout_ms
            return await session.execute(dedent(code))
        finally:
            await session.close()

    def run(code, *, timeout_ms=None):
        return asyncio.run(execute(code, timeout_ms))

    return run


@pytest.mark.parametrize(
    ("characters", "extra"),
    [
        (100_000, 0),  # The last page never entered the automatic preview.
        (80_000, 32_768),  # A later print would displace the queued preview.
        (5, 0),  # Even with ample space, display the page only once.
    ],
)
def test_printed_page_survives_both_preview_limits_once(run_read_script, characters, extra):
    result = run_read_script(f"""
        from computer_use.client.computer import observation_state
        observation = observation_state({{"text": "界" * {characters} + "TARGET"}})
        page = observation.read_details(length=16384)
        while page.next:
            page = observation.read_details(cursor=page.next, length=16384)
        print(page)
        print("summary" + "z" * {extra})
    """)
    text = "\n".join(block["text"] for block in result["content"])
    assert not result.get("isError"), text[-100:]
    assert text.count("TARGET") == 1
    assert text.endswith("TARGET\nsummary" + "z" * extra)
    assert len(text.encode()) <= OutputBuffer.TEXT_LIMIT


def test_terminal_error_fits_when_read_previews_fill_the_text_limit(run_read_script):
    # These pages, their cursor hints and the separators use exactly 256 KiB.
    result = run_read_script("""
        from computer_use.client.computer import observation_state
        obs = observation_state({"text": "x" * 16384})
        for _ in range(15):
            obs.read_details(length=16384)
        obs.read_details(length=15473)
        raise ValueError("failure")
    """)
    assert result["isError"]
    texts = [block["text"] for block in result["content"] if block["type"] == "text"]
    assert texts[-1].endswith("ValueError: failure")
    assert sum(len(text.encode()) for text in texts) <= OutputBuffer.TEXT_LIMIT


@pytest.mark.parametrize("explicit", [False, True])
def test_worker_timeout_preserves_receipt_and_reset_diagnostic_with_full_output(run_read_script, explicit):
    receipt = "Action [dispatched]: #1 button. Sent once."
    result = run_read_script(f"""
        from threading import Event
        from computer_use.client.computer import observation_state
        from computer_use.session.events import action_completed
        action_completed({{"target": "button", "status": "dispatched", "detail": "Sent once."}})
        if {explicit}:
            print("x" * {OutputBuffer.TEXT_LIMIT - len(receipt) - 1})
        else:
            obs = observation_state({{"text": "x" * 16384}})
            for _ in range(15):
                obs.read_details(length=16384)
            obs.read_details(length={15473 - len(receipt) - 1})
        # Simulate a stalled worker. Explicit time.sleep gets its own wait allowance.
        Event().wait(4)
    """, timeout_ms=2000)
    assert result["isError"]
    texts = [block["text"] for block in result["content"] if block["type"] == "text"]
    assert receipt in texts[0] and "Completion: unknown" in texts[-1]
    assert "Execution exceeded 2000 ms" in texts[-1]
    assert sum(len(text.encode()) for text in texts) <= OutputBuffer.TEXT_LIMIT
    assert result["_meta"]["computer-use"]["progress"]["receipts"][0]["status"] == "dispatched"


@pytest.mark.parametrize("explicit", [False, True])
def test_user_stop_keeps_the_notice_and_receipt_with_full_read_output(tmp_path, monkeypatch, explicit):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(allow_global_input=False)
        try:
            task = session.execute(dedent(f"""
                import time
                from computer_use.client.computer import observation_state
                from computer_use.session.events import action_completed
                obs = observation_state({{"text": "x" * 16384}})
                def page(length):
                    result = obs.read_details(length=length)
                    if {explicit}:
                        print(result)
                for _ in range(15):
                    page(16384)
                page(15430)
                action_completed({{"target": "button", "status": "dispatched", "detail": "Sent once."}})
                for _ in range(200):
                    time.sleep(0.03)
            """))
            while not task.done() and not (session._pending and session._pending["receipts"]):
                await asyncio.sleep(0.01)
            assert session._pending is not None
            session._stop_by_user(session._pending["id"])
            result = await task
            assert result["isError"]
            texts = [block["text"] for block in result["content"] if block["type"] == "text"]
            assert "\n".join(texts).count("Execution stopped by the user (Esc).") == 1
            assert "Action [dispatched]" in "\n".join(texts)
            assert sum(len(text.encode()) for text in texts) <= OutputBuffer.TEXT_LIMIT
        finally:
            await session.close()

    asyncio.run(run())


def test_visual_text_reports_only_a_truncated_label(run_read_script):
    result = run_read_script("""
        from computer_use.client.visual import VisualElement
        from computer_use.visual.model import VisualElementInfo
        app = computer.app("Editor")
        def visual(label):
            region = VisualElementInfo(ref=1, label=label, rect=(0, 0, 20, 10))
            return VisualElement(computer._controller, app, region, _internal=True)
        print(visual("Export as PDF").read_text(length=6))
        visual("Export").read_text(length=6)
        visual("A\\nB").read_text()
    """)
    assert not result.get("isError")
    text = "\n".join(block["text"] for block in result["content"])
    assert text.splitlines() == [
        "Export", "Showing 6 of 13 characters. Increase length to read more.", "Export", "A", "B",
    ]


def test_read_previews_preserve_interleaved_progress_and_the_final_image_slot():
    output = OutputBuffer()
    output.append({"type": "text", "text": "before"}, True)
    output.append_read("first page")
    output.append({"type": "text", "text": "after"}, True)
    caption = {"type": "text", "text": "Image 1"}
    output.append(caption)
    image = {"type": "image", "mimeType": "image/png", "data": "fixture"}
    output.append(image)
    caption["text"] = "Image 1, final coordinates"
    assert output.final_content() == [{"type": "text", "text": "before\nfirst page\nafter"}, caption, image]

    for _ in range(124):
        output.append({"type": "text", "text": "receipt"})
    output.append_read("last page")
    output.append(image)
    blocks = output.final_content()
    assert len(blocks) == 128 and blocks[-1] == image
    assert "first page" in blocks[0]["text"]
    assert all("last page" not in block.get("text", "") for block in blocks)
