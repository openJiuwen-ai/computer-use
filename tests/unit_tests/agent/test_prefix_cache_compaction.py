# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Prefix-preserving rolling compaction: keep large trees immutable below watermark."""

import asyncio
from types import SimpleNamespace

from openjiuwen.core.foundation.llm.schema.message import AssistantMessage, ToolMessage, UserMessage

from computer_use_agent.history import ScopedImage, remember_observations
from computer_use_agent.rails import COMPACT_TOKEN_WATERMARK, ComputerUseRail


def _turn_messages(turn: int, scope: str = "win-1", body_lines: int = 80):
    tree = (
        f'Window 1: "Booking.com - Google Chrome", App: "chrome".\n'
        f"Tree: full\n"
        f"1 搜索框 turn-{turn}\n" + f"row-{turn}\n" * body_lines
    )
    tool = ToolMessage(content=tree, tool_call_id=f"call-{turn}")
    remember_observations(tool, {"content": [{"type": "text", "text": tree}]})
    label = f"Image loaded from mcp: Image 1.{turn}"
    url = f"data:image/png;base64,img-{turn}"
    image_user = UserMessage(
        content=[
            {"type": "text", "text": label},
            {"type": "image_url", "image_url": {"url": url}},
        ]
    )
    assistant = AssistantMessage(
        content="",
        tool_calls=[{"id": f"call-{turn}", "type": "function", "name": "computer_use", "arguments": "{}"}],
    )
    return assistant, tool, image_user, label, ScopedImage(scope, url), tree


def test_below_watermark_preserves_historical_trees_while_deduplicating_wire_screenshots():
    rail = ComputerUseRail(SimpleNamespace())
    messages = [UserMessage(content="去 booking 搜冰岛酒店")]
    context = SimpleNamespace(
        get_messages=lambda: messages,
        set_messages=lambda updated: messages.__setitem__(slice(None), updated),
    )

    trees = []
    for turn in range(1, 5):
        assistant, tool, image_user, label, scoped, tree = _turn_messages(turn)
        trees.append(tree)
        messages.extend([assistant, tool, image_user])
        rail._image_scopes[label] = scoped
        asyncio.run(rail.before_model_call(SimpleNamespace(context=context)))

    # Below COMPACT_TOKEN_WATERMARK, multi-thousand-token UI trees stay
    # byte-identical so prefix KV caches hit across turns, while multi-MB
    # same-window PNG payloads keep only the latest capture on the wire.
    tool_contents = [m.content for m in messages if getattr(m, "role", "") == "tool"]
    assert tool_contents == trees
    image_blocks = [
        block
        for m in messages
        for block in (m.content if isinstance(m.content, list) else ())
        if isinstance(block, dict) and block.get("type") == "image_url"
    ]
    assert len(image_blocks) == 1
    assert image_blocks[0]["image_url"]["url"].endswith("img-4")


def test_crossing_token_watermark_triggers_batch_tree_compaction():
    rail = ComputerUseRail(SimpleNamespace())
    messages = [UserMessage(content="读取大树")]
    context = SimpleNamespace(
        get_messages=lambda: messages,
        set_messages=lambda updated: messages.__setitem__(slice(None), updated),
    )

    huge_lines = int((COMPACT_TOKEN_WATERMARK * 3.5) // 20)
    for turn in (1, 2):
        tree = (
            f'Window 1: "Large App", App: "chrome".\nTree: full\n'
            f"1 按钮 turn-{turn}\n" + ("item-entry-0123456789\n" * huge_lines)
        )
        tool = ToolMessage(content=tree, tool_call_id=f"t-{turn}")
        remember_observations(tool, {"content": [{"type": "text", "text": tree}]})
        messages.append(tool)
        asyncio.run(rail.before_model_call(SimpleNamespace(context=context)))

    tool_contents = [m.content for m in messages if getattr(m, "role", "") == "tool"]
    assert "An earlier observation of this window is omitted" in tool_contents[0]
    assert "1 按钮 turn-2" in tool_contents[1]
