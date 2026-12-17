# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The receipt says dispatched; only the pixels say whether anything moved.

driver_ops (12-09) spent 2403s on one window: 87 turns of click-then-screenshot,
37 of them scrolling, none of them reading the tree, and the stored account,
profile, document and payout fields all still wrong at the end. Every click
reported ``dispatched``. The run had no way to hear that the window never moved.
"""

import asyncio
from unittest.mock import AsyncMock

import pytest
from mcp.types import CallToolResult, ImageContent

from computer_use_agent import AgentConfig, ComputerUseToolkit
from computer_use_agent.rails import _STILL_MARKER, ComputerUseRail


def _rail():
    rail = ComputerUseRail.__new__(ComputerUseRail)
    rail._frame_digests = {}
    rail._still_streak = {}
    return rail


def _frame(url, *, dispatched=True, scope="window:2", after_action=1):
    path = f"Image 1\nCaptured after Action #{after_action}." if after_action else "Image 1"
    return {
        "multimodal": [{
            "observation_scope": scope,
            "data_url": url,
            "source_path": path,
            "captured_after_action": after_action,
        }],
        "execution_progress": {"receipts": [{"status": "dispatched" if dispatched else "none"}]},
    }


def test_unchanged_frame_after_a_click_is_reported():
    rail = _rail()
    assert rail._frame_advisory(_frame("AAAA")) is None      # first frame: nothing to compare
    assert rail._frame_advisory(_frame("AAAA")) == _STILL_MARKER


@pytest.mark.parametrize("bound", [True, False])
def test_only_a_bound_image_can_report_an_unchanged_frame_even_with_action_text_in_ocr(tmp_path, bound):
    image = {"observationScope": "window:2", "caption": 'Visual text:\n\t"Captured after Action #1." (1, 2, 3, 4)'}
    if bound:
        image["capturedAfterAction"] = 1
    progress = {"executionId": 1, "receipts": [{"status": "dispatched"}]}
    result = CallToolResult(
        content=[ImageContent(type="image", data="AAAA", mimeType="image/png", _meta={"computer-use": image})],
        _meta={"computer-use": {"progress": progress}},
    )

    async def receive():
        async with ComputerUseToolkit(AgentConfig(workspace=str(tmp_path))) as toolkit:
            toolkit.connection.call = AsyncMock(return_value=result)
            return await toolkit.call("computer_use", {"code": "inspect"})

    data = asyncio.run(receive()).data
    rail = _rail()
    assert rail._frame_advisory(data) is None
    assert rail._frame_advisory(data) == (_STILL_MARKER if bound else None)


def test_a_frame_that_moved_says_nothing():
    rail = _rail()
    rail._frame_advisory(_frame("AAAA"))
    assert rail._frame_advisory(_frame("BBBB")) is None


def test_a_read_without_an_action_is_not_a_still_frame():
    rail = _rail()
    rail._frame_advisory(_frame("AAAA"))
    assert rail._frame_advisory(_frame("AAAA", dispatched=False)) is None


def test_the_streak_is_not_reported_on_every_turn():
    rail = _rail()
    rail._frame_advisory(_frame("AAAA"))
    told = [rail._frame_advisory(_frame("AAAA")) for _ in range(7)]
    assert told.count(_STILL_MARKER) == 2       # the 1st and the 4th of the streak
    assert told[0] == _STILL_MARKER
    assert told[1] is None and told[2] is None


def test_moving_the_window_starts_the_count_again():
    rail = _rail()
    rail._frame_advisory(_frame("AAAA"))
    assert rail._frame_advisory(_frame("AAAA")) == _STILL_MARKER
    assert rail._frame_advisory(_frame("BBBB")) is None
    assert rail._frame_advisory(_frame("BBBB")) == _STILL_MARKER


@pytest.mark.parametrize("scope", ["window:2", "window:9"])
def test_each_window_is_judged_on_its_own_frame(scope):
    rail = _rail()
    rail._frame_advisory(_frame("AAAA", scope=scope))
    assert rail._frame_advisory(_frame("BBBB", scope=scope)) is None


def test_a_result_without_images_is_ignored():
    rail = _rail()
    assert rail._frame_advisory({"multimodal": []}) is None
    assert rail._frame_advisory({}) is None


def test_an_unrelated_still_window_does_not_contradict_a_verified_change():
    rail = _rail()
    first = {
        "multimodal": [
            {
                "observation_scope": "window:A",
                "data_url": "AAAA",
                "source_path": "Image 1",
            },
            {
                "observation_scope": "window:B",
                "data_url": "BBBB",
                "source_path": "Image 2\nCaptured after Action #1.",
                "captured_after_action": 1,
            },
        ],
        "execution_progress": {"receipts": [{"status": "verified"}]},
    }
    second = {
        "multimodal": [
            {
                "observation_scope": "window:A",
                "data_url": "AAAA",
                "source_path": "Image 1",
            },
            {
                "observation_scope": "window:B",
                "data_url": "CCCC",
                "source_path": "Image 2\nCaptured after Action #1.",
                "captured_after_action": 1,
            },
        ],
        "execution_progress": {"receipts": [{"status": "verified"}]},
    }
    assert rail._frame_advisory(first) is None
    assert rail._frame_advisory(second) is None


@pytest.mark.parametrize("number, expected", [(10, _STILL_MARKER), (1, None)])
def test_only_the_original_action_number_matches_a_bounded_receipt_tail(number, expected):
    rail = _rail()
    rail._frame_advisory(_frame("AAAA"))
    data = _frame("AAAA", after_action=number)
    data["execution_progress"] = {
        "receiptCount": 10,
        "receipts": [{"number": n, "status": "dispatched"} for n in range(3, 11)],
    }
    assert rail._frame_advisory(data) == expected


def test_number_outside_progress_tail_can_use_the_complete_result():
    rail = _rail()
    rail._frame_advisory(_frame("AAAA"))
    data = _frame("AAAA", after_action=2)
    data["execution_progress"] = {
        "receiptCount": 10,
        "receipts": [{"number": n, "status": "none"} for n in range(3, 11)],
    }
    full = [{"status": "none"} for _ in range(10)]
    full[1] = {"status": "dispatched"}
    data["mcp_result"] = {"_meta": {"computer-use": {"receipts": full}}}
    assert rail._frame_advisory(data) == _STILL_MARKER


def test_unchanged_frame_after_esc_does_not_suggest_more_operations():
    rail = _rail()
    rail._frame_advisory(_frame("AAAA"))
    data = _frame("AAAA")
    data["execution_progress"]["stopReason"] = "user_stopped"
    assert rail._frame_advisory(data) is None
