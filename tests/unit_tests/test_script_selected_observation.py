# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A printed line may shorten the observation it came from, not a later capture."""

import asyncio

from computer_use.client.host import (
    set_action_handler,
    set_diagnostic_handler,
    set_execution_guard,
    set_observation_handler,
    set_preview_handler,
    set_text_page_handler,
)
from computer_use.identity import Record
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.session import images as image_delivery
from computer_use.session.events import set_observation_handler as set_session_observation_handler
from computer_use.session.observation import lazy_observation
from computer_use_mcp.runtime import Runtime

FIRST = "Window 0 Editor\nshared tab line stays visible\nunique first capture content"
LATER = "Window 0 Editor\nshared tab line stays visible\nunique later capture content"
SHARED = "shared tab line stays visible"


def _deliver(code):
    previous_delivery = image_delivery.image_delivery_required()

    async def run():
        runtime = Runtime(lambda _event: None)
        source = Record()

        def capture(text):
            document = DisplayDocument.join((text,))
            state = lazy_observation(document, None)
            runtime.observation(
                {
                    "kind": "observed",
                    "observation": {
                        "source": source,
                        "scope": "window",
                        "view": "window",
                        "state": state,
                        "document": document,
                        "refs": {},
                        "full": False,
                        "explicitRead": True,
                        "publicApi": True,
                    },
                }
            )

        runtime.task_namespace["capture"] = lambda text: runtime.executor.call(capture, text)
        try:
            result = await runtime.execute({"code": code, "executionId": 1})
            assert not result.get("isError"), result
            return "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        finally:
            await runtime.close()
            for setter in (
                set_action_handler,
                set_diagnostic_handler,
                set_execution_guard,
                set_observation_handler,
                set_preview_handler,
                set_text_page_handler,
                set_session_observation_handler,
            ):
                setter(None)
            # Runtime turns on the process-wide MCP delivery check. Later SDK
            # tests click a retained image that this host never delivered.
            image_delivery._delivery_required = previous_delivery

    delivered = asyncio.run(run())
    assert image_delivery.image_delivery_required() is previous_delivery
    return delivered


def test_printed_line_still_shortens_the_observation_it_came_from():
    delivered = _deliver(f"capture({LATER!r})\nprint({SHARED!r})")
    assert SHARED in delivered
    assert "unique later capture content" not in delivered
    assert "Delivered view: the script printed the requested lines." in delivered


def test_printed_line_does_not_drop_a_later_observation():
    delivered = _deliver(f"capture({FIRST!r})\nprint({SHARED!r})\ncapture({LATER!r})")
    assert "unique later capture content" in delivered
    assert delivered.count("Delivered view: the script printed the requested lines.") == 1
