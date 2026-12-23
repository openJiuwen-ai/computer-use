# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""History must not grow one screenshot per step.

Run 174447 (calc.crosssheet_chart) reached 66 images and 200,766 estimated
tokens, then the gateway answered ``413 Payload Too Large`` and 1916 s of work
was thrown away.  ``compact_screenshots`` cannot prevent that: it needs engine
scope evidence and only folds repeats of a single window.  ``trim_screenshots``
is the hard cap that does not depend on either.
"""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from mcp.types import CallToolResult, ImageContent
from openjiuwen.core.foundation.llm.schema.message import ToolMessage, UserMessage
from openjiuwen.core.single_agent.agents.react_agent import ReActAgent
from openjiuwen.core.single_agent.rail.base import ToolCallInputs

from computer_use_agent import AgentConfig, ComputerUseToolkit
from computer_use_agent.history import MAX_IMAGES, ScopedImage, compact_transient_screenshots, trim_screenshots
from computer_use_agent.rails import ComputerUseRail


def _message(role, content):
    return SimpleNamespace(
        role=role,
        content=content,
        metadata={},
        model_copy=lambda update: SimpleNamespace(
            role=update.get("role", role), content=update.get("content", content), metadata={}
        ),
    )


def _image(label):
    return {"type": "text", "text": label}, {
        "type": "image_url",
        "image_url": {"url": f"data:image/png;base64,{label}"},
    }


def _history(count):
    messages = [_message("user", [{"type": "text", "text": "start"}])]
    for number in range(count):
        label, image = _image(f"Image run.1.{number}")
        messages.append(_message("tool", f"capture {number}"))
        messages.append(_message("user", [label, image]))
    return messages


def _images(messages):
    return [
        block
        for message in messages
        for block in (message.content if isinstance(message.content, list) else [])
        if isinstance(block, dict) and block.get("type") == "image_url"
    ]


def test_caps_history_at_the_most_recent_captures():
    messages = _history(12)
    assert len(_images(messages)) == 12

    assert trim_screenshots(messages) is True
    assert len(_images(messages)) == MAX_IMAGES


def test_drops_the_oldest_and_keeps_the_newest_in_order():
    messages = _history(12)
    trim_screenshots(messages)

    kept = [block["image_url"]["url"].rsplit(",", 1)[-1] for block in _images(messages)]
    assert kept == [f"Image run.1.{number}" for number in range(12 - MAX_IMAGES, 12)]


def test_placeholder_keeps_the_label_so_the_step_is_still_readable():
    messages = _history(12)
    trim_screenshots(messages)

    # The "Image run.1.0" label is its own text block before the image; only the
    # image block becomes a placeholder, so the step stays identifiable.
    assert messages[2].content[0]["text"] == "Image run.1.0"
    dropped = messages[2].content[1]
    assert dropped["type"] == "text"
    assert "Screenshot dropped from history" in dropped["text"]


def test_short_history_is_left_alone():
    messages = _history(3)
    assert trim_screenshots(messages) is False
    assert len(_images(messages)) == 3


def test_text_and_tool_messages_survive():
    messages = _history(12)
    trim_screenshots(messages)
    assert messages[0].content[0]["text"] == "start"
    assert messages[1].content == "capture 0"


def test_user_reference_images_are_not_part_of_the_quota():
    label, image = _image("reference")
    messages = [_message("user", [label, image])]
    for number in range(MAX_IMAGES):
        tool_label, tool_image = _image(f"Image run.1.{number}")
        messages.append(_message("tool", f"capture {number}"))
        messages.append(_message("user", [tool_label, tool_image]))
    assert trim_screenshots(messages) is False
    assert messages[0].content[1]["type"] == "image_url"
    assert len(_images(messages)) == MAX_IMAGES + 1


def test_repeated_scope_keeps_its_latest_image_across_model_calls():
    reference = {"type": "image_url", "image_url": {"url": "data:image/png;base64,reference"}}
    messages = [UserMessage(content=[reference])]
    context = SimpleNamespace(
        get_messages=lambda: messages,
        set_messages=lambda updated: messages.__setitem__(slice(None), updated),
    )
    rail = ComputerUseRail(SimpleNamespace())
    scopes = ["A", "B1", "B2", "B3", "B4", "B5", "B6", "A", "C8", "C9"]

    async def capture(scope, number):
        label = f"Image capture.{number}"
        url = f"data:image/png;base64,{scope}"
        messages.extend(
            [
                ToolMessage(content=f"Capture {scope}", tool_call_id=str(number)),
                UserMessage(
                    content=[
                        {"type": "text", "text": label},
                        {"type": "image_url", "image_url": {"url": url}},
                    ]
                ),
            ]
        )
        rail._image_scopes[label] = ScopedImage(scope, url)
        await rail.before_model_call(SimpleNamespace(context=context))
        assert messages[0].content == [reference]
        assert len(_images(messages)) <= MAX_IMAGES + 1

    async def run():
        for number, scope in enumerate(scopes):
            await capture(scope, number)
        # A was seen again just two calls ago. Its only retained bitmap must
        # be at that latest capture, not behind a now-evicted older reference.
        latest_a = messages[2 + 2 * 7]
        assert latest_a.content[1]["type"] == "image_url"
        assert latest_a.content[1]["image_url"]["url"] == "data:image/png;base64,A"
        assert [block["image_url"]["url"].rsplit(",", 1)[-1] for block in _images(messages)] == [
            "reference",
            "B2",
            "B3",
            "B4",
            "B5",
            "B6",
            "A",
            "C8",
            "C9",
        ]
        # Keeping the recent A does not pin it forever or bypass the quota.
        for number in range(MAX_IMAGES):
            await capture(f"new-{number}", len(scopes) + number)
        assert all(block["image_url"]["url"] != "data:image/png;base64,A" for block in _images(messages))
        assert len(_images(messages)) == MAX_IMAGES + 1

    asyncio.run(run())


def test_superseded_reprints_share_history_but_cannot_evict_the_only_active_picture(tmp_path):
    def image(index, *, current=False, after=False):
        meta = {"imageId": f"1.{index}", "observationScope": "window A"}
        if not current:
            meta["superseded"] = True
        if after:
            meta["capturedAfterAction"] = 1
        return ImageContent(
            type="image", data=f"{index:04}", mimeType="image/png", _meta={"computer-use": meta},
        )

    original = [image(0, current=True)] + [image(i) for i in range(1, MAX_IMAGES + 1)]
    progress = {"executionId": 2, "receipts": [{"status": "dispatched"}]}
    replies = [
        CallToolResult(content=original),
        CallToolResult(content=[image(0, current=True, after=True)], _meta={"computer-use": {"progress": progress}}),
    ]
    messages = []
    context = SimpleNamespace(
        get_messages=lambda: messages,
        set_messages=lambda updated: messages.__setitem__(slice(None), updated),
    )

    async def run():
        async with ComputerUseToolkit(AgentConfig(workspace=str(tmp_path))) as toolkit:
            toolkit.connection.call = AsyncMock(side_effect=replies)
            rail = ComputerUseRail(toolkit)
            for call in (1, 2):
                output = await toolkit.call("computer_use", {"code": "inspect"})
                message = ToolMessage(content=output.data["content"], tool_call_id=str(call))
                inputs = ToolCallInputs(tool_name="computer_use", tool_result=output, tool_msg=message)
                await rail.after_tool_call(SimpleNamespace(inputs=inputs))
                messages.extend([message, ReActAgent._build_multimodal_tool_results_message([output])])
                await rail.before_model_call(SimpleNamespace(context=context))
                retained = _images(messages)
                assert len(retained) == (MAX_IMAGES if call == 1 else 1)
                assert retained[0]["image_url"]["url"].endswith(",0000")
            assert "Still frame:" in message.content

    asyncio.run(run())


_NOTEPAD = "application:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
_EXPLORER = "application:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"


def _caption(kind, window, app, extra=""):
    if kind == "tooltip":
        size = "331x120"
    elif kind == "dialog":
        size = "1602x1067"
    elif kind == "explorer":
        size = "1963x1201"
    else:
        size = "2048x942"
    stale = "\nCoordinate mapping: stale." if kind == "stale" else ""
    preview = "Point preview (10, 10) on the 1963x1201 screenshot. " if kind == "preview" else ""
    body = preview or f"Image: window {size} px\nWindow reference: {window}\n"
    return (
        f"Image loaded from mcp: Image {window}\n{body}"
        f"Coordinate target=computer.app('{app}') (window={window}).{stale}{extra}"
    )


def _capture(messages, tool_text, *labels):
    content = []
    for label in labels:
        text, image = _image(label)
        content.extend((text, image))
    messages.append(_message("tool", tool_text))
    messages.append(_message("user", content))


def _kept_labels(messages):
    kept = []
    for message in messages:
        if not isinstance(message.content, list):
            continue
        for position, block in enumerate(message.content):
            if isinstance(block, dict) and block.get("type") == "image_url":
                kept.append(message.content[position - 1]["text"])
    return kept


def test_older_tooltip_preview_and_stale_frames_leave_history():
    messages = [_message("user", [{"type": "text", "text": "start"}])]
    _capture(
        messages,
        f'Window 1: "report - Notepad", App: "Notepad"; computer.app(\'{_NOTEPAD}\')',
        _caption("document", 1, _NOTEPAD),
        _caption("tooltip", 5, _NOTEPAD),
    )
    _capture(
        messages,
        f'Window 9: "另存为", App: "Notepad"; computer.app(\'{_NOTEPAD}\')',
        _caption("stale", 9, _NOTEPAD),
        _caption("preview", 3, _EXPLORER),
    )
    _capture(
        messages,
        f'Window 1: "report - Notepad", App: "Notepad"; computer.app(\'{_NOTEPAD}\')',
        _caption("document", 1, _NOTEPAD),
        _caption("tooltip", 8, _NOTEPAD),
    )

    assert compact_transient_screenshots(messages) is True
    kept = _kept_labels(messages)
    assert kept == [
        _caption("document", 1, _NOTEPAD),
        _caption("document", 1, _NOTEPAD),
        _caption("tooltip", 8, _NOTEPAD),
    ]
    assert messages[2].content[3]["text"].startswith("[Screenshot omitted from history:")


def test_closed_dialog_screenshot_drops_after_the_same_app_stops_listing_it():
    messages = [_message("user", [{"type": "text", "text": "start"}])]
    _capture(
        messages,
        (
            f'Window 1: "report - Notepad", App: "Notepad"; computer.app(\'{_NOTEPAD}\')\n'
            f'Window 9: "另存为", App: "Notepad"; computer.app(\'{_NOTEPAD}\')'
        ),
        _caption("document", 1, _NOTEPAD),
        _caption("dialog", 9, _NOTEPAD),
    )
    _capture(
        messages,
        f'Window 3: "cua_state", App: "Explorer"; computer.app(\'{_EXPLORER}\')',
        _caption("explorer", 3, _EXPLORER),
    )
    assert compact_transient_screenshots(messages) is False
    assert len(_images(messages)) == 3

    _capture(
        messages,
        f'Window 1: "report - Notepad", App: "Notepad"; computer.app(\'{_NOTEPAD}\')',
        _caption("document", 1, _NOTEPAD),
    )
    assert compact_transient_screenshots(messages) is True
    kept = _kept_labels(messages)
    assert _caption("dialog", 9, _NOTEPAD) not in kept
    assert _caption("document", 1, _NOTEPAD) in kept
    assert _caption("explorer", 3, _EXPLORER) in kept


def test_open_dialog_screenshot_stays_while_the_same_app_still_lists_it():
    messages = [_message("user", [{"type": "text", "text": "start"}])]
    _capture(
        messages,
        (
            f'Window 1: "report - Notepad", App: "Notepad"; computer.app(\'{_NOTEPAD}\')\n'
            f'Window 9: "另存为", App: "Notepad"; computer.app(\'{_NOTEPAD}\')'
        ),
        _caption("dialog", 9, _NOTEPAD),
    )
    _capture(
        messages,
        (
            f'Window 1: "report - Notepad", App: "Notepad"; computer.app(\'{_NOTEPAD}\')\n'
            f'Window 9: "另存为", App: "Notepad"; computer.app(\'{_NOTEPAD}\')'
        ),
        _caption("document", 1, _NOTEPAD),
    )
    assert compact_transient_screenshots(messages) is False
    assert _caption("dialog", 9, _NOTEPAD) in _kept_labels(messages)


def test_tiny_window_captures_are_not_treated_as_tooltips():
    messages = [_message("user", [{"type": "text", "text": "start"}])]
    tiny = "Image: window 8x8 px\nWindow reference: 1\nCoordinate target=computer.app('first window')"
    _capture(messages, 'Window 1: "first", App: "Test"', tiny)
    _capture(messages, 'Window 2: "second", App: "Test"', "Image: window 8x8 px\nWindow reference: 2")
    assert compact_transient_screenshots(messages) is False
    assert len(_images(messages)) == 2


def test_user_reference_images_survive_transient_compaction():
    label, image = _image("reference")
    messages = [_message("user", [label, image])]
    _capture(messages, "capture tooltip", _caption("tooltip", 5, _NOTEPAD))
    _capture(
        messages,
        f'Window 1: "report - Notepad", App: "Notepad"; computer.app(\'{_NOTEPAD}\')',
        _caption("document", 1, _NOTEPAD),
    )
    assert compact_transient_screenshots(messages) is True
    assert messages[0].content[1]["type"] == "image_url"
    assert _caption("tooltip", 5, _NOTEPAD) not in _kept_labels(messages)
