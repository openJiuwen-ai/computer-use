# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A diff stays interpretable when the model's tool history gets smaller."""

import hashlib
import json

import pytest
from openjiuwen.core.foundation.llm import ToolMessage

from computer_use_agent.history import (
    compact_observations,
    compact_superseded_observations,
    remember_observations,
    trim_tool_text,
)


def frame(text, identity, *requires, mode="full", before="", after="", stale=False, stopped=False):
    digest = hashlib.sha256(text.encode()).hexdigest()
    blocks = [part for part in (before, text, after) if part]
    mark = {"index": int(bool(before)), "sha256": digest}
    metadata = {
        "observationBlocks": [mark],
        "observationContext": [{**mark, "id": identity, "mode": mode, "requires": list(requires)}],
    }
    if stale:
        metadata["observationContext"][0]["sha256"] = "stale"
    payload = {"content": [{"type": "text", "text": part} for part in blocks], "_meta": {"computer-use": metadata}}
    message = ToolMessage(content="\n\n".join(blocks), tool_call_id=identity)
    remember_observations(message, payload, stopped=stopped)
    return message


def large(title):
    return f'Window 3, App: "Demo".\nTree: full\n{title}\n' + "cell 56\n" * 200


@pytest.mark.parametrize("mode", ["diff", "unchanged"])
def test_current_delivery_retains_exact_prior_block_ahead_of_an_unrelated_newer_window(mode):
    older, newer = large("Table 1"), large("Table 2")
    messages = [
        frame(older, "a"),
        frame(newer, "b", before="Action [dispatched]", after="Effect possible"),
        frame(f"Tree: {mode}", "c", "a", mode=mode),
    ]
    latest = messages[-1].content
    assert trim_tool_text(messages, budget=2050, head=80)
    assert messages[0].content == older
    assert newer not in messages[1].content and "cell 56" not in messages[1].content
    assert "Action [dispatched]" in messages[1].content and "Effect possible" in messages[1].content
    assert messages[2].content == latest
    assert not trim_tool_text(messages, budget=2050, head=80)


def test_unchanged_after_an_exception_depends_on_the_exception_and_its_earlier_header():
    table = large("Header X")
    change = "Tree: diff\n~ 56 Value: exception\n" + "Delta\n" * 150
    messages = [
        frame(table, "a"), frame(change, "b", "a", mode="diff"), frame(large("Other"), "c"),
        frame("Tree: unchanged", "d", "b", mode="unchanged"),
    ]
    assert trim_tool_text(messages, budget=2990, head=50)
    assert [m.content for m in messages[:2]] == [table, change]
    assert "Other" not in messages[2].content
    assert sum(len(m.content) for m in messages) <= 2990


def test_oversize_predecessor_is_omitted_as_a_record_and_its_gap_is_explicit_once():
    # Full views can start directly with a row, without a Tree heading.
    original = "Table [cell 56] owns value " + "x" * 3000
    messages = [frame(original, "a", before="Action [sent]"), frame("Tree: unchanged", "b", "a", mode="unchanged")]
    assert trim_tool_text(messages, budget=430, head=73)
    assert "Action [sent]" in messages[0].content and "cell 56" not in messages[0].content
    assert "full=True" in messages[1].content and "Tree: unchanged" in messages[1].content
    assert not trim_tool_text(messages, budget=430, head=73)
    assert messages[1].content.count("full=True") == 1


def test_context_without_verified_digest_does_not_expand_the_set_of_trimmable_blocks():
    body = "Printed data, no heading\n" + "x" * 2700
    messages = [frame(body, "a", stale=True), frame("Tree: unchanged", "b", "a", mode="unchanged", stale=True)]
    assert not trim_tool_text(messages, budget=100)
    assert messages[0].content == body


def test_superseded_producer_tree_is_summarized_after_a_newer_full_capture():
    """Live reads carry observationContext, which used to keep every old Chrome tree."""
    old = large("Search results")
    new = large("Product details")
    messages = [frame(old, "a"), frame(new, "b")]
    assert compact_superseded_observations(messages)
    assert "An earlier observation of this window is omitted" in messages[0].content
    assert len(messages[0].content) < len(old)
    assert messages[1].content == new


def visual_tree(title, window=0):
    legend = (
        f"Visual elements (window={window}, source=windowsOCR, marked on the image):\n"
        f"v1 {title!r}\n"
    )
    tree = f'Window {window}: "{title}", App: "Code".\nTree: full\n{title}\n' + "cell 56\n" * 200
    return legend + tree


