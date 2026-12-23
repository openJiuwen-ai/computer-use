# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A layout contribution survives projection even on an observation-only device."""

import pytest

from regression.accessibility.test_mobile_snapshot import SOURCES, mobile, node
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_source_layout import trace_root


def panel(platform, *, y=0, scale=1, offset=10, action=False, selected=False, named=False, partial=False):
    android = platform == "android"
    bounds = "boundsInScreen" if android else "frame"
    title = "text" if android else "label"
    group = {"className": "android.view.ViewGroup"} if android else {"elementType": "other"}
    button = {"className": "android.widget.Button"} if android else {"elementType": "button"}
    text = {"className": "android.widget.TextView"} if android else {"elementType": "staticText"}

    def rect(x, top, width, height):
        return {bounds: {"x": scale * x, "y": scale * top, "width": scale * width, "height": scale * height}}

    press = [{"name": "ACTION_CLICK"}] if android else None
    more = [{"name": "More choices"}] if action else []
    caption = {**text, title: "Archive"}
    if offset is not None:
        caption.update(rect(offset, y + 20, 72, 28))
    if selected:
        caption["isSelected"] = True
    bar = {**group, **rect(0, y, 320, 72)}
    if named:
        bar["contentDescription" if android else "label"] = "Inbox"
    return mobile(
        platform,
        [
            node(platform, "root", {**group, **rect(0, 0, 320, 480)}, edges={"children": ["band"]}, actions=[]),
            node(platform, "band", bar, edges={"children": ["archive", "move"]}, actions=[]),
            node(
                platform,
                "archive",
                {**button, title: "Archive", **rect(4, y + 12, 96, 48)},
                edges={"children": ["caption"]},
                actions=press,
            ),
            node(platform, "caption", caption, edges={"children": []}, actions=more),
            node(
                platform,
                "move",
                {**button, title: "Move", **({} if partial else rect(220, y + 12, 96, 48))},
                edges={"children": []},
                actions=press,
            ),
        ],
    )


def repeated_command(
    platform,
    *,
    title="Language",
    outside="Select language",
    scale=1,
    y=0,
    nested=True,
    outside_text=False,
    displaced=False,
):
    android = platform == "android"
    bounds = "boundsInScreen" if android else "frame"
    name = "text" if android else "label"
    group = {"className": "android.view.ViewGroup"} if android else {"elementType": "other"}
    button = {"className": "android.widget.Button"} if android else {"elementType": "button"}
    text = {"className": "android.widget.TextView"} if android else {"elementType": "staticText"}
    press = [{"name": "ACTION_CLICK"}] if android else None

    def box(x, top, w, h):
        return {bounds: {"x": x * scale, "y": top * scale, "width": w * scale, "height": h * scale}}

    def item(key, props, kids=(), actions=None):
        return node(platform, key, props, edges={"children": list(kids)}, actions=actions)

    nodes = [
        item("root", {**group, **box(0, 0, 400, 500)}, ["bar", "other"], []),
        item("bar", {**group, **box(0, y, 400, 60)}, ["start", "holder" if nested else "target", "end"], []),
        item("start", {**button, name: "Back", **box(3, y + 8, 48, 42)}, actions=press),
        item("end", {**button, name: "Help", **box(353, y + 8, 44, 42)}, actions=press),
        item("target", {**button, name: title, **box(275, y + (90 if displaced else 8), 70, 42)}, actions=press),
        item(
            "other",
            {**(text if outside_text else button), name: outside, **box(62, 212, 125, 34)},
            actions=[] if outside_text else press,
        ),
    ]
    if nested:
        nodes.append(item("holder", {**group, **box(268, y + 6, 82, 47)}, ["target"], []))
    return mobile(platform, nodes)


@pytest.mark.parametrize("platform", SOURCES)
@pytest.mark.parametrize("title,other", [("Language", "Select language"), ("语言", "选择语言"), ("Move", "Move")])
def test_peer_in_another_area_justifies_a_position_beside_the_command(native_read, platform, title, other):
    def capture(**changes):
        return trace_root(native_read, repeated_command(platform, title=title, outside=other, **changes))[:2]

    top, bottom = capture(), capture(y=440)
    assert top[1].text == capture(scale=3)[1].text
    assert top[0].refs == bottom[0].refs
    ref = next(k for k, v in top[0].refs.items() if v == "target")
    for sample, side in [(top, "top right"), (bottom, "bottom right"), (capture(nested=False), "top right")]:
        text = sample[1].text
        line = next(line for line in text.splitlines() if side in line)
        assert title in line and text.count(side) == 1 and other in text
    assert f"{ref} button" in top[1].text and "bottom right" in delta(top, bottom)
    assert "top right" not in capture(displaced=True)[1].text
    assert "top right" not in capture(outside_text=True)[1].text
    absent = trace_root(native_read, repeated_command(platform, title=title, outside="Filter"))[:2]
    assert "top right" not in absent[1].text
    assert "top right" in delta(absent, top)
    assert delta(top, top) == "Tree: unchanged"


