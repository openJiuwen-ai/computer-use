# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Translate one foreground intent. No retry after a possible dispatch."""

import asyncio
import json
import re
import shlex
import time
from contextlib import nullcontext
from string import ascii_lowercase, digits

from computer_use.diagnostics import diagnostic, local_failure
from computer_use.errors import ComputerUseError

from .arkui import MissingDetails
from .elements import Layout
from .hdc import temporary_path
from .touch import Touch

# HarmonyOS KeyCode values. Home here moves a caret, device Home is a separate gesture.
_KEYS = {
    **{c: 2000 + n for n, c in enumerate(digits)},
    **{c: 2017 + n for n, c in enumerate(ascii_lowercase)},
    **{f"F{n}": 2089 + n for n in range(1, 13)},
    "Up": 2012,
    "Down": 2013,
    "Left": 2014,
    "Right": 2015,
    ",": 2043,
    ".": 2044,
    "alt": 2045,
    "shift": 2047,
    "Tab": 2049,
    "space": 2050,
    "Return": 2054,
    "BackSpace": 2055,
    "\x60": 2056,
    "-": 2057,
    "=": 2058,
    "[": 2059,
    "]": 2060,
    "\\": 2061,
    ";": 2062,
    "'": 2063,
    "/": 2064,
    "Page_Up": 2068,
    "Page_Down": 2069,
    "Escape": 2070,
    "Delete": 2071,
    "ctrl": 2072,
    "super": 2076,
    "Home": 2081,
    "End": 2082,
}


def unsupported(intent):
    return local_failure(f"HarmonyOS does not support {intent}", "unsupported_operation", "HarmonyOS")


def key_event(key):
    parts = key.split("+")
    if len(parts) > 3 or any(part not in _KEYS for part in parts):
        raise unsupported("this key combination")
    return "keyEvent " + " ".join(str(_KEYS[part]) for part in parts)


def _matches_receiver(path, node, keyboard):
    """Compare native identity and relevant facts, including content only in reusable slots.

    UITest serializes each component's attributes together. Project those scalar fields from a
    fresh on-device dump in the original order. No application-supplied string is executable.
    """
    if keyboard and node.editor and node.editor.flag("focused"):
        node = node.editor
    keys = {"type", "key", "id", "accessibilityId", "hostWindowId", "uniqueId", "visible", "enabled"}
    if node.slot:
        keys.add("text")
    keys.add("focused" if keyboard else "bounds")
    if node.attrs.get("accessibilityId") in (None, ""):
        keys.add("hashcode")
    fields = {name: value for name, value in node.attrs.items() if name in keys and value is not None}
    if not any(fields.get(key) not in (None, "") for key in ("accessibilityId", "hashcode", "uniqueId")):
        raise local_failure("Missing native component id for directed input", "input_unavailable")
    # Only normalize JSON separators. Spaces, quotes and empty values inside native keys matter.
    expected = "\t".join(f'"{key}":{json.dumps(value, ensure_ascii=False)}' for key, value in fields.items())
    pattern = '"(' + "|".join(fields) + r')"[[:space:]]*:[[:space:]]*("([^"\\]|\\.)*"|true|false|-?[0-9]+)'
    normalize = r's/^("[A-Za-z]+")[[:space:]]*:[[:space:]]*/\1:/'
    return (
        f"n=$(grep -oE {shlex.quote(pattern)} {path} | sed -E '{normalize}' | paste -s - "
        f"| grep -Fo {shlex.quote(expected)} | wc -l); "
        '[ "$n" -eq 1 ] || exit 91; '
    )


def receiver_guard(device, screen, nodes, keyboard):
    if not nodes:
        return ""
    # Check every endpoint against the same layout. A subshell removes the
    # private dump before dispatch, independently of the gesture's EXIT trap.
    path = temporary_path("json")
    checks = "".join(_matches_receiver(path, node, keyboard) for node in nodes)
    return (
        f"( umask 077; trap 'rm -f {path}' EXIT; "
        f"{device.dump_command(screen)} -p {path} >/dev/null || exit 91; "
        f"{checks}) || exit 91; "
    )


def _needs_layout(layout, node, kind):
    """Only an unclipped, enabled leaf can use the previous layout directly."""
    if node is None or node.disabled or node.attrs.get("nativeBounds") != node.rect:
        return True
    if kind != "scroll":
        return False
    if not node.flag("scrollable"):
        return True
    return any(p is not node and p.flag("scrollable") and p.contains(node) for p in layout.nodes)


