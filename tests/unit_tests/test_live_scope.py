# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import asyncio
import json

import pytest

from computer_use_agent.live.scope import WindowActions, catalogue


def test_visible_image_label_and_ambiguous_buttons():
    controls, summary = catalogue(
        {
            "content": [
                {
                    "type": "text",
                    "text": '10 image (collapsed) Description: 图形标题, Value: "", Actions: "AXShowMenu"\n'
                    '11 button (collapsed) 复制, Actions: "AXShowMenu" | 12 button (collapsed) 复制, Actions: "AXShowMenu"\n'
                    '13 [x] toggle button (collapsed) 艺术, Minimum: 0, Maximum: 0, Actions: "AXShowMenu"',
                }
            ]
        }
    )
    assert "图形标题" in summary
    assert controls == {"艺术": (13, True)}
    assert json.loads(summary)["已选"] == ["艺术"]


def test_batch_validation_before_dispatch():
    actions = WindowActions(None)
    actions.controls = {"确认": (3, False)}
    for invalid in [["确认", "确认"], ["确认", "未知"], ["');print(1)"], "确认", [1]]:
        with pytest.raises(ValueError):
            asyncio.run(actions.script(invalid))
    assert not actions.sent
    assert ".element(3," in asyncio.run(actions.script(["确认"]))


def test_rebuilt_button_after_toggle_is_resolved_again_by_its_observed_name():
    actions = WindowActions(None)
    actions.controls, _ = catalogue(
        {
            "content": [
                {
                    "type": "text",
                    "text": '13 [ ] toggle button (collapsed) 降序, Minimum: 0\n15 button (collapsed) 打开, Value: ""',
                }
            ]
        }
    )
    script = asyncio.run(actions.script(["降序", "打开"]))
    assert ".element(13," in script
    assert script.index(".element(13,") < script.index("_view.read(") < script.index(".element('打开', window=_ref)")
    assert "element(15," not in script


def test_failed_last_click_releases_only_undispatched_targets():
    actions = WindowActions(None)
    actions.controls = {"筛选": (3, False), "查看": (5, None)}
    asyncio.run(actions.script(["筛选", "查看"]))
    actions.reconcile(
        ["筛选", "查看"],
        {
            "isError": True,
            "content": [{"type": "text", "text": "Effect: none"}],
            "_meta": {"computer-use": {"receipts": [{"intent": "click", "status": "dispatched"}]}},
        },
    )
    assert actions.sent == {"筛选"}
    with pytest.raises(ValueError):
        asyncio.run(actions.script(["筛选"]))


def test_last_full_tree_supersedes_earlier_batch_reads():
    controls, summary = catalogue(
        {
            "content": [
                {"type": "text", "text": f'Tree: full\n1 button (collapsed) {name}, Value: ""'}
                for name in ["预览", "退出"]
            ]
        }
    )
    assert list(controls) == ["退出"] and "预览" not in summary
