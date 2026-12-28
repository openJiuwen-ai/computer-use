# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The ordinary agent labels only SDK-published references in the delivered view."""

from dataclasses import replace
from types import SimpleNamespace

from computer_use.identity import FrozenRecord
from computer_use.interaction.read.presentation.content import DisplayText, template
from computer_use.interaction.read.presentation.document import DisplayDocument, DisplayTree
from computer_use.interaction.read.presentation.headers import (
    InterfaceHeader,
    MemberHeading,
    interface_header,
    member_heading,
)
from computer_use.session.observation import CapturedTextDocument, bind_observation_presentation, lazy_observation

from computer_use_agent.ordinary_stream import _display


def _blocks(result):
    blocks = []
    _display(blocks, result)
    return blocks


def test_app_labels_use_published_ids_and_preserve_names_and_window_summaries():
    row = "'日历 app=5' (running) · 1 window 'window=4'"
    app = FrozenRecord({"id": 5, "display_name": "日历 app=5"}, display=f"app=5 {row}")
    other = FrozenRecord({"id": 0, "display_name": "备忘录"}, display="app=0 '备忘录'")
    header, first, second = _blocks([app, other])[0]["text"].splitlines()
    assert "应用列表" in header and "open" in header and "read" in header
    assert "裸编号仅用于" in header
    assert first == f"@5 {row}"
    assert second == "@0 '备忘录'"
    assert str(app) == f"app=5 {row}"


def test_window_catalogue_preserves_owner_title_foreground_state_and_partial_read():
    row = "'app=5 window=4 147 步进器' (foreground app)"
    window = FrozenRecord({"app_id": 5, "window_ref": 4}, display=f"app=5 window=4 {row}")
    catalogue = FrozenRecord({"windows": (window,), "stop_reasons": ("部分窗口不可用",)})
    header, item, warning = _blocks(catalogue)[0]["text"].splitlines()
    assert "窗口列表" in header and "open" in header and "read" in header
    assert "裸编号仅用于" in header
    assert item.startswith("@w4 ") and "@5" in item and item.endswith(row)
    assert warning == "部分窗口不可用"
    assert str(window) == f"app=5 window=4 {row}"


def test_controls_label_only_the_delivered_tree_and_keep_its_text_and_png_paired():
    body = '147 步进器 "147 步进器" 值=147\n2026 年\nwindow=4'
    tree = DisplayTree(SimpleNamespace(refs=("147",)))
    observation = lazy_observation(CapturedTextDocument("源文档"), b"source")
    bind_observation_presentation(observation, SimpleNamespace(parts=(tree,), text=body), b"png")
    label, image = _blocks(observation)
    header, delivered = label["text"].split("\n", 1)
    assert header == "控件树（裸编号优先指控件，也可写 [编号]）"
    assert delivered == body == observation.text
    assert image == {"type": "image_url", "image_url": {"url": "data:image/png;base64,cG5n"}}
    assert tree.prepared.refs == ("147",)


