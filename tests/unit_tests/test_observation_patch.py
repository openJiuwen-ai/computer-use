# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Verify a small tree change is delivered as changed lines only."""

from types import SimpleNamespace

import pytest
from computer_use.interaction.read.delivery import patch, repeat
from computer_use.session.results import _observation_text

HEADER = 'Window 0: "Finder"; computer.app(id).read(window=0).'


def tree(*lines):
    return "\n".join([HEADER, *lines])


BASE = tree(
    "\t89 menu bar item File",
    "\t12 button \"Downloads\"",
    "\t13 button \"Documents\"",
    "\t14 text \"42 items\"",
    "\t15 button \"Open\"",
)


@pytest.fixture(autouse=True)
def clean_gate(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_DELIVERY_GATE", "1")
    monkeypatch.setenv("COMPUTER_USE_DELIVERY_PATCH", "1")
    repeat._LAST.clear()
    repeat._SUMMARY.clear()
    patch._LAST.clear()
    yield
    repeat._LAST.clear()
    repeat._SUMMARY.clear()
    patch._LAST.clear()


class Observation:
    """A collected observation: weak-referenceable, like the one the reader returns."""

    __slots__ = ("__weakref__", "preparation", "screenshot", "text", "visual")

    def __init__(self, text):
        self.text, self.screenshot, self.preparation, self.visual = text, None, None, None


def controller(session="S1"):
    return SimpleNamespace(transport=SimpleNamespace(session=session))


def app(selector="instance:1"):
    return SimpleNamespace(selector=selector)


def test_a_small_change_is_delivered_as_changed_lines_only():
    state, instance = controller(), app()
    repeat.note(state, instance, "tree", Observation(BASE))
    changed = Observation(BASE.replace("\t15 button \"Open\"", "\t15 button \"Close\""))
    repeat.note(state, instance, "tree", changed)
    text = _observation_text(changed)
    assert text.startswith(HEADER)
    assert "Tree: patch -- 4 unchanged, 0 added, 1 changed, 0 removed." in text
    assert "~ 15 button \"Close\"" in text
    assert "13 button" not in text  # unchanged lines are not repeated
    assert "still address the same elements" in text


def test_an_added_element_is_delivered_with_its_own_reference():
    state, instance = controller(), app()
    repeat.note(state, instance, "tree", Observation(BASE))
    changed = Observation(BASE + "\n\t16 button \"New\"")
    repeat.note(state, instance, "tree", changed)
    text = _observation_text(changed)
    assert "5 unchanged, 1 added, 0 changed, 0 removed" in text
    assert "+ 16 button \"New\"" in text


def test_a_removed_element_is_named_so_its_reference_is_not_reused():
    state, instance = controller(), app()
    repeat.note(state, instance, "tree", Observation(BASE))
    changed = Observation(BASE.replace('\t14 text "42 items"\n', ""))
    repeat.note(state, instance, "tree", changed)
    text = _observation_text(changed)
    assert "0 changed, 1 removed" in text
    assert "removed: 14" in text


def test_identical_element_lines_are_not_turned_into_a_patch(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_DELIVERY_GATE", "0")
    state, instance = controller(), app()
    first = Observation(BASE)
    repeat.note(state, instance, "tree", first)
    second = Observation(BASE)
    repeat.note(state, instance, "tree", second)
    # The unchanged-summary gate is off, so the full text is what the caller sees.
    assert _observation_text(second) == BASE


def test_a_large_change_is_cheaper_as_a_full_tree():
    state, instance = controller(), app()
    repeat.note(state, instance, "tree", Observation(BASE))
    changed = Observation(tree(*[f"\t{n} button \"New {n}\"" for n in range(12, 18)]))
    repeat.note(state, instance, "tree", changed)
    assert _observation_text(changed) == changed.text


def test_a_paged_rendering_is_never_differenced():
    state, instance = controller(), app()
    pinned = BASE + "\n\tChildren: 2/9 read; partial; read() continues"
    repeat.note(state, instance, "tree", Observation(pinned))
    changed = Observation(BASE.replace("\t15 button \"Open\"", "\t15 button \"Close\""))
    repeat.note(state, instance, "tree", changed)
    assert _observation_text(changed) == changed.text


def test_a_different_window_header_is_never_patched():
    state, instance = controller(), app()
    repeat.note(state, instance, "tree", Observation(BASE))
    other = Observation(BASE.replace("Finder", "Notes").replace("\t15 button \"Open\"", "\t15 button \"Close\""))
    repeat.note(state, instance, "tree", other)
    assert _observation_text(other) == other.text


def test_an_expired_baseline_is_not_used():
    state, instance = controller(), app()
    key = repeat._key(state, instance, "tree")
    patch.record(key, BASE, now=100.0)
    changed = Observation(BASE.replace("\t15 button \"Open\"", "\t15 button \"Close\""))
    assert patch.patch(key, changed.text, now=1000.0) is None


def test_patch_is_switched_on_by_default(monkeypatch):
    monkeypatch.delenv("COMPUTER_USE_DELIVERY_PATCH", raising=False)
    assert patch.enabled() is True
    monkeypatch.setenv("COMPUTER_USE_DELIVERY_PATCH", "0")
    assert patch.enabled() is False


def test_patch_accepts_exactly_forty_percent_but_not_more():
    changed = BASE.replace("Downloads", "Music").replace("Documents", "Files")
    assert patch.from_baseline(BASE, changed, age=0) is not None
    assert patch.from_baseline(BASE, changed.replace("Open", "Close"), age=0) is None
