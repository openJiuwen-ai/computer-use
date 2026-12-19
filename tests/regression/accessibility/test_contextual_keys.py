# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Use physical key rows without making unchanged neighbouring keys part of an update."""

import json

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.presentation.document import DisplayDocument

from regression.accessibility.test_contextual_members import caption, commands, uia_node
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_read_work import numbered
from regression.test_migrated_read_projection import uia_relation
from regression.test_migrated_read_provider_facts import observation


def pad(*, replacement="5", state=True, offset=0, extra=False, rows=3, cols=3, order=False, rename=None, omit=False):
    raw = observation("windows")
    cells = [str(i + 1) for i in range(rows * cols) if not (omit and i == (rows - 1) * cols)]
    raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["pad"]))
    names = ["key" + i for i in cells]
    box = (10, 20, cols * 62, rows * 44)
    group = uia_node("pad", "Group", "Digits", box, "root", names)
    raw["nodes"].append(commands(group))
    for number, key in zip(cells, names):
        r, c = divmod(int(number) - 1, cols)
        if number in ("4", "5") and order:
            c = 1 - c
        x = 10 + 62 * c
        y = 20 + 44 * r
        title = rename if number == "5" and rename else f"Digit {number}"
        label = f"text{number}"
        btn = uia_node(
            key,
            "Button",
            title,
            (x, y, 60, 42),
            "pad",
            [label],
            IsEnabled=(state if number == "5" else True),
            IsKeyboardFocusable=True,
        )
        hit = number == "5"
        face = caption(
            label,
            replacement if hit else number,
            (x + 16 + (offset if hit else 0), y + 5, 24, 30),
            parent=key,
            actions=["Invoke.Invoke"] if hit and extra else [],
        )
        raw["nodes"].extend([commands(btn, "Invoke.Invoke"), face])
    return raw


def keys(engine, **params):
    data = json.dumps(pad(**params)).encode()
    snap = numbered(
        engine.open_read_frame("json", data, len(data), trace=True).capture(
            "window", ["nativeActionIntents", "nativeElementPointer"]
        )
    )
    prepared = prepare_snapshot(snap, public_api=True, trace=True)
    doc = DisplayDocument.tree(prepared).scoped(("window",))
    assert "Presentation fallback" not in doc.text
    return snap, doc


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        ({"replacement": "⑤"}, '10 button Digit 5 [text 11: "⑤"]'),
        ({"state": False}, '10 button (reported disabled) Digit 5 [text 11: "5"], Click: deferred'),
        ({"rename": "Fifth"}, '10 button Fifth [text 11: "5"]'),
    ],
)
def test_a_single_changed_key_remains_local_in_both_grid_and_strip(native_read, options, expected):
    for size in [{"rows": 3, "cols": 3}, {"rows": 2, "cols": 3}]:
        before = keys(native_read, **size)
        after = keys(native_read, **size, **options)
        assert before[0].refs == after[0].refs
        assert before[0].refs["10"] == "key5" and before[0].refs["11"] == "text5"
        assert "Invoke.Invoke" in after[0].numbered.element_details("10", [])
        middle = next(row for row in before[1].text.splitlines() if "Digit 5" in row)
        assert "Digit 4" in middle and "Digit 6" in middle
        assert expected in after[1].text and expected in delta(before, after)
        for text in (delta(before, after), delta(after, before)):
            assert "Digit 4" not in text and "Digit 6" not in text
            assert "Digit 2" not in text and "Digit 7" not in text
        assert delta(after, after) == "Tree: unchanged"


def test_a_distinct_face_has_its_own_readable_reference_without_becoming_a_second_key(native_read):
    before = keys(native_read, rows=3, cols=3)
    snap, doc = before
    assert '10 button Digit 5 [text 11: "5"]' in doc.text
    assert "11 static text" not in doc.text
    assert snap.refs["11"] == "text5"
    assert "Invoke.Invoke" not in snap.numbered.element_details("11", [])
    changed = keys(native_read, replacement='5 | "five"', rows=3, cols=3)
    for text in (changed[1].text, delta(before, changed)):
        assert r'10 button Digit 5 [text 11: "5 | \"five\""]' in text
    assert '10 button Digit 5 [text 11: "5"]' in delta(changed, before)


def test_measured_grid_row_splits_when_the_caption_becomes_a_receiver(native_read):
    before = keys(native_read)
    after = keys(native_read, extra=True)
    assert 'Digit 1 [text 3: "1"] | 4 button' in before[1].text
    assert before[0].refs == after[0].refs
    for text in (after[1].text, delta(before, after)):
        assert "11 static text" in text and "10 button Digit 5" in text
        assert text.count("Invoke.Invoke") >= 2
    assert "Digit 2" not in delta(before, after)


def test_displaced_label_stays_separate_and_reordered_keys_keep_their_ids(native_read):
    before = keys(native_read)
    after = keys(native_read, offset=60)
    assert "11 static text" in after[1].text
    assert "11 static text" in delta(before, after)
    moved = keys(native_read, order=True)
    change = delta(before, moved)
    assert "8 button Digit 4" in change and "10 button Digit 5" in change
    assert before[0].refs == moved[0].refs


def test_incomplete_last_row_names_the_physical_columns_without_a_phantom_key(native_read):
    pair = keys(native_read, rows=4, omit=True)
    assert 'Column 2: 20 button Digit 11 [text 21: "11"] | Column 3: 22 button Digit 12 [text 23: "12"]' in pair[1].text
    assert "Digit 10" not in pair[1].text and "key10" not in pair[0].refs.values()
    assert "Digit 11" not in delta(pair, keys(native_read, rows=4, omit=True, state=False))


@pytest.mark.parametrize("size", [48, 96, 200])
def test_a_wide_run_does_not_rebuild_each_prefix_of_controls(native_read, size):
    snap, doc = keys(native_read, rows=1, cols=size)
    assert doc.text.count("button Digit") == size
    counts = snap.capture.read_work()["roots"]["root"]
    assert counts["layout_inputs"] == 2 * size + 2
    assert counts["source_index_slots"] == counts["source_visits"]
    assert counts["source_index_spill"] == 0
    assert counts["context_parents"] == size + 2
    assert 2 * size <= counts["row_unit_sources"] <= 12 * counts["layout_inputs"]