def test_mixed_tree_pairs_projected_window_titles_with_real_commands_despite_number_collisions():
    current = MemberHeading(0, "计划", "a", True, True, True, None, "none", False, True, True)
    other = MemberHeading(7, "记录", "b", False, False, False, 42, "known", False, True, False)
    blank = replace(other, ref=15, native_window="c", title="")
    menu = replace(other, ref=20, content_kind="menu")
    popup = replace(other, ref=21, content_kind="popup")
    unknown = replace(other, ref=22, content_kind="unknown")
    hosted = replace(other, ref=23, content_host=7)
    members = (other, blank, current, menu, popup, unknown, hosted)
    header = InterfaceHeader("编辑器", "application", None, 0, 0, "member", members, (), {}, 0)
    tree = DisplayTree(SimpleNamespace(refs=("0", "7", "41")))
    parts = (DisplayText("interface_header", (header,)), DisplayText("member_heading", (current,)), tree)
    body = (
        interface_header(header)
        + "\n"
        + member_heading(current)
        + "\n0 window 计划\n7 button 新建\n41 Value: window=44"
    )
    original = replace(header, application_ref=99, windows=(current, replace(other, ref=83, title="旧标题")))
    source = lazy_observation(DisplayDocument((DisplayText("interface_header", (original,)), tree)))
    bind_observation_presentation(source, SimpleNamespace(parts=parts, text=body), b"png")
    label, image = _blocks(source)
    guide = label["text"].removesuffix(body)
    assert all(item in guide for item in ("应用 @0", '@w0 "计划"', '@w7 "记录"', '@w15 ""'))
    assert all(item in guide for item in ("切换 open@w7", "查看 read@w7", "read@w0|read@w7"))
    assert all(f"@w{ref}" not in guide for ref in (20, 21, 22, 23, 41, 42, 44, 83))
    assert "@99" not in guide and "旧标题" not in guide
    assert label["text"].endswith(body)
    assert image == {"type": "image_url", "image_url": {"url": "data:image/png;base64,cG5n"}}


def test_mixed_tree_guides_explicit_window_access_even_outside_the_read_scope():
    current = MemberHeading(3, "文档", "a", True, True, True, None, "none", False, True, True)
    other = MemberHeading(7, "文档", "b", False, False, False, None, "none", False, False, False)
    header = InterfaceHeader("编辑器", "window", 3, 3, 3, "member", (current, other), (), {}, 0)
    for ref in ("7", "25"):
        parts = (DisplayText("interface_header", (header,)), DisplayTree(SimpleNamespace(refs=(ref,))))
        body = interface_header(header) + f"\n{ref} button 新建"
        view = lazy_observation(SimpleNamespace(parts=parts, text=body))
        (label,) = _blocks(view)
        guide = label["text"].removesuffix(body)
        assert '@w3 "文档"' in guide and '@w7 "文档"' in guide
        assert "open@w7" in guide and "read@w3|read@w7" in guide
        assert label["text"].endswith(body)


def test_mixed_tree_does_not_advertise_strict_or_unpublished_sources():
    current = MemberHeading(1, "可见", "a", True, True, True, None, "none", False, True, True)
    other = MemberHeading(2, "不可用", "b", False, False, False, None, "none", False, True, False)
    tree = DisplayTree(SimpleNamespace(refs=("1",)))
    header = InterfaceHeader("编辑器", "window", 1, 1, 1, "member", (current, other), (), {}, 0)
    for excluded in (
        replace(header, directory={"strictWindow": True}),
        replace(header, windows=(current, replace(other, in_scope=False, expanded=True))),
        replace(header, windows=(current, replace(other, expanded=True))),
        replace(header, windows=(current, other, replace(other, native_window="dup"))),
    ):
        parts = (DisplayText("interface_header", (excluded,)), tree)
        body = interface_header(excluded) + "\n1 button 打开"
        (label,) = _blocks(lazy_observation(SimpleNamespace(parts=parts, text=body)))
        assert "@w" not in label["text"].removesuffix(body)


def test_desktop_distinguishes_application_and_window_references():
    window = {
        "app": "日历",
        "selector": "calendar",
        "title": "window=8",
        "rect": {"x": 3, "y": 0, "width": 100, "height": 100},
    }
    desktop = {"frontmost": None, "windows": [window], "omittedWindows": 0, "displays": []}
    document = DisplayDocument((DisplayText("desktop", (desktop, {"calendar": 5}, {"0": 7})),))
    observation = lazy_observation(document)
    header, delivered = _blocks(observation)[0]["text"].split("\n", 1)
    assert "桌面" in header and "@w编号" in header and "@编号" in header
    assert "open 编号" in header and "read 编号" in header and "窗口" in header
    assert '"window=8"' in delivered and "window=7" in delivered and "computer.app(5)" in delivered
    assert delivered == observation.text


