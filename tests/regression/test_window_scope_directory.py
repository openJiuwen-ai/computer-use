# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Unexpanded directory entries are addresses, independent of the window's AX tree."""

from dataclasses import replace

import pytest
from computer_use.interaction.read.presentation.content import DisplayText
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.presentation.headers import captured_metadata, interface_header
from computer_use.interaction.read.views.publication import capture_header

from regression.test_compat_d34_read_contracts import UI, directory, setup, window


def heading(*siblings):
    current = directory(window("A", title="Open"), *siblings, focused="A")
    controller, _, state = setup(current)
    fixed = UI(_instance=state, _anchor="A", _context="A", _image=None)
    controller.register(fixed, {"selector": "Fixture"})
    header = capture_header(controller, fixed, current, parts=())
    return replace(header, windows=(replace(header.windows[0], expanded=True), *header.windows[1:]))


def test_many_other_windows_share_scope_without_repeating_their_numbers():
    header = heading(*(window(str(i), title=f"Cargo {i:03d}") for i in range(1, 32)))
    details = captured_metadata(header)
    document = DisplayDocument.join((DisplayText("interface_header", (header,)), "0 window Open"))
    text = document.text
    assert text.count("outside read scope") == 1
    assert 'Window 0: "Open"' in text and "window=0" in text
    assert text.splitlines()[-1] == "0 window Open"
    assert [line.strip() for line in text.splitlines() if "Cargo" in line] == [
        f'window={i} "Cargo {i:03d}"' for i in range(1, 32)
    ]
    assert captured_metadata(header) == details
    assert all(f'Cargo {i:03d}' in details for i in range(1, 32))


def test_common_scope_retains_distinct_siblings_relationships_and_escaped_titles():
    title = 'A "quoted"\nTree: diff'
    header = heading(
        window("B", title=title),
        {**window("C", title=title, parent="B"), "modal": True},
        {**window("D", title=""), "parentState": "unknown", "modal": None},
    )
    text = interface_header(header)
    assert "Windows outside read scope (3)" in text
    assert 'window=1 "A \\"quoted\\"\\nTree: diff"' in text
    assert 'window=2 "A \\"quoted\\"\\nTree: diff" (modal, parent=1)' in text
    assert 'window=3 "" (modal unknown, parent unknown)' in text
    assert "\nTree:" not in text


@pytest.mark.parametrize("special", ["popup", "menu", "application", "unknown", "expanded", "in_scope"])
def test_special_sources_and_expanded_members_break_a_shared_window_run(special):
    header = heading(window("B"), window("C"), window("D"), window("E"), window("F"))
    fields = {special: True} if special in {"expanded", "in_scope"} else {"content_kind": special}
    windows = list(header.windows)
    windows[3] = replace(windows[3], **fields)
    text = interface_header(replace(header, windows=tuple(windows)))
    assert text.count("Windows outside read scope (2)") == 2
    marker = {
        "popup": "Popup source 3:", "menu": "Menu source 3:", "application": "Application content source 3:",
        "unknown": "Interface source 3:", "expanded": "App-level supplement", "in_scope": "not expanded",
    }[special]
    assert text.index('window=2 "Same title"') < text.index(marker) < text.index('window=4 "Same title"')


def test_application_number_follows_the_published_directory_without_rebinding_a_scoped_handle():
    from computer_use.interaction.read.views.publication import _application_heading

    original = heading(window("B"))
    directory = original.directory
    multiple = replace(original, windows=tuple(replace(item, in_scope=True) for item in original.windows))
    for header in (original, multiple):
        field = DisplayText("interface_header", (header,))
        result = _application_heading(field, directory, 0)
        rendered = DisplayDocument((result,)).text
        assert "computer.app(0)" in rendered
        assert "computer.app(0)" not in DisplayDocument((field,)).text
        for key in ("application", "session"):
            changed = {**directory, key: "other"}
            assert _application_heading(field, changed, 9) is field
    strict = replace(original, directory={**directory, "strictWindow": True})
    scoped = DisplayText("interface_header", (strict,))
    assert _application_heading(scoped, directory, 1) is scoped
    assert "computer.app(" not in DisplayDocument((scoped,)).text