def test_visual_legend_before_the_tree_still_supersedes_the_same_window():
    """OCR legends used to hide the window header, so old VS Code trees stayed whole."""
    old = visual_tree("Untitled-1")
    new = visual_tree("async cua test")
    plain = 'Window 0: "async cua test", App: "Code".\nTree: full\nSaved\n' + "cell 56\n" * 200
    messages = [frame(old, "a"), frame(new, "b"), frame(plain, "c")]
    assert compact_superseded_observations(messages)
    assert "An earlier observation of this window is omitted" in messages[0].content
    assert "An earlier observation of this window is omitted" in messages[1].content
    assert messages[2].content == plain
    assert len(messages[0].content) < len(old)


def test_producer_baseline_stays_while_a_later_diff_still_requires_it():
    baseline = large("Search results")
    change = 'Window 3, App: "Demo".\nTree: diff\n~ 56 Value: updated\n' + "Delta\n" * 80
    messages = [frame(baseline, "a"), frame(change, "b", "a", mode="diff")]
    assert not compact_superseded_observations(messages)
    assert messages[0].content == baseline
    assert messages[1].content == change


def test_identical_looking_trees_with_different_bindings_cannot_replace_a_dependency():
    body = large("Same titles")
    messages = [frame(body, "a"), frame(body, "b"), frame("Tree: unchanged", "c", "a", mode="unchanged")]
    compact_observations(messages)
    assert messages[0].content == body


def test_context_after_external_eviction_and_stop_does_not_treat_unavailable_parent_as_complete():
    messages = [frame("Tree: unchanged", "only", "evicted", mode="unchanged")]
    assert trim_tool_text(messages)
    assert "full=True" in messages[-1].content
    assert not trim_tool_text(messages)
    stopped = [frame("Tree: unchanged", "only", "evicted", mode="unchanged", stopped=True)]
    trim_tool_text(stopped)
    assert "full=True" not in stopped[-1].content


def test_a_later_receipt_preserves_the_latest_observations_own_predecessor():
    target = large("Table 1")
    messages = [
        frame(target, "a"),
        frame(large("Table 2"), "b"),
        frame("Tree: unchanged", "c", "a", mode="unchanged"),
        ToolMessage(content="Action [sent]", tool_call_id="d"),
    ]
    assert trim_tool_text(messages, budget=2050, head=80)
    assert messages[0].content == target
    assert "Table 2" not in messages[1].content
    assert messages[2].content == "Tree: unchanged"
    assert messages[3].content == "Action [sent]"
    assert not trim_tool_text(messages, budget=2050, head=80)


def test_identical_missing_baseline_repeats_need_one_hint_and_keep_separate_receipts():
    messages = [frame(large("A"), "a")] + [
        frame("Tree: unchanged", str(i), "a", mode="unchanged", before="Sent" if i == 2 else "",
              after="Error" if i == 6 else "") for i in range(10)
    ]
    assert trim_tool_text(messages, budget=360)
    assert sum(len(message.content) for message in messages) <= 360
    assert "Sent" in messages[3].content and "Error" in messages[7].content
    assert sum(message.content.count("full=True") for message in messages) == 1
    assert "full=True" in messages[-1].content
    assert not trim_tool_text(messages, budget=360)
    messages.append(frame("Tree: unchanged", "next", "a", mode="unchanged"))
    assert trim_tool_text(messages, budget=360)
    assert "full=True" in messages[-1].content
    assert sum(message.content.count("full=True") for message in messages) == 1


def test_separate_missing_predecessors_and_distinct_updates_do_not_share_a_hint():
    messages = [
        frame("Tree: unchanged", "a", "p", mode="unchanged"),
        frame("Tree: unchanged", "b", "q", mode="unchanged"),
        frame("Tree: unchanged\nWindow moved", "c", "p", mode="unchanged"),
        frame("Tree: diff\n~ 3 changed", "d", "p", mode="diff"),
    ]
    assert trim_tool_text(messages)
    assert all("full=True" in message.content for message in messages)
    assert "Window moved" in messages[2].content and "3 changed" in messages[3].content


def test_context_survives_json_history_round_trip_and_honors_actual_eviction():
    original = [
        frame("Records " + "x" * 2000, "a", before="Input delivered"),
        frame("Tree: unchanged", "b", "a", mode="unchanged"),
    ]
    messages = [m.model_copy(update={"metadata": json.loads(json.dumps(m.metadata))}) for m in original]
    assert trim_tool_text(messages, budget=400, head=40)
    assert "Input delivered" in messages[0].content and "Records" not in messages[0].content
    assert messages[1].content.count("full=True") == 1
    assert not trim_tool_text(messages, budget=400, head=40)
