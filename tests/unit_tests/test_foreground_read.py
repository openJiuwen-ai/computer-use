# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""The small profile belongs only to foreground whole-window collection."""

from types import SimpleNamespace

from computer_use.native import queries
from computer_use.native.query.read_profile import read_fields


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
