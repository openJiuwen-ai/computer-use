# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the reference client's real retained history, including a lost base."""

import asyncio
import json

import pytest
from manual.observation_replay import replay

from regression.accessibility.test_contextual_actions import split_link, wrapped_button
from regression.accessibility.test_contextual_headers import sorted_records
from regression.accessibility.test_contextual_path_prefixes import PREFIX, path_rows


@pytest.mark.parametrize("budget", [100, 150_000])
@pytest.mark.parametrize("case", ["path", "column", "badge", "button"])
def test_delivered_changes_are_locally_decipherable_even_after_losing_the_base(native_read, tmp_path, budget, case):
    if case == "path":
        original = path_rows()
        update = path_rows(label="Diagram")
        markers = [PREFIX, 'Path suffix: "Diagram"', "row Diagram", "Actions: AXShowMenu"]
    elif case == "column":
        original = sorted_records()
        update = sorted_records(amount="380")
        markers = ["大小 [sort button ", "大小:", '"380"', "text field Value: Juniper"]
    elif case == "badge":
        original = split_link()
        update = split_link(title="Reports 43", count="43")
        markers = ["link Reports 43", 'Actions: AXShowMenu (also on text 2 "Reports" and 3 "43")']
    else:
        original = wrapped_button()
        update = wrapped_button(face="Next")
        markers = ["button Open", "Value: Next", "Actions: AXPress, AXShowMenu"]
    frames = []
    for i, raw in enumerate((original, update, update)):
        file = tmp_path / f"{i}.json"
        file.write_text(json.dumps(raw))
        frames.append(file)
    rows = asyncio.run(replay(frames, history_budget=budget, detail_digests=True))
    first, edit, unchanged = rows
    assert [row["context"][0]["mode"] for row in rows] == ["full", "diff", "unchanged"]
    assert [row["context"][0]["requires"] for row in rows] == [[], [[0, 0]], [[1, 0]]]
    assert all(marker in edit["client"] for marker in markers)
    assert "Presentation fallback" not in edit["client"] and "Tree: unchanged" in unchanged["client"]
    if budget == 100:
        assert first["client"] not in edit["retained"]
        assert all("full=True" in row["client"] for row in rows[1:])
    else:
        assert unchanged["retained"] == [r["client"] for r in rows]
        assert all("full=True" not in row["client"] for row in rows)
