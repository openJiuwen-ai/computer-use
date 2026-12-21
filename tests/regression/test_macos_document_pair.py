# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check the double-document manual oracle on every platform, without starting a guest."""

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def probe(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "manual"))
    return importlib.import_module("macos_document_pair")


def evidence(probe, case, active):
    replacement = case in {"replace", "proof", "save"}
    sent = "251" if active else ""
    text = "Parcel" if replacement else "AbCd" + probe.BASE
    return {
        "case": case, "mode": "active" if active else "idle",
        "user": sent, "userSelection": [len(sent), 0], "sent": sent, "diskA": "",
        "target": text, "targetSelection": [6 if replacement else 4, 0],
        "diskB": "Parcel" if case == "save" else probe.BASE,
        "returned": True, "overlap": int(active), "lost": 0,
        "page": "Parcel" if case == "proof" else None,
    }


@pytest.mark.parametrize("active", [False, True])
def test_complete_chains_need_user_selection_and_both_files(probe, active):
    for case in ("insert", "app", "replace", "proof", "paste", "save"):
        row = evidence(probe, case, active)
        assert not probe.failures(row)
        for key, wrong in (("diskA", "1"), ("diskB", "?"), ("returned", False), ("user", "agent"),
                           ("target", "Parcel1"), ("targetSelection", [2, 0]), ("userSelection", [14, 0])):
            assert probe.failures({**row, key: wrong}), key


def test_refusal_partial_effect_or_missing_readback_is_not_a_complete_chain(probe):
    save = evidence(probe, "save", True)
    assert probe.failures({**save, "diskB": probe.BASE}) == ["diskB"]
    assert probe.failures({**save, "error": "input_unavailable"})
    assert probe.failures({**save, "overlap": 0})
    assert probe.failures({**save, "lost": 3})
    assert probe.failures({**save, "clipboardChanged": True})
    assert probe.failures({**save, "pointerMoved": True})
    assert probe.failures({**save, "desktopInput": True})
    assert probe.failures({**evidence(probe, "proof", True), "page": None})
    assert not probe.failures({**evidence(probe, "paste", False), "lost": 3})


def test_save_and_paste_keep_the_user_gesture(probe):
    calls = []

    class Trace:
        def __getattr__(self, key):
            def invoke(*args, **kwargs):
                calls.append((key, args, kwargs))
                return SimpleNamespace(status="dispatched", impact=None)

            return invoke

    for name in ("paste", "save"):
        probe.act({"case": name}, Trace(), Trace(), 17)
    assert calls == [
        ("paste", ("AbCd",), {}),
        ("type_text", ("Parcel",), {"replace": True}),
        ("press_key", ("super+s",), {"window": 17}),
    ]


def test_use_the_unique_editor_reference_independent_of_interface_language(probe):
    text = '\t\t2 文本输入区 (text-input) Value: "alpha beta gamma"\n\t4 button Close'
    assert probe.entry_reference(text) == 2
    with pytest.raises(ValueError):
        probe.entry_reference(text + "\n5 text area (text-input)")


@pytest.fixture
def pair_fixture(monkeypatch, probe):
    for module in ("AppKit", "ApplicationServices", "Quartz"):
        monkeypatch.setitem(sys.modules, module, SimpleNamespace())
    spec = importlib.util.spec_from_file_location("textedit_pair", probe.FIXTURE)
    fixture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture)
    fixture.attr = lambda node, key: node.get(key)
    return fixture


def test_digit_witness_stops_on_unrelated_destinations(pair_fixture):
    fixture = pair_fixture
    a, b = object(), object()
    app = SimpleNamespace(isActive=lambda: True, isTerminated=lambda: False)
    windows = [{"Document": "file:///fixture/a"}, {"Document": "file:///fixture/b"}]
    root = {"FocusedWindow": windows[0], "FocusedUIElement": a, "Frontmost": True}

    def inside_pair():
        return fixture.inside_pair(app, root, windows, [Path("/fixture/a").resolve(), Path("/fixture/b").resolve()], (a, b))

    assert inside_pair()
    root.update(FocusedWindow=windows[1], FocusedUIElement=b)
    assert inside_pair()  # Keep witnessing a mistaken handoff to B.
    root["FocusedUIElement"] = a
    assert not inside_pair()
    root["FocusedUIElement"] = object()
    assert not inside_pair()
    root.update(FocusedWindow=windows[0], FocusedUIElement=a, Frontmost=False)
    assert not inside_pair()
    root.update(Frontmost=True)
    windows[0]["Document"] = "file:///unrelated"
    assert not inside_pair()


def test_cleanup_distinguishes_a_documentless_dialog_from_an_extra_document(pair_fixture, tmp_path):
    paths = [tmp_path / "a.txt", tmp_path / "b.txt"]
    windows = [{"Document": path.as_uri()} for path in paths]
    dialog = {"Role": "AXWindow", "Subrole": "AXDialog"}
    root = {"Windows": [dialog, *windows], "FocusedWindow": windows[1]}
    pair_fixture.X = SimpleNamespace(
        kAXErrorNoValue=-25212,
        AXUIElementCopyAttributeValue=lambda w, key, _: (w.get("error", -25212), w.get(key[2:])),
    )
    assert pair_fixture.document_windows(root, paths) == dict(zip(paths, windows, strict=True))
    assert not pair_fixture.document_windows({**root, "FocusedWindow": dialog}, paths)
    for extra in ({"Document": (tmp_path / "other.txt").as_uri()}, windows[0], {"Subrole": "AXStandardWindow"},
                  {**dialog, "error": -25204}, {**dialog, "Modal": True}, {**dialog, "Sheets": [object()]}):
        assert not pair_fixture.document_windows({**root, "Windows": [extra, *windows]}, paths)
