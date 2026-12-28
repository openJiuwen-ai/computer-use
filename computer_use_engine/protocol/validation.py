# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from __future__ import annotations

import re
from contextlib import contextmanager
from contextvars import ContextVar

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
_MACOS_MODIFIERS = {"cmd": "super", "command": "super", "control": "ctrl", "option": "alt", "opt": "alt"}
_MACOS_ALIASES = {**_CANONICAL_KEY_NAMES, "forwarddelete": "ForwardDelete", "空格": "space"}
_MACOS_KEY_SPELLINGS = {
    "page up": "Page_Up",
    "page down": "Page_Down",
    "forward delete": "ForwardDelete",
    **{f"arrow {direction.lower()}": direction for direction in ("Left", "Right", "Up", "Down")},
    "comma": ",",
    "period": ".",
    "slash": "/",
    "backslash": "\\",
    "bracketleft": "[",
    "bracketright": "]",
    "semicolon": ";",
    "quote": "'",
    "backquote": "`",
}

_WINDOWS_KEYS = (*_NAMED_KEYS, "Insert", "Apps", *[f"F{i}" for i in range(13, 25)])
_WINDOWS_ALIASES = {
    **_CANONICAL_KEY_NAMES,
    **{name.lower(): name for name in _WINDOWS_KEYS},
    "enter": "Return",
    "esc": "Escape",
    "del": "Delete",
    "ins": "Insert",
    "spacebar": "space",
    "pgup": "Page_Up",
    "page up": "Page_Up",
    "pgdn": "Page_Down",
    "page down": "Page_Down",
    "contextmenu": "Apps",
    **{f"arrow{d.lower()}": d for d in ("Up", "Down", "Left", "Right")},
    "win": "super",
    "windows": "super",
    "control": "ctrl",
}
_WINDOWS_MODIFIERS = ("super", "ctrl", "alt", "shift")
_key_normalizations = ContextVar("computer_use_key_normalizations", default=None)


@contextmanager
def capture_key_normalization():
    """Collect (spelling, encoded key, repair reasons) for this execution scope."""
    records = []
    token = _key_normalizations.set(records)
    try:
        yield records
    finally:
        _key_normalizations.reset(token)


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


def _macos_chord(value):
    # Only smooth horizontal spacing. Preserve empty components so a missing
    # key or an extra separator cannot turn into another valid shortcut.
    tokens = [re.sub(r"[ \t]+", " ", part.strip(" \t")) for part in value.split("+")]
    changes = []
    if "+".join(tokens) != value:
        changes.append("spacing")
    if tokens[-2:] == ["", ""]:
        parts, name = tokens[:-2], "+"
    else:
        *parts, name = tokens
    modifiers = [part.lower() for part in parts]
    if "opt" in modifiers or name.lower() in _MACOS_KEY_SPELLINGS:
        changes.append("alias")
    # Letter case names the physical key. Only an explicit Shift changes the modifiers.
    if re.fullmatch("[A-Z]", name):
        name = name.lower()
        changes.append("uppercase")
    parts = [_MACOS_MODIFIERS.get(modifier, modifier) for modifier in modifiers]
    return parts, _MACOS_KEY_SPELLINGS.get(name.lower(), name), changes


def normalize_key(value, *, macos=False, windows=False):
    nonempty(value, "key")
    changes = None
    if macos:
        parts, name, changes = _macos_chord(value)
        names, aliases = _MACOS_KEYS, _MACOS_ALIASES
    elif windows:
        parts, name = _windows_chord(value)
        names, aliases = _WINDOWS_KEYS, _CANONICAL_KEY_NAMES
    else:
        *parts, name = value.split("+")
        names, aliases = _NAMED_KEYS, _CANONICAL_KEY_NAMES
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
        letters = "a–z or A–Z" if macos else "a–z"
        raise ValueError(
            f"unsupported key or modifiers: {value}. Keys: {letters}, 0–9, punctuation {_PUNCTUATION}"
            f", {', '.join(names)}; modifiers: super, ctrl, alt, shift (joined with +)"
        )
    # Keep the wire chord unambiguous for native modifier and route checks.
    result = "+".join((*parts, "literal-plus" if key == "+" else key))
    if changes and (records := _key_normalizations.get()) is not None:
        records.append((value, result, changes))
    return result
