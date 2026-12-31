# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""The small profile belongs only to foreground whole-window collection."""

import asyncio
from types import SimpleNamespace

from computer_use.interaction.read.views import pipeline
from computer_use.interaction.read.views.source import WindowSource
from computer_use.native import queries
from computer_use.native.query.read_profile import read_fields


def test_windows_explicit_foreground_read_negotiates_profile_before_collection(monkeypatch):
    async def resolve(*args, **kwargs):
        return {"platform": "windows"}, None

    async def collect(*args, **kwargs):
        return queries.reading_foreground_tree.get()

    transport = SimpleNamespace(platform="windows", capabilities={"nativeForegroundUiaV1"})
    controller = SimpleNamespace(input_mode="foreground", transport=transport)
    ui = SimpleNamespace(_instance=object())
    reader = pipeline.InterfaceReadPipeline(controller)
    monkeypatch.setattr(pipeline, "resolve", resolve)
    monkeypatch.setattr(pipeline, "observation_source", lambda platform: WindowSource)
    monkeypatch.setattr(pipeline, "sdk_delivers_observation", lambda: False)
    monkeypatch.setattr(reader, "collect_resolved", collect)

    def sample(view="tree", *, explicit=True, window=False, menu=None):
        return asyncio.run(reader.run(ui, view, True, menu, explicit_read=explicit, explicit_window=window))

    assert sample() and sample("both", window=True)
    assert not sample("image") and not sample(explicit=False) and not sample(menu=["File"])
    controller.input_mode = "default"
    assert not sample() and not sample("both", window=True) and not sample(explicit=False)
    controller.input_mode = "foreground"
    transport.capabilities.clear()
    assert not sample()


def test_foreground_uia_tree_keeps_bindings_and_state_without_full_provider_enrichment():
    request = SimpleNamespace(
        strict_window=False, fields=None, scope_kind="window", children_page=None, relation_page=None,
        max_nodes=2000, text_page=False,
    )
    supported = {
        "nativeForegroundUiaV1", "nativeStrictWindowRead", "nativeUiaReadV2", "nativeUiaTextContext",
        "nativeObservationScopes", "nativeUiaTextLines", "nativeWindowContent",
    }

    def profile(features=supported):
        options = {}
        return read_fields(request, "windows", features, options), options

    ordinary = profile()
    full_only = {"Text.LineRanges", "Text.ObjectRanges", "UIA.Collection", "SupportedPatterns"}
    assert full_only <= set(ordinary[0])
    assert "visible_only" not in ordinary[1]
    assert ordinary == profile(supported - {"nativeForegroundUiaV1"})
    with queries.foreground_tree():
        fields, options = profile()
        assert options == {"visible_only": True, "strict_window": True, "focused_fields": ["Text.CaretRange"]}
        assert {"RangeValue.Value", "RangeValue.Minimum", "RangeValue.Maximum"} <= set(fields)
        assert {
            "ControlType", "Name", "AutomationId", "Value.Value", "BoundingRectangle", "IsOffscreen",
            "SelectionItem.IsSelected", "Toggle.ToggleState", "ExpandCollapse.ExpandCollapseState",
            "IsEnabled", "HasKeyboardFocus", "IsPassword", "Text.DocumentRange", "Text.Selection",
            "Text.CaretRange", "UIA.ReferenceScope", "UIA.ReferenceScopeEvidence", "Win32.WindowContentScope",
        } <= set(fields)
        assert not full_only & set(fields)
        assert profile(supported - {"nativeForegroundUiaV1"}) == ordinary
        for name, value in (
            ("fields", ["Name"]), ("text_page", True), ("children_page", {"limit": 1}),
            ("relation_page", {"limit": 1}), ("scope_kind", "element"),
        ):
            previous = getattr(request, name)
            setattr(request, name, value)
            assert "visible_only" not in profile()[1]
            setattr(request, name, previous)
    assert profile() == ordinary


def test_foreground_tree_preserves_text_state_geometry_and_scope():
    request = SimpleNamespace(
        strict_window=False, fields=None, scope_kind="window", children_page=None, relation_page=None,
        max_nodes=2000, text_page=False,
    )
    supported = {"nativeForegroundTreeV1", "nativeFocusedReadV1", "nativeQueryActionProfile", "nativeParameterizedText"}

    def profile(features=supported):
        options = {}
        fields = read_fields(request, "macos", features, options)
        return fields, options

    original = profile()
    with queries.foreground_tree():
        fields, options = profile()
        assert options == {"focused_element": True, "visible_only": True, "action_detail": "none"}
        assert {"AXMinValue", "AXMaxValue"} <= set(fields)
        assert {"AXRole", "AXSubrole", "AXTitle", "AXDescription", "AXIdentifier", "AXValue", "AXPlaceholderValue",
                "AXURL", "AXEnabled", "AXSelected", "AXExpanded", "AXFocused", "AXPosition", "AXSize"} <= set(fields)
        assert not any("Writable" in name for name in fields)
        assert profile(supported - {"nativeForegroundTreeV1"}) == original
        request.children_page = {"limit": 10}
        assert "visible_only" not in profile()[1]
        request.children_page = None
        request.scope_kind = "element"
        assert "visible_only" not in profile()[1]
        request.scope_kind = "window"
    assert profile() == original


def test_foreground_click_observes_the_known_window_in_one_batch():
    from computer_use.interaction.read.views.macos_content import MacWindowSource

    related = SimpleNamespace(original=SimpleNamespace(session="session", root_window="window"))
    plan = SimpleNamespace(related=related, principal="window", explicit_read=False)
    directory = {"session": "session", "focusedWindow": "window"}
    item = {"window": "window", "node": "root", "modal": False, "nativeWindow": True}

    def use_app():
        return MacWindowSource.read_app_root(plan, directory, item, "window", "tree")

    assert use_app()
    with queries.foreground_tree():
        assert not use_app()
        directory["focusedWindow"] = "dialog"
        assert use_app()
        directory["focusedWindow"] = "window"
        plan.explicit_read = True
        assert use_app()
    assert use_app()


def test_foreground_read_samples_current_main_window_once_and_preserves_modal_fallback():
    from computer_use.interaction.read.views.macos_content import MacWindowSource

    plan = SimpleNamespace(related=None, principal="main", explicit_read=True, menu_origin=None)
    directory = {"session": "s", "focusedWindow": "main"}
    main = {"window": "main", "node": "r", "modal": False, "nativeWindow": True, "kind": "window"}
    directory["surfaces"] = [main]

    def read_app(view="tree"):
        return MacWindowSource.read_app_root(plan, directory, main, "main", view)

    assert read_app()
    with queries.foreground_tree():
        assert not read_app()
        assert not read_app("both")
        directory["focusedWindow"] = "dialog"
        assert read_app()
        directory["focusedWindow"] = "main"
        directory["surfaces"].append(dict(main, window="sheet", modal=True))
        assert read_app()
        directory["surfaces"].pop()
        plan.menu_origin = "menu"
        assert read_app()
