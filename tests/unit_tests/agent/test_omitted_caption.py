# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import pytest
from openjiuwen.core.foundation.llm.schema.message import ToolMessage, UserMessage

from computer_use_agent.history import compact_screenshots, remember_observations


def _capture(label, url):
    return UserMessage(content=[{"type": "text", "text": label}, {"type": "image_url", "image_url": {"url": url}}])


@pytest.mark.parametrize("case", ["duplicate", "unique", "element_tree", "stale", "untracked"])
def test_omitted_caption_requires_a_stable_copy_in_the_tool_reply(case):
    caption = "Image 1.1\nImage: window 640x480 px\ncoordinate help"
    label = f"Image loaded from mcp: {caption}"
    latest = label.replace("1.1", "2.1")
    body = {"unique": "Image 1.1", "element_tree": f"Element 2:\nTree: full\n{caption}"}.get(case, caption)
    reply = ToolMessage(content=body, tool_call_id="old")
    if case != "untracked":
        remember_observations(reply, {"content": [{"type": "text", "text": body}]})
    if case == "stale":
        reply.content += " changed"
    messages = [
        reply,
        _capture(label, "old"),
        ToolMessage(content="new capture", tool_call_id="new"),
        _capture(latest, "new"),
    ]
    scopes = {label: ("window", "old"), latest: ("window", "new")}
    retained, changed = compact_screenshots(messages, scopes)

    assert changed and retained == {latest: scopes[latest]}
    assert messages[1].content[0]["text"] == ("Image loaded from mcp: Image 1.1" if case == "duplicate" else label)
    assert messages[1].content[1]["type"] == "text"
    assert messages[3].content == _capture(latest, "new").content
