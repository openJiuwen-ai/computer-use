# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""After a tree names the controls, later confirmation should not repeat the whole tree."""

from computer_use_mcp.instructions import DESCRIPTION


def test_mcp_instructions_reuse_a_named_tree_until_navigation():
    assert "After a tree has named the controls" in DESCRIPTION
    assert "Read the full window tree again after navigation." in DESCRIPTION
