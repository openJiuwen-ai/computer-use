# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from __future__ import annotations

import re

from .primitives import nonempty

"Public text and keyboard intent validation."


def _unicode(value):
    # A pair of explicit surrogate code points is also valid JS Unicode input.
    try:
        value.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "strict")
        return True
    except UnicodeError:
        return False


def validate_text(value, *, windows=False):
    controls = r"[\x00-\x09\x0b\x0c\x0e-\x1f\x7f-\x9f\u2028\u2029]" if windows else r"[\x00-\x1f\x7f-\x9f\u2028\u2029]"
    if not isinstance(value, str) or re.search(controls, value):
        if windows:
            raise ValueError(
                "typeText accepts text and line breaks. Use paste for tabs and press_key for control keys."
            )
        raise ValueError(
            "typeText expects one line of text; use paste for multiline content or tabs, "
            "and press_key for control keys."
        )
    if not _unicode(value):
        raise ValueError("typeText expects valid Unicode")


def validate_paste_text(value):
    if not isinstance(value, str) or re.search("[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f\\x7f-\\x9f]", value):
        raise ValueError("paste expects plain text; only tabs and line breaks are allowed control characters")
    if not _unicode(value):
        raise ValueError("paste expects valid Unicode")


_NAMED_KEYS = (
    "Return",
    "Tab",
    "Escape",
    "BackSpace",
    "Delete",
    "space",
    "Left",
    "Right",
    "Up",
    "Down",
    "Home",
    "End",
    "Page_Up",
    "Page_Down",
    *[f"F{i}" for i in range(1, 13)],
)
_CANONICAL_KEY_NAMES = {name.lower(): name for name in _NAMED_KEYS}
# Resolve public spellings before applying the same platform and modifier rules.
_CANONICAL_KEY_NAMES.update(
    {
        "enter": "Return",
        "esc": "Escape",
        "del": "Delete",
        "spacebar": "space",
        "arrowleft": "Left",
        "arrowright": "Right",
        "arrowup": "Up",
        "arrowdown": "Down",
        "pageup": "Page_Up",
        "pgup": "Page_Up",
        "pagedown": "Page_Down",
        "pgdn": "Page_Down",
        "pgdown": "Page_Down",
        "minus": "-",
        "equal": "=",
        "equals": "=",
        "plus": "+",
    }
)
_PUNCTUATION = "-=[]\\;',./`"


_MACOS_KEYS = (*_NAMED_KEYS, "ForwardDelete")
_MACOS_MODIFIERS = {"cmd": "super", "command": "super", "control": "ctrl", "option": "alt"}
_MACOS_ALIASES = {**_CANONICAL_KEY_NAMES, "forwarddelete": "ForwardDelete", "空格": "space"}

_WINDOWS_KEYS = (*_NAMED_KEYS, "Insert", "Apps", *[f"F{i}" for i in range(13, 25)])
_WINDOWS_ALIASES = {
    **_CANONICAL_KEY_NAMES,
    **{name.lower(): name for name in _WINDOWS_KEYS},
    "enter": "Return", "esc": "Escape", "del": "Delete", "ins": "Insert", "spacebar": "space",
    "pgup": "Page_Up", "page up": "Page_Up", "pgdn": "Page_Down", "page down": "Page_Down",
    "contextmenu": "Apps", **{f"arrow{d.lower()}": d for d in ("Up", "Down", "Left", "Right")},
    "win": "super", "windows": "super", "control": "ctrl",
}
_WINDOWS_MODIFIERS = ("super", "ctrl", "alt", "shift")


def _windows_chord(value):
    # Canonicalize aliases before considering duplicate modifiers. Uppercase
    # names denote a physical key. Only an explicit Shift or shifted OEM
    # symbol requests the modifier, including in chords such as Ctrl++.
    spelling = value.strip().lower()
    if spelling == "+":
        parts, name = [], "+"
    elif spelling.endswith("++"):
        parts, name = spelling[:-2].split("+"), "+"
    else:
        *parts, name = spelling.split("+")
    modifiers = [_WINDOWS_ALIASES.get(part.strip(), part.strip()) for part in parts]
    name = name.strip()
    key = _WINDOWS_ALIASES.get(name, name)
    if key in ("+", "?"):
        if "shift" not in modifiers:
            modifiers.append("shift")
        key = "=" if key == "+" else "/"
    return modifiers, key


def normalize_key(value, *, macos=False, windows=False):
    nonempty(value, "key")
    if windows:
        parts, name = _windows_chord(value)
    elif macos and value == "+":
        parts, name = [], "+"
    elif macos and value.endswith("++"):
        parts, name = value[:-2].split("+"), "+"
    else:
        *parts, name = value.split("+")
    if macos:
        parts = [_MACOS_MODIFIERS.get(modifier, modifier) for modifier in map(str.lower, parts)]
        names, aliases = _MACOS_KEYS, _MACOS_ALIASES
    else:
        names = _WINDOWS_KEYS if windows else _NAMED_KEYS
        aliases = _CANONICAL_KEY_NAMES
    key = aliases.get(name.lower(), name)
    if (
        not (
            key in names
            or macos
            and key in ("+", "?")
            or len(key) == 1
            and key in _PUNCTUATION
            or re.fullmatch("[a-z0-9]", key)
            or not parts
            and key in (_WINDOWS_MODIFIERS if windows else ("super",))
        )
        or len(set(parts)) != len(parts)
        or any(p not in ("super", "ctrl", "alt", "shift") for p in parts)
    ):
        raise ValueError(
            f"unsupported key or modifiers: {value}. Keys: a–z, 0–9, punctuation {_PUNCTUATION}"
            f", {', '.join(names)}; modifiers: super, ctrl, alt, shift (joined with +)"
        )
    # Keep the wire chord unambiguous for native modifier and route checks.
    return "+".join((*parts, "literal-plus" if key == "+" else key))
