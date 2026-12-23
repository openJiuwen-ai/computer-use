# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Text and structured receipts delivered by the MCP worker."""

import asyncio
from textwrap import dedent

import pytest
from computer_use import ComputerUseError
from computer_use.interaction.read.presentation.actions.presentation import ActionPresentation
from computer_use.json import dumps, utf8
from computer_use_mcp.output import OutputBuffer
from computer_use_mcp.receipts import failure_text
from computer_use_mcp.session import ExecutionSession


@pytest.mark.parametrize("payload", ["YWJjZA==", 'quoted"by\\name', "line\nbreak", "图"])
def test_image_budget_matches_encoded_json_with_metadata(payload):
    block = {"type": "image", "mimeType": "image/png", "data": payload, "_meta": {"caption": "图片"}}
    output = OutputBuffer()
    output.append(block)
    assert output.remaining_bytes == output.BYTE_LIMIT - len(utf8(dumps(block)))


def test_image_caption_overflow_preserves_session_and_dispatched_receipt(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(allow_global_input=False)
        try:
            result = await session.execute(dedent("""
                from io import BytesIO
                from PIL import Image
                from computer_use.session.events import action_completed
                buf = BytesIO()
                Image.new("RGB", (40, 30)).save(buf, "PNG")
                print_image(buf.getvalue())
                print("z" * (256 * 1024 - 55))
                action_completed(dict(status="dispatched", target="Window 1", intent="click", detail="Sent."))
            """))
            progress = result["_meta"]["computer-use"]["progress"]
            assert progress["receipts"][0]["status"] == "dispatched"
            assert progress["completion"] == "finished"
            assert "Action [dispatched]" in result["content"][0]["text"]
            assert not any(block["type"] == "image" for block in result["content"])
            followup = await session.execute("print(buf.tell() > 0)")
            assert followup["content"][0]["text"] == "True"
        finally:
            await session.close()

    asyncio.run(run())


def test_receipt_observation_and_explicit_print_share_the_action_number(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(allow_global_input=False)
        try:

            async def execute(code):
                reply = await session.execute(dedent(code))
                text = "\n".join(block["text"] for block in reply["content"])
                assert not reply.get("isError"), text
                return text, reply["_meta"]["computer-use"]["receipts"]

            text, receipts = await execute("""
                from types import SimpleNamespace
                from computer_use.session.events import action_completed
                from computer_use.session.results import action_result
                receipt = dict(status="dispatched", target="Window 2", intent="click",
                               detail="Click dispatched through the selected native delivery.")
                view = SimpleNamespace(observation=None, observation_status="unavailable",
                                       observation_error={"detail": "Window image timed out.", "session_usable": True},
                                       window_lifecycle="closed", choices=({"id": 4, "title": "Main"},))
                action_completed(receipt)
                clicked = action_result(receipt, observation=view)
                print(clicked)
                print("clicked", clicked, sep=" | ")
            """)
            assert text.splitlines() == [
                "Action [dispatched]: #1 Window 2 / click.",
                "Related observation [unavailable] for action #1: Window image timed out.",
                "Original window: closed.",
                "Current windows:",
                "window=4 Main",
                "clicked | Action #1",
            ]
            assert [item["detail"] for item in receipts] == ["Click dispatched through the selected native delivery."]

            earlier, receipts = await execute('print("previous", clicked, sep=" | ")')
            assert earlier == "previous | Earlier action [dispatched]: Window 2 / click."
            assert receipts == []

            _, receipts = await execute("""
                changes = {"global_input": "no", "cursor": "no", "keyboard_focus": "yes", "target_order": "unknown",
                           "clipboard": "no", "input_activity": "yes"}
                observed = {"foreground_changed": "yes", "foreground_restoration": "ownershipLost",
                            "desktop_changes": changes}
                action_completed({**receipt, "impact": {"attempts": [{"dispatch": "dispatched", "actual": observed}]}})
            """)
            evidence = receipts[0]["impact"]["attempts"][0]["actual"]
            assert evidence["foreground_restoration"] == "ownershipLost"
            assert evidence["desktop_changes"]["global_input"] == "no"
            assert evidence["desktop_changes"]["keyboard_focus"] == "yes"

            # A read gap can arrive before the matching write receipt, including in a batch of equal clicks.
            before_receipt, _ = await execute("""
                action_completed(receipt)
                later = dict(receipt)
                action_result(later, observation=view)
                action_completed(later)
            """)
            assert "for Window 2: Window image timed out.\nAction: dispatched" in before_receipt
            assert "for action #1" not in before_receipt
            assert "Action [dispatched]: #2 Window 2 / click." in before_receipt

            omitted, receipts = await execute("""
                from computer_use_mcp.output import OutputBuffer
                limit = OutputBuffer.TEXT_LIMIT
                try:
                    OutputBuffer.TEXT_LIMIT = 1
                    action_completed(receipt)
                except RuntimeError:
                    pass
                finally:
                    OutputBuffer.TEXT_LIMIT = limit
                result = action_result(receipt, observation=view)
                print(result)
            """)
            assert "for Window 2: Window image timed out.\nAction: dispatched" in omitted
            assert "#1" not in omitted and len(receipts) == 1

            lost_session, _ = await execute("""
                from computer_use import ComputerUseError
                from computer_use.session.events import action_observation_completed
                error = ComputerUseError({"code": "execution_unknown", "target": "Editor", "effect": "partial",
                                          "detail": "Two characters entered."}, method="type_text")
                error.observation_status = "unavailable"
                error.observation_error = {"detail": "Connection closed.", "session_usable": False}
                action_observation_completed(error)
            """)
            assert lost_session.splitlines() == [
                "Related observation [unavailable] for Editor: Connection closed.",
                "Effect: partial",
                "Read the app again for current window and element references.",
            ]
        finally:
            await session.close()

    asyncio.run(run())


@pytest.mark.parametrize(
    ("status", "detail", "shown"),
    [
        ("dispatched", "Native action dispatched.", ""),
        ("verified", "Field value matched.", "Field value matched."),
        ("dispatched", "Native action dispatched. Clipboard restoration failed.", "Clipboard restoration failed."),
    ],
)
def test_receipt_keeps_verification_and_cleanup(status, detail, shown):
    receipt = {"status": status, "detail": detail, "target": "Editor", "intent": "paste", "scope_cleanup": "unknown"}
    actions = ActionPresentation()
    with actions.render_for_output(receipt) as (_, text):
        assert text.endswith("Scope cleanup: unknown.")
        if shown:
            assert shown in text
        else:
            assert detail not in text
    assert actions.receipts() == [receipt]


@pytest.mark.parametrize(
    ("intent", "detail", "rendered"),
    [
        ("insert", "insert dispatched to the selected receiver.", "To selected receiver."),
        ("replace", "Target text-value replacement dispatched.", "Via text value."),
        ("key", "Key sent to the window. In-app receiver unconfirmed.", None),
        ("paste", "paste dispatched to the selected receiver. Original clipboard restored.", None),
        ("insert", "replace dispatched to the selected receiver.", None),
        ("click", "Sent.", None),
    ],
)
def test_action_detail_preserves_receiver_and_never_expands_short_repeats(intent, detail, rendered):
    actions = ActionPresentation()
    expected = rendered or detail
    for number in (1, 2):
        receipt = {"status": "dispatched", "detail": detail, "target": "Window 0", "intent": intent}
        with actions.render_for_output(receipt) as (_, text):
            reference = "Result detail: same as action #1."
            suffix = expected if number == 1 or len(expected) <= len(reference) else reference
            assert text == f"Action [dispatched]: #{number} Window 0 / {intent}. {suffix}"
        assert actions.for_notice(receipt, number).endswith(expected)
        assert receipt["detail"] == detail
    assert detail in actions.for_notice({**receipt, "status": "verified"}, 3)


def test_caught_and_uncaught_failures_show_final_effect_and_preserve_diagnostics(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(allow_global_input=False)
        try:
            caught = await session.execute(
                dedent("""
                from computer_use import ComputerUseError
                error = ComputerUseError({"code": "execution_unknown", "effect": "none", "target": "Editor",
                                          "detail": "Typing interrupted."}, method="type_text")
                error.effect = "partial"
                error.impact = {"attempts": [{"dispatch": "partial", "cleanup": "unknown",
                                               "preparation": ["receiver prepared"], "actual": {
                                                   "foreground_changed": "yes", "foreground_restoration": "failed",
                                                   "clipboard_restoration": "unknown", "effects": []}}]}
                try:
                    raise error
                except ComputerUseError as caught:
                    print("caught", caught)
            """)
            )
            shown = caught["content"][0]["text"]
            assert "Typing interrupted." in shown and "Effect: partial" in shown
            assert "Effect: none" not in shown and "Attempt 1:" not in shown and "receiver prepared" not in shown
            assert "cleanup: unknown" in shown and "Foreground restoration: failed" in shown
            assert "Clipboard restoration: unknown" in shown

            original = await session.execute("print(str(error))")
            assert "Attempt 1:" in original["content"][0]["text"]
            collection = await session.execute("print([error])")
            assert (
                "Effect: partial" in collection["content"][0]["text"]
                and "Effect: none" not in collection["content"][0]["text"]
            )
            failed = await session.execute('error.detail += "x" * 5000\nraise error')
            text = failed["content"][0]["text"]
            assert failed["isError"] and len(text) <= 4096
            assert (
                "Typing interrupted." in text and "Effect: partial" in text and "Foreground restoration: failed" in text
            )
            metadata = failed["_meta"]["computer-use"]
            assert metadata["failure"]["impact"]["attempts"][0]["preparation"] == ["receiver prepared"]
            assert metadata["progress"]["failure"] == {
                "code": "execution_unknown",
                "effect": "partial",
                "target": "Editor",
            }
        finally:
            await session.close()

    asyncio.run(run())


def test_failure_summary_distinguishes_input_from_preparation_and_receipts():
    error = ComputerUseError(
        {"code": "stale_target", "effect": "possible", "target": "Editor", "detail": "Window closed."}
    )
    error.window_lifecycle = "closed"
    actual = {
        "coverage": "complete",
        "omitted_effects": 0,
        "effects": [{"stage": "preparation", "device": "mouse", "transport": "globalHID", "state": "invoked"}],
    }
    attempt = {"dispatch": "notDispatched", "cleanup": "complete", "actual": actual}
    error.impact = {"attempts": [attempt]}
    assert "Requested input: not dispatched." in failure_text(error)
    assert "desktop input event" not in failure_text(error)
    actual["coverage"] = "partial"
    assert "not dispatched" not in failure_text(error)
    actual["coverage"] = "complete"
    error.action_receipt = {"status": "dispatched", "target": "Editor", "intent": "click", "detail": "Click sent."}
    assert "Action [dispatched]" in failure_text(error) and "not dispatched" not in failure_text(error)
    actual["effects"][0].update(stage="input", state="possible")
    assert "A desktop input event may have been sent." in failure_text(error)
    actual["effects"][0]["state"] = "invoked"
    assert "A desktop input event was sent." in failure_text(error)


def test_text_pages_display_on_request_with_original_lines_and_continuation(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(allow_global_input=False)
        try:
            stored = await session.execute(
                dedent("""
                from types import SimpleNamespace
                from computer_use.client.result_presentation import captured_text
                from computer_use.session.detail_pages import CapturedDetailPages
                page = captured_text({"text": "one\\ntwo", "total": 10, "next": "part2"},
                                     {"ref": 7, "observed": {"id": "native-observation"}})
                details = CapturedDetailPages(SimpleNamespace(text="A\\nB")).read()
                print("stored", page.total)
            """)
            )
            assert stored["content"] == [{"type": "text", "text": "stored 10"}]
            shown = await session.execute("print(page)\nprint(details)")
            text = "\n".join(b["text"] for b in shown["content"])
            assert text.splitlines() == [
                "Captured text from element 7.",
                "one",
                "two",
                "Next cursor: 'part2'",
                "Captured details (same observation):",
                "A",
                "B",
            ]
        finally:
            await session.close()

    asyncio.run(run())


def test_empty_selection_returns_a_script_error_and_keeps_prior_work(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(timeout_ms=2000, allow_global_input=False)
        try:
            result = await session.execute(
                dedent("""
                from computer_use.session.events import action_completed
                apps = ["Editor"]
                action_completed({"status": "dispatched", "target": "Editor", "intent": "click",
                                  "detail": "Click dispatched through the selected native delivery."})
                selected = next(app for app in apps if app == "Missing")
            """)
            )
            assert result["isError"]
            assert result["content"][-1]["text"] == "StopIteration: no next item."
            assert result["_meta"]["computer-use"]["progress"]["completion"] == "finished"
            assert [item["intent"] for item in result["_meta"]["computer-use"]["receipts"]] == ["click"]
            continued = await session.execute('print(apps[0], "selected" in globals())')
            assert continued["content"] == [{"type": "text", "text": "Editor False"}]
        finally:
            await session.close()

    asyncio.run(run())


def test_only_an_admitted_print_of_the_original_result_settles_a_receipt(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        session = ExecutionSession(allow_global_input=False)
        try:
            setup = dedent("""
                from computer_use.session.events import action_completed
                from computer_use.session.results import action_result
                from computer_use_mcp.output import OutputBuffer

                def omitted():
                    receipt = dict(status="dispatched", target="Window 2", intent="click", detail="Sent.")
                    limit = OutputBuffer.TEXT_LIMIT
                    try:
                        OutputBuffer.TEXT_LIMIT = 1
                        action_completed(receipt)
                    except RuntimeError:
                        pass
                    finally:
                        OutputBuffer.TEXT_LIMIT = limit
                    return action_result(receipt)
            """)
            # Equal fields do not identify a dispatch. Text can also be printed
            # without an SDK result, and a second attempted print can itself fail.
            duplicate = await session.execute(setup + dedent("""
                first, second = omitted(), omitted()
                print("first", first, sep=" | ")
                print("Action [dispatched]: Window 2 / click. Sent.")
                try:
                    print("x" * OutputBuffer.TEXT_LIMIT, second)
                except RuntimeError:
                    pass
            """))
            text = "\n".join(block["text"] for block in duplicate["content"])
            assert duplicate["isError"] and "first | Action [dispatched]" in text
            assert "#1 " not in text and text.count("#2 ") == 1
            assert duplicate["_meta"]["computer-use"]["progress"]["receiptCount"] == 2

            task = session.execute("value = omitted()\nprint(value)\nwhile True:\n    pass")
            async with asyncio.timeout(5):
                while session._pending is None or not session._pending["output"].content:
                    await asyncio.sleep(0.01)
            await session.reset()
            reset = await asyncio.wait_for(task, 8)
            text = "\n".join(block["text"] for block in reset["content"])
            assert "Completion: unknown" in text and text.count("Action [dispatched]") == 1
            assert reset["_meta"]["computer-use"]["progress"]["receiptCount"] == 1
        finally:
            await session.close()

    asyncio.run(run())