def test_desktop_window_guidance_requires_published_window_references():
    foreground = {"name": "window=7", "selector": "calendar"}
    desktop = {"frontmost": foreground, "windows": [], "omittedWindows": 0, "displays": []}
    observation = lazy_observation(DisplayDocument((DisplayText("desktop", (desktop, {"calendar": 5}, {})),)))
    header, delivered = _blocks(observation)[0]["text"].split("\n", 1)
    assert "@编号" in header and "@w编号" not in header and "open 编号" not in header
    assert delivered == observation.text


def test_desktop_overview_can_direct_the_model_to_the_front_app_without_guessing_from_window_titles():
    foreground = {"name": "Window 7", "selector": "calendar"}
    desktop = {"frontmost": foreground, "windows": [], "omittedWindows": 0, "displays": []}
    for apps, action in [({"calendar": 0}, "open@0"), ({"other": 7}, None)]:
        document = DisplayDocument((DisplayText("desktop", (desktop, apps, {})),))
        observation = lazy_observation(document)
        header, delivered = _blocks(observation)[0]["text"].split("\n", 1)
        assert delivered == observation.text
        assert "open@7" not in header
        if action:
            assert action in header and "控件" in header


def test_tree_only_desktop_uses_application_numbers_but_preserves_the_entire_sdk_directory():
    app = template("{0} {1!r} ({2}); computer.app({0})", 5, "日历 window=5", "running")
    directory = DisplayDocument.join(["Desktop application directory (not a recursive system tree):", app])
    observation = lazy_observation(directory)
    header, delivered = _blocks(observation)[0]["text"].split("\n", 1)
    assert "应用" in header and "open 编号" in header and "read 编号" in header and "@编号" in header
    assert delivered == observation.text
    assert "5 '日历 window=5' (running); computer.app(5)" in delivered


def test_other_templates_and_embedded_desktops_are_not_numbered_as_desktop_catalogues():
    note = template("Launch: {0}", "5 '日历' (running); computer.app(5)")
    desktop = {"frontmost": None, "windows": [], "omittedWindows": 0, "displays": []}
    document = DisplayDocument.join([note, DisplayText("desktop", (desktop,))])
    observation = lazy_observation(document)
    assert _blocks(observation) == [{"type": "text", "text": document.text}]


def test_other_values_and_unstructured_screenshots_are_unchanged():
    text = "app=5 window=4 147 步进器"
    assert _blocks(text) == [{"type": "text", "text": text}]
    assert _blocks(SimpleNamespace(text=text, screenshot=b"png")) == [
        {"type": "text", "text": text},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64,cG5n"}},
    ]
    empty = FrozenRecord({"windows": (), "stop_reasons": ()}, display="No visible windows observed for 'App'.")
    assert _blocks(empty) == [{"type": "text", "text": str(empty)}]


def test_unrelated_window_metadata_without_published_refs_does_not_become_a_catalogue():
    metadata = FrozenRecord({"windows": ("window=5",), "stop_reasons": ()}, display="window=5")
    assert _blocks(metadata) == [{"type": "text", "text": "window=5"}]


def test_temporary_notice_is_paired_with_the_latest_observation_without_replacing_its_coordinates(monkeypatch):
    from computer_use_agent import ordinary_stream
    from computer_use_agent.ordinary_feedback import latest_view

    monkeypatch.setattr(ordinary_stream, "notice_image", lambda _: b"notice")
    blocks = _blocks(SimpleNamespace(text="表单", screenshot=b"main"))
    view = latest_view([{"type": "text", "text": "旧观察"}, *blocks])
    assert len(view) == 3
    assert "表单" in view[0]["text"] and "坐标" in view[0]["text"]
    assert view[1]["image_url"]["url"].endswith("bm90aWNl")
    assert view[2]["image_url"]["url"].endswith("bWFpbg==")
