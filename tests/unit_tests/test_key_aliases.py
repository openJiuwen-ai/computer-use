# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Public keyboard aliases must produce the existing key encodings."""

from unittest.mock import AsyncMock

import pytest
from computer_use import Computer, Element
from computer_use.protocol.validation import capture_key_normalization, normalize_key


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


def test_macos_letter_case_never_adds_shift_or_broadens_the_alphabet():
    assert normalize_key("S", macos=True) == "s"
    assert normalize_key("Cmd+S", macos=True) == "super+s"
    assert normalize_key("Command+Shift+Z", macos=True) == "super+shift+z"
    for chord in ("Cmd+super+S", "Shift+shift+S", "Cmd+SS", "Cmd+K"):
        with pytest.raises(ValueError, match="unsupported key or modifiers"):
            normalize_key(chord, macos=True)


@pytest.mark.parametrize(
    ("spelling", "canonical"),
    [
        ("Cmd + Shift + S", "super+shift+s"),
        ("\tOpt + S ", "alt+s"),
        ("Page Up", "Page_Up"),
        ("Ctrl+Page\t Down", "ctrl+Page_Down"),
        ("Cmd + Forward Delete", "super+ForwardDelete"),
        ("Option + Arrow Left", "alt+Left"),
        ("Arrow Right", "Right"),
        ("Arrow Up", "Up"),
        ("Arrow Down", "Down"),
        (" + ", "literal-plus"),
        ("Cmd + +", "super+literal-plus"),
        ("Cmd + Plus", "super+literal-plus"),
        ("Cmd + =", "super+="),
        ("Cmd + Shift + ?", "super+shift+?"),
        ("Cmd+Comma", "super+,"),
        ("Cmd+Period", "super+."),
        ("Cmd+Slash", "super+/"),
        ("Cmd+Backslash", "super+\\"),
        ("Cmd+BracketLeft", "super+["),
        ("Cmd+BracketRight", "super+]"),
        ("Cmd+Semicolon", "super+;"),
        ("Cmd+Quote", "super+'"),
        ("Cmd+Backquote", "super+`"),
    ],
)
def test_macos_common_spellings_preserve_key_semantics(spelling, canonical):
    assert normalize_key(spelling, macos=True) == canonical


@pytest.mark.parametrize(
    "spelling",
    [
        "Cmd + super + S",
        "Opt + Alt + S",
        "Cmd + ",
        "Cmd + + S",
        "Cmd + + +",
        "++",
        "C md + S",
        "Cmd + S S",
        "Cmd\n+ S",
        "Cmd +\rS",
        "Cmd + S\n",
        "Page\u2028Up",
    ],
)
def test_macos_spacing_does_not_merge_fragments_or_drop_invalid_modifiers(spelling):
    with pytest.raises(ValueError, match="unsupported key or modifiers"):
        normalize_key(spelling, macos=True)


def test_macos_repairs_report_only_new_spellings_after_success():
    with capture_key_normalization() as repairs:
        assert normalize_key("Cmd+Enter", macos=True) == "super+Return"
        assert normalize_key("Cmd+s", macos=True) == "super+s"
        assert normalize_key("Ctrl + S", windows=True) == "ctrl+s"
        with pytest.raises(ValueError, match="unsupported key or modifiers"):
            normalize_key("Opt + Alt + S", macos=True)
        assert repairs == []
        assert normalize_key("Opt + S", macos=True) == "alt+s"
        assert normalize_key("Opt+Comma", macos=True) == "alt+,"
    assert repairs == [
        ("Opt + S", "alt+s", ["spacing", "alias", "uppercase"]),
        ("Opt+Comma", "alt+,", ["alias"]),
    ]


def test_key_normalization_capture_restores_nested_scope_on_error():
    with capture_key_normalization() as outer:
        with pytest.raises(ValueError), capture_key_normalization() as inner:
            normalize_key("Cmd+S", macos=True)
            normalize_key("Cmd + ", macos=True)
        normalize_key("Cmd + s", macos=True)
    normalize_key("Cmd+Z", macos=True)
    assert outer == [("Cmd + s", "super+s", ["spacing"])]
    assert inner == [("Cmd+S", "super+s", ["uppercase"])]


@pytest.mark.parametrize("windows", [False, True])
def test_macos_new_spellings_do_not_change_other_platforms(windows):
    for spelling in ("Opt+S", "ctrl+Comma", "Forward Delete", "Arrow Left"):
        with pytest.raises(ValueError, match="unsupported key or modifiers"):
            normalize_key(spelling, windows=windows)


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


@pytest.mark.parametrize(
    ("platform", "spelling", "expected"),
    [
        (None, "shift+Enter", "shift+Return"),
        ("macos", "Shift+Cmd+S", "shift+super+s"),
        ("macos", "Cmd + Shift + S", "super+shift+s"),
        ("macos", "Opt + Comma", "alt+,"),
    ],
)
def test_press_key_normalizes_for_all_receivers(monkeypatch, platform, spelling, expected):
    with Computer() as computer:
        controller = computer._controller
        monkeypatch.setattr(type(controller.transport), "platform", platform)
        run = AsyncMock(return_value=None)
        monkeypatch.setattr(controller, "run", run)
        app = computer.app("Editor")
        element = Element(controller, app, {"reference": 1}, _internal=True)

        for receiver in (computer, app, element):
            receiver.press_key(spelling)

        global_key, app_key, element_key = (call.args[0] for call in run.await_args_list)
        assert global_key.intent.parameters == app_key.parameters == element_key.parameters == {"key": expected}


def test_macos_spotlight_space_key():
    assert normalize_key("cmd+空格", macos=True) == normalize_key("cmd+Space", macos=True) == "super+space"
