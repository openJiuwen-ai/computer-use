# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Synchronous lowering of individual short commands to the existing desktop SDK."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.identity import FrozenRecord
from computer_use.interaction.read.views.notices import notice_feedback, notice_input, notice_read
from computer_use.session.operations import host_cancelled
from computer_use.session.results import display_read_results, displayed_read
from computer_use.types import ClickOption

from .bindings import (
    PublishedNumbers,
    Scope,
    capture_scopes,
    element_binding,
    focused_element,
    short_label,
    target_snapshot,
    windowless,
)
from .dates import date_for_editor
from .options import OptionList
from .protocol import Command, DataRef, Target
from .replacement import editor_selection, replacement_shortcut


@dataclass(frozen=True)
class _Binding:
    scope: Scope | None
    element: object = None
    point: object = None

    @property
    def address(self):
        return self.point if self.point is not None else self.element


def _after_action(error, receipt):
    """Keep an already accepted first action when a later operation fails."""
    error.effect = "partial"
    if error.action_receipt is None:
        error.action_receipt = receipt
    elif receipt.get("op") == "key":
        error.action_receipt = {**error.action_receipt, "selection": receipt}


def _observed(target):
    return {"status": "observed", "target": target, "observed": True}


@displayed_read
def _instance_windows(computer, name, app_id):
    """list_windows accepts a name, which can be shared by several running instances."""
    with display_read_results(lambda _: None):
        catalogue = computer.list_windows(app_name=name)
    rows = tuple(item for item in catalogue.windows if item.app_id == app_id)
    lines = [str(item) for item in rows] or [f"No visible windows observed for @{app_id}."]
    return FrozenRecord(
        {"windows": rows, "stop_reasons": catalogue.stop_reasons},
        display="\n".join((*lines, *catalogue.stop_reasons)),
    )


def _complete_text(element):
    page = element.read_text(length=16384)
    total, parts = page.total, [page.text]
    while page.next is not None:
        page = element.read_text(cursor=page.next, length=16384)
        parts.append(page.text)
    value = "".join(parts)
    if len(value) != total:
        raise local_failure("The element did not return its complete text.", "observation_incomplete")
    return value


def _sleep(milliseconds):
    deadline = time.monotonic() + milliseconds / 1000
    while True:
        if host_cancelled():
            raise asyncio.CancelledError()
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return {"status": "waited", "milliseconds": milliseconds}
        time.sleep(min(0.025, remaining))


def _button_pending(element, observation):
    """Only the clicked button can justify waiting for a transition."""
    target = element_binding(element)
    snapshot = target_snapshot(observation, target)
    if snapshot is None:
        return False
    node = snapshot.capture.node_view(target.node, ("role", "states")) or {}
    states = node.get("states") or {}
    return node.get("role") == "button" and (states.get("enabled") is False or states.get("busy") is True)


@displayed_read
def _click_view(scope, view, element, clicked_at):
    """Publish a single paired view. Re-sample only while the clicked button is unavailable."""
    with display_read_results(lambda _: None):
        observation = scope.app.read(view=view, window=scope.window)
        for delay in (150, 300):
            if time.monotonic() - clicked_at + delay / 1000 > 0.75 or not _button_pending(element, observation):
                break
            _sleep(delay)
            observation = scope.app.read(view=view, window=scope.window)
        return observation


