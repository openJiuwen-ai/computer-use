# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""SDK readback follows final output positions without disturbing observation identity."""

from computer_use_mcp.output import OutputBuffer


def test_reflow_keeps_distinct_observation_identity_and_exact_readback():
    output = OutputBuffer()
    first, second = ({"type": "text", "text": "相同状态"} for _ in range(2))
    output.append(first)
    output.append_read("fresh")
    output.mark_readback("fresh")
    output.append(second)
    output.mark_readback(second["text"])
    meta = {}
    blocks = output.final_content(metadata=meta)
    assert blocks[0] is first and blocks[2] is second
    assert meta["readback"] == [[1, 0, 5], [2, 0, 4]]


def test_no_room_for_omission_notice_keeps_delivered_tree_only(monkeypatch):
    output = OutputBuffer()
    output.append_read("optional")
    output.mark_readback("optional")
    tree = {"type": "text", "text": "tree"}
    output.append(tree)
    output.mark_readback("tree")
    monkeypatch.setattr(OutputBuffer, "TEXT_LIMIT", 4)
    meta = {}
    blocks = output.final_content(metadata=meta)
    assert len(blocks) == 1 and blocks[0] is tree
    assert meta["readback"] == [[0, 0, 4]]
