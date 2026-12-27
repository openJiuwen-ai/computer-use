# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Public keyboard aliases must produce the existing key encodings."""

from unittest.mock import AsyncMock

import pytest
from computer_use import Computer, Element
from computer_use.protocol.validation import normalize_key


@pytest.mark.parametrize(
    ("alias", "canonical"),
    [
        ("Enter", "Return"),
        ("Esc", "Escape"),
        ("Del", "Delete"),
        ("Spacebar", "space"),
        ("ArrowLeft", "Left"),
        ("ArrowRight", "Right"),
        ("ArrowUp", "Up"),
        ("ArrowDown", "Down"),
        ("PgUp", "Page_Up"),
        ("PgDn", "Page_Down"),
        ("PgDown", "Page_Down"),
        ("PageUp", "Page_Up"),
        ("PageDown", "Page_Down"),
        ("Minus", "-"),
        ("Equal", "="),
        ("Equals", "="),
    ],
)
@pytest.mark.parametrize("macos", [False, True])
def test_key_aliases_preserve_modifiers(alias, canonical, macos):
    assert normalize_key(alias, macos=macos) == canonical
    assert normalize_key(f"super+{alias.lower()}", macos=macos) == f"super+{canonical}"
    assert normalize_key(f"ctrl+shift+{alias.upper()}", macos=macos) == f"ctrl+shift+{canonical}"


def test_plus_alias_uses_macos_literal_encoding():
    assert normalize_key("Plus", macos=True) == "literal-plus"
    assert normalize_key("cmd+pLuS", macos=True) == normalize_key("cmd++", macos=True) == "super+literal-plus"


def test_macos_delete_keys_preserve_command_and_direction():
    assert normalize_key("cmd+delete", macos=True) == "super+Delete"
    assert normalize_key("cmd+backspace", macos=True) == "super+BackSpace"
    assert normalize_key("forwarddelete", macos=True) == "ForwardDelete"
    assert normalize_key("cmd+ForwardDelete", macos=True) == "super+ForwardDelete"


def test_macos_named_modifiers_use_canonical_names_before_duplicate_checks():
    assert normalize_key("Cmd+w", macos=True) == "super+w"
    assert normalize_key("Command+Shift+Left", macos=True) == "super+shift+Left"
    assert normalize_key("Option+Control+Tab", macos=True) == "alt+ctrl+Tab"
    assert normalize_key("CMD++", macos=True) == "super+literal-plus"
    for chord in ("Cmd+super+w", "Alt+option+Tab", "Unknown+w", "Command+"):
        with pytest.raises(ValueError, match="unsupported key or modifiers"):
            normalize_key(chord, macos=True)


@pytest.mark.parametrize("windows", [False, True])
def test_forward_delete_name_is_macos_only(windows):
    assert normalize_key("ctrl+delete", windows=windows) == "ctrl+Delete"
    assert normalize_key("backspace", windows=windows) == "BackSpace"
    with pytest.raises(ValueError, match="unsupported key or modifiers"):
        normalize_key("ForwardDelete", windows=windows)


@pytest.mark.parametrize("key", ["Plus", "super+plus", "cmd+Enter", "ctrl+ctrl+Esc", "NumpadEnter", "A", "Unknown"])
def test_aliases_keep_existing_key_restrictions(key):
    with pytest.raises(ValueError, match="unsupported key or modifiers"):
        normalize_key(key, macos=False)


def test_press_key_normalizes_enter_for_all_receivers(monkeypatch):
    with Computer() as computer:
        controller = computer._controller
        run = AsyncMock(return_value=None)
        monkeypatch.setattr(controller, "run", run)
        app = computer.app("Editor")
        element = Element(controller, app, {"reference": 1}, _internal=True)

        for receiver in (computer, app, element):
            receiver.press_key("shift+Enter")

        global_key, app_key, element_key = (call.args[0] for call in run.await_args_list)
        assert global_key.intent.parameters == app_key.parameters == element_key.parameters == {"key": "shift+Return"}


def test_macos_spotlight_space_key():
    assert normalize_key("cmd+空格", macos=True) == normalize_key("cmd+Space", macos=True) == "super+space"
