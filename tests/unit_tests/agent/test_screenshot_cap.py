# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""History must not grow one screenshot per step.

Run 174447 (calc.crosssheet_chart) reached 66 images and 200,766 estimated
tokens, then the gateway answered ``413 Payload Too Large`` and 1916 s of work
was thrown away.  ``compact_screenshots`` cannot prevent that: it needs engine
scope evidence and only folds repeats of a single window.  ``trim_screenshots``
is the hard cap that does not depend on either.
"""

from types import SimpleNamespace

from computer_use_agent.history import MAX_IMAGES, trim_screenshots


def _message(role, content):
    return SimpleNamespace(role=role, content=content, metadata={}, model_copy=lambda update: SimpleNamespace(
        role=update.get("role", role), content=update.get("content", content), metadata={}
    ))


def _image(label):
    return {"type": "text", "text": label}, {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{label}"}}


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