class CommandExecutor:
    """Single-worker task state. The caller owns the Computer, scheduler and cancellation scope."""

    def __init__(self, computer, *, app=None, window=None, view="both", allow_global_input=False):
        if window is not None and app is None:
            raise ValueError("A window needs its owning application")
        self.computer = computer
        self._initial = Scope(app, computer.app(app), window) if app is not None else None
        self._view = view
        self._allow_global_input = allow_global_input is True
        # Both construction and task changes use the same initial state.
        self._current: Scope | None
        self._visible: Scope | None
        self._observation_scope: Scope | None
        self._numbers: PublishedNumbers
        self._windows: dict[int, Scope]
        self._read_scopes: set[Scope]
        self._foreground: Scope | None
        self._desktop_image: bool
        self._desktop_anchor: object | None
        self._last_element: _Binding | None
        self._last_point: _Binding | None
        self._last_click: tuple[object, float] | None
        self._notice_baseline: object | None
        self._input_pending: bool
        self._stream: _Binding | None
        self.reset()

    def reset(self):
        """Drop task-local objects and text without closing the caller's session."""
        self._values = {}
        self.clear_targets()

    def clear_targets(self):
        """Discard UI bindings while awaiting clarification within the same task."""
        self._current = self._initial
        self._visible = self._current
        self._observation_scope = self._current
        self._numbers = PublishedNumbers()
        self._windows = {}
        if self._initial and self._initial.window is not None:
            self._windows[self._initial.window] = self._initial
        self._read_scopes = set()
        self._foreground = None
        self._desktop_image = False
        self._desktop_anchor = None
        self._last_element = self._last_point = self._last_click = None
        self._notice_baseline = None
        self._input_pending = False
        self.abort_stream()

    def bind_text(self, text: str) -> DataRef:
        """Give caller-supplied text a free task variable without parsing or dispatching it."""
        index = 1
        while index in self._values:
            index += 1
        self._values[index] = text
        return DataRef(index)

    def has_published_control(self, number: int) -> bool:
        """Check the latest displayed number space without resolving or interacting with a target."""
        return self._numbers.target_kind(number) == "ref"

    def abort_stream(self):
        """End an interrupted stream without replaying or undoing any delivered input."""
        self._stream = None

    def observe(self):
        """Display and return the SDK observation of the current scope."""
        scope, self._observation_scope = self._observation_scope, self._current
        before = self._notice_baseline if self._input_pending and scope and scope.window is None else None
        self._input_pending = False
        with notice_feedback(before):
            return self._read(scope, self._view, click=self._last_click)

    def _receipt(self, result, *, scope=None):
        """Preserve the dispatch evidence without resolving a deferred observation."""
        scope = scope or self._observation_scope
        if scope and self._view != "image":
            before = self._notice_baseline if self._visible and self._visible.app is scope.app else None
            notice_input(scope.app, before)
        return {"status": result.status, "target": result.target, "detail": result.detail}

    def _read(self, scope, view, *, display=True, click=None):
        if scope is None:
            observation = self.computer.read(view=view)
        else:
            if click and view != "image":
                observation = _click_view(scope, view, *click)
            else:
                observation = scope.app.read(view=view, window=scope.window)
            if view != "image":
                self._read_scopes.add(scope)
        app = scope.app if scope and view != "image" else None
        current = notice_read(observation, app, display=display)
        if display:
            self._notice_baseline = current
            self._input_pending = False
            windows = {}
            foreground = capture_scopes(observation, scope, self.computer, windows)
            self._windows.update(windows)
            if scope is None:
                self._desktop_image = observation.screenshot is not None
                self._desktop_anchor = None
                self._foreground = foreground
                self._numbers.desktop(observation, windows)
            else:
                self._numbers.tree(observation, scope)
            self._visible = scope
        return observation

    def _scope(self, target):
        if target is None:
            return self._current
        if target.kind == "app":
            if isinstance(target.value, int):
                name = self._numbers.app_name(target.value)
                return Scope(name, self.computer.app(target.value), app_id=target.value)
            if self._current and target.value == self._current.name and self._current.window is None:
                return self._current
            return Scope(target.value, self.computer.app(target.value))
        if target.kind == "window":
            if target.value in self._windows:
                return self._windows[target.value]
            if self._current:
                # The SDK checks that a previously delivered window actually belongs to this app.
                return Scope(self._current.name, self._current.app, target.value)
        raise local_failure('Unknown window. Use windows@"App" first.', "stale_target")

    def _current_foreground(self):
        # A private desktop sample identifies the owner only. Its pixels and window numbers
        # have never been shown to the caller and must not become command targets.
        if self._foreground is None and self._initial is None and self._view != "tree":
            self._desktop_image = self._desktop_anchor is not None
            with display_read_results(lambda _result: None):
                desktop = self.computer.read(view="image")
            self._foreground = capture_scopes(desktop, None, self.computer, None)
            self._read_scopes.discard(self._foreground)
        return self._foreground

    def _app_scope(self, scope):
        scope = scope or self._current_foreground()
        if scope is None:
            raise local_failure('Select an application with open@"App" first.', "input_unavailable")
        return scope

    def _prepare(self, scope):
        # Name resolution on a new scope needs an initial AX root. Do not change the model's image.
        if scope not in self._read_scopes:
            with display_read_results(lambda _result: None):
                self._read(scope, "tree", display=False)

    def _catalogue(self, selector):
        if isinstance(selector, int):
            name = self._numbers.app_name(selector)
            catalogue = _instance_windows(self.computer, name, selector)
        else:
            name = selector
            catalogue = self.computer.list_windows(app_name=name)
        for item in catalogue.windows:
            self._numbers.apps[item.app_id] = name
            self._windows[item.window_ref] = Scope(name, self.computer.app(item.app_id), item.window_ref, item.app_id)
        self._numbers.windows(item.window_ref for item in catalogue.windows)
        return catalogue.windows

    def _application(self, name):
        with display_read_results(lambda _result: None):
            apps = self.computer.list_apps()
        key = name.casefold()
        matches = [item for item in apps if item.display_name.casefold() == key]
        if not matches:
            matches = [
                item
                for item in apps
                if any(alias and alias.casefold() == key for alias in (*item.aliases, item.identifier))
            ]
        if len(matches) > 1:
            raise local_failure(f"Multiple applications match {name!r}.", "ambiguous_target")
        if not matches:
            raise local_failure(f"No control or application called {name!r}.", "element_not_found")
        return Scope(matches[0].display_name, self.computer.app(matches[0].id))

    def _open_scope(self, scope):
        state = self._read(scope, self._view)
        self._current = scope
        self._observation_scope = scope
        if scope.window is None and windowless(state):
            receipt = self._receipt(scope.app.reopen())
            try:
                self._read(scope, self._view)
            except ComputerUseError as error:
                _after_action(error, receipt)
                raise
            return {**receipt, "observed": True}
        return _observed(scope.label)

    def _named(self, scope, name, *, timeout_ms=3000):
        self._prepare(scope)
        return scope.app.element(name, window=scope.window, fresh=True, timeout_ms=timeout_ms)

    def _open_literal(self, scope, command):
        name = command.target.value
        scope = scope or self._current_foreground()
        if scope is not None:
            self._prepare(scope)
            try:
                element = scope.app.element(name, window=scope.window, fresh=True, timeout_ms=3000)
            except ComputerUseError as error:
                if error.code != "element_not_found" or error.effect != "none":
                    raise
            else:
                return self._apply(command, _Binding(scope, element=element))
        return self._open_scope(self._application(name))

    def _url(self, scope, url):
        """Use only an exposed browser address bar. A dispatched shortcut does not prove focus."""
        if scope is None:
            raise local_failure("Select the browser application first.", "unsupported_operation")
        for name in (
            "地址和搜索栏",
            "地址栏和搜索栏",
            "地址栏",
            "智能搜索栏",
            "搜索或输入网站名称",
            "Address and search bar",
            "Address bar",
            "Smart Search Field",
            "Search or enter website name",
        ):
            path = [{"role": "toolbar"}, {"name": name}]
            try:
                field = self._named(scope, path, timeout_ms=0)
                break
            except ComputerUseError as error:
                if error.code != "element_not_found" or error.effect != "none":
                    raise
        else:
            raise local_failure("This window has no identifiable browser address bar.", "unsupported_operation")
        entry = self._receipt(field.type_text(url, replace=True))
        try:
            submit = self._receipt(field.press_key("Enter"))
        except ComputerUseError as error:
            _after_action(error, entry)
            raise
        self._last_element = _Binding(scope, element=field)
        return {**submit, "entry": entry}

    def _bind(self, scope, target, *, explicit=False):
        if target is None:
            return _Binding(self._app_scope(scope))
        if not explicit and target.kind in ("ref", "point"):
            # A one-off scoped observation can show a different window than the keyboard context.
            if target.kind == "ref":
                self._numbers.check_control(target.value)
            scope = self._visible
        if target.kind in ("same", "last_point"):
            saved = self._last_element if target.kind == "same" else self._last_point
            if saved is None or explicit and scope != saved.scope:
                raise local_failure("No matching previous target in this scope.", "stale_target")
            return saved
        if target.kind != "point":
            scope = self._app_scope(scope)
        # Lookup itself can fail before an element or screenshot point has been bound.
        self._observation_scope = scope
        if target.kind == "point":
            if scope is not None:
                return _Binding(scope, point=scope.app.point(target.value, window=scope.window))
            if not self._allow_global_input:
                raise local_failure("Desktop points require explicit global input permission.", "permission_required")
            if not self._desktop_image:
                raise local_failure("Read a desktop screenshot before addressing it.", "stale_target")
            if self._desktop_anchor is None:
                self._desktop_anchor = self.computer.point(target.value)
                return _Binding(None, point=self._desktop_anchor)
            return _Binding(None, point=self._desktop_anchor.at(target.value))
        if target.kind == "ref":
            return _Binding(scope, element=scope.app.element(target.value, window=scope.window))
        if target.kind == "name":
            return _Binding(scope, element=self._named(scope, target.value))
        raise local_failure("Expected a single element or screenshot point.")

    def execute(self, command: Command) -> dict:
        """Run one action. Exceptions preserve SDK error codes, effects and partial progress."""
        if command.repeat != 1:
            raise local_failure("Expand repeats before executing.")
        if command.op == "memo":
            # No desktop effect. Keep the prior action's pending view and target bindings.
            return {"status": "saved", "saved": self.bind_text(command.value).index}
        previous_click, self._last_click = self._last_click, None
        self._observation_scope = self._current
        if command.op in ("type_part", "type_end"):
            return self._stream_input(command)
        self.abort_stream()
        if command.target and command.target.kind == "number":
            command = self._numbers.resolve(command)
        op, target = command.op, command.target
        if op == "apps":
            apps = self.computer.list_apps()
            self._numbers.directory({item.id: item.display_name for item in apps})
            return _observed("apps")
        if op == "windows":
            if target:
                selector = target.value
            else:
                scope = self._app_scope(self._current)
                selector = scope.app_id if scope.app_id is not None else scope.name
            self._catalogue(selector)
            return _observed(selector)
        if op == "wait" and target is None:
            self._last_click = previous_click
            return _sleep(command.value)
        if op == "open" and target.kind in ("app", "window"):
            return self._open_scope(self._scope(target))
        if op == "close":
            # An arbitrary point or element is not evidence of a window close affordance.
            if not target or target.kind not in ("app", "window"):
                raise local_failure("Use close@wN for a window or click[ID] for a control.")
            return self._close(target)
        scope = self._scope(command.scope)
        if op == "read" and target is None:
            self._read(scope, self._view)
            return _observed(scope.label if scope else "desktop")
        if op == "open" and target.kind == "literal":
            return self._open_literal(scope, command)
        if op == "open" and target.kind == "url":
            self._observation_scope = scope
            return self._url(scope, target.value)
        binding = self._bind(scope, target, explicit=command.scope is not None)
        return self._apply(command, binding, previous_click=previous_click)

    def _close(self, target):
        if target.kind == "app":
            items = self._catalogue(target.value)
            if len(items) != 1:
                raise local_failure("Specify exactly one window with close@wN.", "ambiguous_target")
            target = Target("window", items[0].window_ref)
        scope = self._scope(target)
        result = scope.app.close_window(scope.window)
        if result.window_lifecycle == "closed":
            self._windows.pop(scope.window, None)
            self._numbers.discard_window(scope.window)
            if self._current and self._current.window == scope.window:
                self._current = None
            if self._visible and self._visible.window == scope.window:
                self._visible = self._current
        self._observation_scope = self._current if result.window_lifecycle == "closed" else scope
        return {**self._receipt(result, scope=scope), "window_lifecycle": result.window_lifecycle}

    def _apply(self, command, binding, *, previous_click=None):
        op = command.op
        # A failed action or malformed suffix still needs this view. Keep the keyboard scope unchanged.
        self._observation_scope = binding.scope
        if op not in ("read", "wait"):
            self._input_pending = True
        if binding.scope is None:
            # Even a partial desktop click can change the receiver of the next keyboard action.
            self._foreground = None
        if binding.element is None and op in ("read", "wait", "check", "uncheck", "select", "fill"):
            raise local_failure(f"{op} requires an element.")
        label = None
        if op == "select" and command.value is not None:
            label = short_label(command.value)
        elif binding.element is not None and op not in ("read", "wait", "type_part"):
            label = self._numbers.label(binding.element)
        if op == "read":
            result = self._read_element(binding.element, command.save)
            if command.save is None:
                self._visible = binding.scope
        elif op == "wait":
            if command.target.kind != "name":
                with display_read_results(lambda _result: None):
                    binding.element.read()
            result = {"status": "verified", "target": command.target.value}
        elif op == "select" and command.value is not None:
            result = self._select_option(binding, command.value, previous_click)
        elif op in ("open", "check", "uncheck", "select") and binding.element is not None:
            result = self._stateful(op, binding.element)
        elif op in ("click", "double", "right", "open"):
            result = self._click(op, binding)
            if op == "click" and binding.element is not None:
                self._last_click = binding.element, time.monotonic()
        elif op == "scroll":
            result = self._scroll(binding, *command.value)
        elif op == "drag":
            end = self._bind(binding.scope, command.value, explicit=True)
            result = self._drag(binding, end)
            binding = end
        elif op in ("type", "paste", "fill", "key", "type_part"):
            result = self._keyboard(op, binding, command.value)
        else:
            raise local_failure(f"Unsupported action or target for {op}.")
        if binding.element is not None:
            self._last_element = binding
        if binding.point is not None:
            self._last_point = binding
        if label:
            result["label"] = label
        return result

    def _read_element(self, element, save):
        if save is None:
            self._numbers.tree(element.read())
            return _observed("element")
        with display_read_results(lambda _result: None):
            value = _complete_text(element)
        self._values[save] = value
        return {"status": "read", "saved": save, "characters": len(value)}

    def _stream_input(self, command):
        if command.op == "type_end":
            if self._stream is not None and command.end == "observe":
                self._observation_scope = self._stream.scope
            self.abort_stream()
            return {"status": "ended"}
        try:
            if self._stream is None:
                scope = self._scope(command.scope)
                binding = self._bind(scope, command.target, explicit=command.scope is not None)
                if command.target is None:
                    binding = self._focused(binding.scope)
                self._stream = binding
            return self._apply(command, self._stream)
        except BaseException:
            self.abort_stream()
            raise

    def _focused(self, scope):
        with display_read_results(lambda _result: None):
            observation = self._read(scope, "tree", display=False)
        return _Binding(scope, element=focused_element(scope, observation))

    def _keyboard(self, op, binding, value):
        if isinstance(value, DataRef):
            if value.index not in self._values:
                raise local_failure(f"Undefined task value ${value.index}.")
            value = self._values[value.index]
        if binding.point is not None and (op != "key" or binding.scope is None):
            raise local_failure("Use an element or the current app focus for keyboard input.")
        receiver = binding.element
        kwargs = {}
        if receiver is None:
            receiver = binding.scope.app
            if binding.scope.window is None:
                self._prepare(binding.scope)
            kwargs["window"] = binding.scope.window
            if binding.point is not None:
                kwargs["at"] = binding.point
        if op == "key":
            return self._receipt(receiver.press_key(value, **kwargs))
        multiline = any(char in value for char in "\r\n\t\u2028\u2029")
        if op == "fill" and multiline and (shortcut := replacement_shortcut(receiver, value)):
            return self._replace_by_paste(receiver, value, shortcut)
        if binding.element is not None and op in ("fill", "type"):
            date_text = date_for_editor(receiver, value)
            if date_text is not None or op == "fill":
                return self._receipt(receiver.type_text(date_text if date_text is not None else value, replace=True))
        if op == "paste" or multiline:
            return self._receipt(receiver.paste(value, **kwargs))
        return self._receipt(receiver.type_text(value, **kwargs))

    def _replace_by_paste(self, element, value, shortcut):
        original, selected = editor_selection(element)
        if selected:
            return self._receipt(element.paste(value))
        selection = {"op": "key", **self._receipt(element.press_key(shortcut))}
        try:
            current, selected = editor_selection(element)
            if current != original or not selected:
                raise local_failure(
                    "Cannot confirm selection of the original text. No paste sent.", "input_unavailable"
                )
            result = self._receipt(element.paste(value))
        except ComputerUseError as error:
            _after_action(error, selection)
            raise
        except asyncio.CancelledError as error:
            if getattr(error, "input_failure", None) is None:
                error.input_failure = local_failure("Replacement interrupted after select all.", "cancelled")
            _after_action(error.input_failure, selection)
            raise
        except RuntimeError as error:
            failure = local_failure(str(error), "execution_failed")
            _after_action(failure, selection)
            raise failure from error
        return {**result, "selection": selection}

    def _option_tree(self, scope):
        with display_read_results(lambda _result: None):
            return self._read(scope, "tree", display=False)

    @staticmethod
    def _option_subtree(root, menu):
        # Foreground window reads may omit clipped children. Element.read can
        # expose the original row, letting the native click reveal that same row.
        try:
            with display_read_results(lambda _: None):
                observation = root.read(timeout_ms=1500)
        except ComputerUseError as error:
            if error.effect != "none" or error.code not in {"unsupported_operation", "observation_incomplete"}:
                raise
            return None
        return menu.subtree(root, observation)

    @staticmethod
    def _read_scrolled_options(menu, refresh, deadline):
        for delay in (40, 80, 160):
            _sleep(delay)
            current = refresh()
            menu.require_same_list(current)
            if menu.labels != current.labels or time.monotonic() >= deadline:
                break
        return current

    def _seek_option(self, scope, menu, label, refresh, scrolls):
        """Try the exact list subtree before moving an explicitly paged viewport."""
        if not menu.items or menu.contains(label):
            return menu
        root = menu.list_element(scope)
        if root is None:
            return menu
        deadline = time.monotonic() + 3
        subtree = self._option_subtree(root, menu)
        if subtree and subtree.contains(label):
            return subtree
        scrollable = subtree.scrollable() if subtree else None
        if scrollable is False or (scrollable is None and not menu.scrollable()):
            return menu
        direction = menu.direction(label)
        step = direction or "down"
        pages = 0.5
        visited = set()
        for _ in range(8):
            before = menu.labels
            if (step, before) in visited or time.monotonic() >= deadline:
                break
            visited.add((step, before))
            result = self._receipt(root.scroll(step, pages=pages))
            scrolls.append({**result, "direction": step, "pages": pages})
            menu = self._read_scrolled_options(menu, refresh, deadline)
            if menu.contains(label):
                return menu
            if menu.labels == before:
                if direction or step == "up":
                    break
                step = "up"
            elif direction and (preferred := menu.direction(label)) and preferred != step:
                # A wheel event can move further than the height of a small popup.
                step = preferred
                pages /= 2
        return menu

    def _select_option(self, binding, label, previous_click):
        opener, clicked_at = previous_click or (None, None)

        def options():
            return OptionList(self._option_tree(binding.scope), binding.element, opener)

        menu = options()
        opening = None
        scrolls = []
        if menu.current == label:
            return {"status": "verified", "target": label, "detail": "Control already displays this value"}
        if menu.can_open:
            opening = self._click("click", binding)
            opener, clicked_at = binding.element, time.monotonic()
        try:
            # The tree can expose rows before the popup starts accepting pointer events.
            if opening or menu.pending:
                remaining = menu.settle_ms - (time.monotonic() - clicked_at) * 1000
                if remaining > 0:
                    _sleep(remaining)
                if opening or remaining > 0:
                    menu = options()
            for delay in (80, 180):
                if menu.items:
                    break
                _sleep(delay)
                menu = options()
            menu = self._seek_option(binding.scope, menu, label, options, scrolls)
            option, token = menu.resolve(binding.scope, label)
            if option is None:
                result = {"status": "verified", "target": label, "detail": "Already selected"}
            else:
                result = self._receipt(option.click(observe=False))
        except ComputerUseError as error:
            if scrolls:
                prior = {**(error.action_receipt or scrolls[-1]), "scrolls": scrolls}
                error.action_receipt = {**prior, "opening": opening} if opening else prior
                error.effect = "partial"
            elif opening:
                if error.action_receipt is not None:
                    error.action_receipt = {**error.action_receipt, "opening": opening}
                _after_action(error, opening)
            raise
        if result["status"] == "dispatched":
            self._wait_option_change(binding.scope, menu, token)
        if scrolls:
            result = {**result, "scrolls": scrolls}
        return {**result, "opening": opening} if opening else result

    def _wait_option_change(self, scope, menu, token):
        """Let the normal feedback sample follow the transition without replaying the selection."""
        deadline = time.monotonic() + 0.30
        for delay in (40, 80, 120):
            if time.monotonic() + delay / 1000 > deadline:
                break
            _sleep(delay)
            try:
                if not menu.unchanged(self._option_tree(scope), token):
                    break
            except ComputerUseError:
                # A private sample is optional. The public read still reports its own result.
                break

    def _stateful(self, op, element):
        with display_read_results(lambda _result: None):
            state = element.state_in(element.read())
        if op == "open":
            satisfied = state.expansion == "expanded"
        elif op == "select":
            satisfied = state.selected is True
        else:
            if state.toggle not in ("on", "off"):
                raise local_failure(
                    "No definite on/off state. Read the control before clicking.", "observation_incomplete"
                )
            satisfied = (state.toggle == "on") == (op == "check")
        if satisfied:
            return {"status": "verified", "target": "element", "detail": "Already satisfied"}
        return self._receipt(element.click(observe=False))

    def _click(self, op, binding):
        args = {"double": (ClickOption(count=2),), "right": (ClickOption(button="right"),)}.get(op, ())
        if binding.element is not None:
            return self._receipt(binding.element.click(*args, observe=False))
        if binding.scope is None:
            return self._receipt(self.computer.click(*args, target=binding.point))
        scope = binding.scope
        return self._receipt(scope.app.click(*args, at=binding.point, window=scope.window, observe=False))

    def _scroll(self, binding, direction, pages):
        scope = binding.scope
        if binding.point is None:
            element = binding.element if binding.element is not None else self._focused(scope).element
            return self._receipt(element.scroll(direction, pages=pages))
        if scope is None:
            return self._receipt(self.computer.scroll(direction, target=binding.point, pages=pages))
        return self._receipt(scope.app.scroll(direction, at=binding.point, pages=pages, window=scope.window))

    def _drag(self, start, end):
        if start.scope != end.scope:
            raise local_failure("Drag endpoints must be in the same scope.", "outside_window_scope")
        if start.scope is None:
            return self._receipt(self.computer.drag(start.point, end.point))
        return self._receipt(start.scope.app.drag(start.address, end.address, window=start.scope.window))