class Input:
    def __init__(self, foreground):
        self.foreground = foreground
        self.device = foreground.device
        self.steps = []
        self.touch = Touch(self)
        self.image_point = False
        self.edit = None

    async def send_guarded(self, screen, node, keyboard, step, setup, action, payload=None):
        # Only UITest nodes carry serialized bounds. Their field order is
        # already known and they can go straight to the UITest guard.
        nodes = node if isinstance(node, tuple) else ((node,) if node else ())
        legacy = any("bounds" in item.attrs for item in nodes)
        gate = None if legacy else self.foreground.gate(screen, node, keyboard, self.image_point)
        if gate:
            try:
                return await self.device.shell(step, setup + action, write=True, gate=gate, payload=payload)
            except MissingDetails:
                # The interactive shell stopped before dispatch. Use UITest
                # identity and field order for the original command-line guard.
                pass
        if nodes and not legacy:
            live = Layout.parse(await self.device.dump(screen), screen)
            for item in nodes:
                target = live.resolve(item.token)
                same_receiver = live.focused() is target if keyboard else target.rect == item.rect
                if target.disabled != item.disabled or not same_receiver:
                    raise local_failure("HarmonyOS input receiver changed before dispatch", "stale_target")
            nodes = tuple(live.resolve(item.token) for item in nodes)
        guard = receiver_guard(self.device, screen, nodes, keyboard)
        source = self.device.hdc.text_file(payload) if payload else nullcontext(("", setup))
        async with source as (_, prepare):
            if screen and screen.window:
                current = await self.foreground.check(screen)
                if self.image_point and current != screen:
                    raise local_failure("The screenshot geometry changed before input. Read it again.", "stale_target")
            return await self.device.shell(step, prepare + guard + action, write=True)

    async def send_input(
        self, screen, command, step, node=None, *, keyboard=False, setup="", tap=None, ascii_keys=False, payload=None
    ):
        quick_tap = "tap" in self.device.uinput and step in ("click", "focus") and tap is not None
        key = re.fullmatch(r"keyEvent (\d+)", command) if "key" in self.device.uinput else None
        if quick_tap:
            action = f"uinput -T -c {tap[0]} {tap[1]} 1"
        elif key:
            action = f"uinput -K -d {key[1]} -u {key[1]}"
        elif ascii_keys:
            action = 'uinput -K -t "${t%.}"'
        else:
            action = "uitest uiInput " + command
        if tap is not None:
            self.device.notify("ready", screen)
        out = (await self.send_guarded(screen, node, keyboard, step, setup, action, payload)).strip()
        accepted = out in ("", "No Error")
        if quick_tap:
            accepted = out.splitlines()[:2] == [f"click coordinate: ({tap[0]}, {tap[1]})", "click interval time: 1ms"]
        elif key:
            accepted = out == f"you raised the key {key[1]}"
        if not accepted:
            raise self.device.hdc.failure(step, "returned an unexpected input reply", write=True)
        self.steps.append(step)
        if tap is not None:
            event = {
                "kind": "harmonyos_tap",
                "session": self.device.session,
                "x": tap[0],
                "y": tap[1],
                "count": 2 if step == "doubleClick" else 1,
                "focus": step == "focus",
            }
            diagnostic(event)
            self.device.notify("tap", event)

    async def dispatch(self, screen, kind, args, binding, points, *, app):
        self.image_point = bool(binding and binding.capture)
        if kind == "gesture":
            return await self.touch.gesture(screen, args, points)
        if kind in ("home", "back"):
            return await self.send_input(None, f"keyEvent {kind.title()}", kind)
        if binding and binding.node:
            # A lookup already identified this component. Its location is only a
            # proposal: the terminal checks current coordinates before touching.
            layout = self.foreground.previous(screen) if kind in ("click", "scroll") else None
            node = layout.by_token.get(binding.node) if layout else None
            # A row's membership and viewport are not in a leaf's report.
            if _needs_layout(layout, node, kind):
                layout = await self.foreground.layout(screen)
                node = layout.resolve(binding.node)
            elif node.container or node.slot:
                layout = await self.foreground.layout(screen, target=node)
                node = layout.resolve(binding.node)
            try:
                return await self._target(screen, kind, args, layout, node)
            except ComputerUseError as error:
                # The guard explicitly refused the first tap. A moving control may still
                # be the same object. Never repeat a focus, selection or possible input.
                requires_tap = kind in ("click", "scroll") or layout.focused() is not node
                refused = error.effect == "none" and error.code == "stale_target"
                if not requires_tap or not refused or self.steps:
                    raise
                await self.foreground.check(screen)
                current = await self.foreground.layout(screen)
                moved = current.resolve(binding.node)
                if moved.rect == node.rect:
                    raise
                return await self._target(screen, kind, args, current, moved)
        if kind in ("insert", "key"):
            receiver = None
            if app:
                try:
                    layout = await self.foreground.layout(screen)
                except ComputerUseError as error:
                    if error.code != "observation_incomplete":
                        raise
                else:
                    focused = layout.focused()
                    if focused and layout.by_token.get(focused.token) is focused:
                        receiver = focused
            return await self._keyboard(screen, kind, args, receiver)
        return await self._pointer(screen, kind, args, points)

    async def _target(self, screen, kind, args, layout, node):
        if node.disabled and kind != "scroll":
            raise local_failure("This HarmonyOS component is disabled", "input_unavailable")
        if kind in ("insert", "replace", "key", "focus"):
            if layout.focused() is node:
                return await self._keyboard(screen, kind, args, node)
            if not node.editable:
                raise local_failure("Cannot direct keyboard input to this unfocused component", "input_unavailable")
            x, y = node.center
            await self.send_input(screen, f"click {x} {y}", "focus", node, tap=(x, y))
            self.touch.taps(screen, ((x, y),), (node,))
            # For a native field the first key's guard can prove focus itself.
            # A cold IME may still be opening. Wait only after an explicit
            # pre-dispatch refusal, never after selection or possible typing.
            has_input = kind in ("key", "replace") or args.get("text")
            if layout.inspected and not node.editor and has_input:
                try:
                    return await self._keyboard(screen, kind, args, node)
                except ComputerUseError as error:
                    if error.effect != "none" or error.code != "stale_target" or self.steps != ["focus"]:
                        raise
            receiver = await self._wait_for_focus(screen, node)
            return await self._keyboard(screen, kind, args, receiver)
        return await self._pointer(screen, kind, args, (), node, layout)

    async def _pointer(self, screen, kind, args, points, node=None, layout=None):
        points = [node.center] if node else [(int(x), int(y)) for x, y in points]
        if any(x < 0 or y < 0 for x, y in points):
            raise local_failure("Negative HarmonyOS coordinates")
        if kind == "click":
            x, y = points[0]
            self.touch.taps(screen, ((x, y),), (node,) if node else ())
            op = "doubleClick" if args.get("count") == 2 else "click"
            return await self.send_input(screen, f"{op} {x} {y}", op, node, tap=(x, y))
        return await self.touch.slide(screen, kind, args, points, node, layout)

    async def _wait_for_focus(self, screen, node):
        started = time.monotonic()
        while True:
            await asyncio.sleep(0.016 if self.device.inspector else 0.08)
            try:
                current = await self.foreground.layout(screen)
            except ComputerUseError as error:
                # A cold keyboard can mask the tree for multiple UITest calls (>1.6s).
                # layout() checks for a foreground transfer before we observe again.
                if error.code == "observation_incomplete" and time.monotonic() - started < 4:
                    continue
                raise
            target = current.resolve(node.token)
            focused = current.focused()
            if focused is target:
                return target
            if focused and focused.editable or time.monotonic() - started >= 1.5:
                raise local_failure("The requested editor did not get keyboard focus", "input_unavailable")

    async def _keyboard(self, screen, kind, args, node):
        if kind == "focus":
            return
        if kind == "key":
            return await self.send_input(screen, key_event(args["key"]), "key", node, keyboard=True)
        replacing = kind == "replace"
        if replacing and (not node or not node.editable):
            raise local_failure("Replacement requires a focused editor", "input_unavailable")
        text = args["text"]
        # A previous observation can help follow an asynchronous commit.
        # It does not change the receiver of device-wide keyboard input.
        editor = node
        latest = self.device.latest
        if not editor and latest and latest[0] == screen:
            editor = latest[1].focused()
        if editor and editor.editable and editor.token:
            private = editor.flag("password") or editor.flag("isPassword")
            changing = editor.text != text if replacing else bool(text)
            if not private and changing:
                self.edit = (editor.token, editor.text)
                self.touch.points = (editor.center,)
        if not text:
            if replacing:
                await self.send_input(screen, key_event("ctrl+a"), "selectAll", node, keyboard=True)
                await self.send_input(screen, key_event("BackSpace"), "clear", node, keyboard=True)
            return
        size = len(text.encode())
        payload = text if self.device.inline and size <= 512 else None
        source = nullcontext(("", "")) if payload else self.device.hdc.text_file(text)
        async with source as (check, setup):
            if replacing:
                await self.send_input(screen, key_event("ctrl+a"), "selectAll", node, keyboard=True, setup=check)
            # UITest already uses paste for these strings. Stage the exact same
            # UTF-8 payload, then recheck the actual receiver before Ctrl+V.
            if self.device.paste and (not text.isascii() or size > 200):
                # The helper only prepares the pasteboard. An explicit service
                # failure can use UITest's text path without pressing Ctrl+V.
                command = 'testhelper set-pastedata "${t%.}" || echo CUA_PASTE_FAILED'
                output = await self.send_guarded(screen, node, True, "clipboard", setup, command, payload)
                if output.strip() == "Pasteboard text set successfully.":
                    self.steps.append("clipboard")
                    return await self.send_input(screen, key_event("ctrl+v"), "text", node, keyboard=True)
                if not output.rstrip().endswith("CUA_PASTE_FAILED"):
                    raise self.device.hdc.failure("clipboard", "returned an unexpected reply", write=True)
                if "not supported" in output:
                    self.device.paste = False
                else:
                    self.steps.append("clipboardAttempt")
            # uinput may commit a prefix before reporting an unsupported character.
            # Limit this route to its tested key repertoire. Never retry sent text.
            keys = "text" in self.device.uinput and bool(re.fullmatch(r"[A-Za-z0-9_ ./@:-]+", text))
            await self.send_input(
                screen, 'text "${t%.}"', "text", node, keyboard=True, setup=setup, ascii_keys=keys, payload=payload
            )