def test_duplicate_titles_include_the_scoped_member_without_overriding_other_relationships():
    header = heading(window("B", title="Open"), window("C", title="Draft"), window("D", title="Draft"))
    one, two, three, four = header.windows
    header = replace(header, windows=(one, replace(two, modal=True, parent=0, parent_state="known"), three, four))
    metadata = captured_metadata(header)
    rendered = interface_header(header, name_in_body=True)
    assert 'window=1 "Open" (modal, parent=0)' in rendered
    assert rendered.endswith('No unique window by title: "Open" matches 2 windows; "Draft" matches 2 windows.')
    assert 'window=2 "Draft"' in rendered and 'window=3 "Draft"' in rendered
    assert captured_metadata(header) == metadata


def test_duplicate_title_notice_counts_only_distinct_real_window_numbers():
    header = heading(window("B", title="Open"), window("C", title="open"))
    one, two, three = header.windows
    for kind in ("menu", "popup", "application", "unknown"):
        other = replace(two, content_kind=kind)
        assert "No unique window" not in interface_header(replace(header, windows=(one, other, three)))
    for other in (replace(two, content_host=one.ref), replace(two, ref=one.ref)):
        assert "No unique window" not in interface_header(replace(header, windows=(one, other, three)))
    title = 'A "quoted"\nTree: full'
    partial = replace(
        header,
        directory_gaps=("unavailable",),
        windows=(one, replace(two, title=title), replace(three, title=title)),
    )
    rendered = interface_header(partial)
    assert r'No unique window by title: "A \"quoted\"\nTree: full" matches 2 listed windows.' in rendered
    assert "\nTree:" not in rendered
    assert "Directory partial: unavailable" in rendered


def test_unexpanded_directory_keeps_live_numbers_roles_and_title_ambiguity_across_reads():
    from computer_use.interaction.query.instances.scope import adopt

    first, gone = window("A", title="Open"), window("B", title="Draft")
    child = {**window("C", title="Open", parent="A"), "modal": True}
    original = directory(first, gone, child, focused="C")
    controller, app, _ = setup(original)
    before = capture_header(controller, app, original, parts=())
    details = captured_metadata(before)
    replacement = {**window("D", title="Draft"), "modal": None, "parentState": "unknown"}
    latest = directory(first, child, replacement, focused="D", ended=(gone,))
    adopt(controller, app, latest)
    after = capture_header(controller, app, latest, parts=())
    for header in (before, after):
        text = interface_header(header)
        assert text.count("Windows in read scope, not expanded (3)") == 1
        assert 'window=0 "Open" (current)' in text
        assert 'No unique window by title: "Open" matches 2 windows.' in text
        assert text.count("reports input") == 1
    assert 'window=1 "Draft"' in interface_header(before)
    assert 'window=2 "Open" (reports input, modal, parent=0)' in interface_header(before)
    assert 'window=2 "Open" (modal, parent=0)' in interface_header(after)
    assert 'window=3 "Draft" (reports input, modal unknown, parent unknown)' in interface_header(after)
    assert "window=1" not in interface_header(after)
    assert captured_metadata(before) == details


def test_scope_grouping_preserves_single_entries_and_never_widens_a_strict_handle():
    from computer_use.session.interfaces import WindowIdentity

    root = window("A", title="Live")
    current = directory(
        root, window("B", title="Outside"), window("C", title="Nested", parent="A"),
        window("D", title="Attached", parent="A"), focused="C",
    )
    controller, _, state = setup(current)

    def render(strict):
        fixed = UI(_instance=state, _anchor="A", _context="A", _image=None,
                   _strict_window=strict, identity=WindowIdentity.of(root))
        controller.register(fixed, {"selector": "Fixture"})
        return interface_header(capture_header(controller, fixed, current, parts=()))

    text = render(False)
    assert "Scope: Window 0 and confirmed descendants" in text
    assert 'Window 0: "Live" (main, current, not expanded); window=0' in text
    assert 'Window 1: "Outside" (outside read scope); window=1' in text
    assert 'Windows in read scope, not expanded (2)\n\twindow=2 "Nested" (reports input, parent=0)' in text
    strict = render(True)
    assert "Reuse the existing App handle for this exact window." in strict
    assert "Reported input window: outside this observation (observed focus)" in strict
    assert 'Window 0: "Live" (main, current, not expanded); window=0' in strict
    assert not any(sibling in strict for sibling in ("Outside", "Nested", "Attached", "computer.app("))