@pytest.mark.parametrize("platform", SOURCES)
def test_equal_commands_inside_the_band_need_distinct_places(native_read, platform):
    def capture(title, **changes):
        raw = repeated_command(platform, title=title, outside="Filter", **changes)
        return trace_root(native_read, raw)[:2]

    old, new = capture("Save"), capture("Back")
    assert old[0].refs == new[0].refs
    assert "top left" not in old[1].text and "top right" not in old[1].text
    assert new[1].text == capture("Back", scale=3)[1].text
    refs = {source: ref for ref, source in new[0].refs.items()}
    for text in (new[1].text, delta(old, new)):
        assert f"{refs['start']} button (top left) Back" in text
        assert f"{refs['target']} button (top right) Back" in text
    # Help and its namesake would both be described as top right.
    other = capture("Help")[1].text
    assert other.count("Help") == 2 and "top right" not in other


@pytest.mark.parametrize("platform", SOURCES)
@pytest.mark.parametrize(
    "short,other,expected",
    [
        ("Move", "Remove", False),
        ("Copy", "Copyright", False),
        ("Save", "Save as", True),
        ("New", "New file", True),
        ("保存", "名前を付けて保存", True),
        ("Новый", "Новый файл", True),
        ("فتح", "فتح ملف", True),
        ("PDF", "导出PDF", True),
    ],
)
def test_partial_command_name_requires_a_word_boundary(native_read, platform, short, other, expected):
    raw = repeated_command(platform, title=short, outside=other)
    _, doc, _ = trace_root(native_read, raw)
    assert short in doc.text and other in doc.text
    assert ("top right" in doc.text) == expected


@pytest.mark.parametrize("platform", SOURCES)
@pytest.mark.parametrize("named", [False, True])
def test_command_band_survives_splicing_anonymous_groups(native_read, platform, named):
    def capture(y, **kw):
        return trace_root(native_read, panel(platform, named=named, y=y, **kw))[:2]

    top, middle, bottom = [capture(y) for y in (0, 135, 408)]
    assert top[0].refs == middle[0].refs == bottom[0].refs
    assert top[1].text == capture(0, scale=3)[1].text
    assert "Region [top]" in top[1].text and "Region [bottom]" in bottom[1].text
    assert "Region [" not in middle[1].text and "Region [" not in capture(0, partial=True)[1].text
    assert "Region [bottom]" in delta(top, bottom)
    assert "Region [top]" in delta(middle, top)
    assert delta(top, middle) != "Tree: unchanged"
    assert delta(top, top) == "Tree: unchanged"
    assert "2 button Archive" in top[1].text and "4 button Move" in top[1].text
    assert ("Inbox" in top[1].text) == named
    assert ("ACTION_CLICK" in top[1].text) == (platform == "android")


@pytest.mark.parametrize("platform", SOURCES)
def test_separate_same_name_caption_cannot_be_folded_into_button(native_read, platform):
    inside, outside = [trace_root(native_read, panel(platform, offset=x))[:2] for x in (10, 222)]
    assert inside[1].text.count("Archive") == 1 and "same name on label 3" in inside[1].text
    assert "3 static text" in outside[1].text and "same name on label 3" not in outside[1].text
    assert "3 static text" in delta(inside, outside)
    assert "same name on label 3" in delta(outside, inside)
    assert inside[0].refs == outside[0].refs
    assert "Archive" in outside[0].numbered.element_details("3", [])


@pytest.mark.parametrize("platform", SOURCES)
@pytest.mark.parametrize("offset", [10, 222, None])
def test_a_caption_can_itself_carry_state_or_an_independent_command(native_read, platform, offset):
    for options, expected in [({"action": True}, "More choices"), ({"selected": True}, "selected")]:
        snap, doc, _ = trace_root(native_read, panel(platform, offset=offset, **options))
        assert "2 button Archive" in doc.text
        assert any("3 static text" in line and expected in line for line in doc.text.splitlines())
        assert snap.refs["3"] == "caption"
