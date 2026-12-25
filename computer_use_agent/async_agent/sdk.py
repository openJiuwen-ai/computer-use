"""Visible AX observation and a single owner of foreground input."""

from __future__ import annotations

import asyncio
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from .common import pack

INPUT_MODE = "foreground"

CHAT_SCOPES = {"desktop", "window"}


class ScopeError(RuntimeError):
    effect = "none"


class ToolError(RuntimeError):
    def __init__(self, reason, *, code, effect="none", activation=None):
        super().__init__(reason)
        self.code = code
        self.effect = effect
        self.activation = activation


def stamp():
    return time.perf_counter_ns()


def ms(start):
    return (stamp() - start) / 1e6


def foreground_connection():
    """Create a separate foreground SDK session for the calling worker."""
    from computer_use import Computer

    return Computer(allow_global_input=True, input_mode=INPUT_MODE)


@dataclass(frozen=True)
class Target:
    idx: int
    role: str
    label: tuple[str, ...]
    rect: tuple[int, ...]
    enabled: bool
    focus: bool
    selected: bool
    selection: tuple
    anchor: object = field(default=None, kw_only=True, repr=False, compare=False)

    @property
    def point(self):
        x, y, w, h = self.rect
        return x + w // 2, y + h // 2

    @property
    def key(self):
        return self.role, self.label, self.rect, self.enabled


@dataclass(frozen=True)
class View:
    text: str
    targets: dict[int, Target]
    window: tuple
    read_ms: float
    work_us: int
    count: int
    interactive: bool = False
    picture: object = field(default=None, kw_only=True, repr=False, compare=False)
    image_timing: dict | None = field(default=None, kw_only=True, compare=False)

    @property
    def signature(self):
        key = self.text, self.window, tuple(t.rect for t in self.targets.values())
        if self.picture:
            return (*key, self.picture.checksum, pack(self.picture.geometry))
        return key

    def by_label(self, label):
        return [t for t in self.targets.values() if label in t.label]

    def by_ref(self, ref):
        return self.targets.get(ref)

    def locate(self, ref):
        """A pointer address belongs to the observation used to choose it."""
        if isinstance(ref, dict) and "pixel" in ref:
            if self.picture is None:
                raise ValueError("no screenshot in this decision observation")
            return self.picture.target(ref["pixel"])
        if isinstance(ref, list):
            if len(ref) > 2:
                for row in json.loads(self.text).get("controls", []):
                    meta = row[-1] if isinstance(row[-1], dict) else {}
                    if ref == row[: len(ref)] or ref == meta.get("xywh"):
                        return self.locate(row[0])
                raise ValueError("no matching control row or xywh in the decision view")
            if not self.window:
                raise ValueError("missing window origin for relative coordinates")
            x, y = ref
            return Target(
                0,
                "Point",
                (),
                (self.window[0] + x, self.window[1] + y, 1, 1),
                True,
                False,
                False,
                (),
            )
        if isinstance(ref, str):
            matches = self.by_label(ref)
            if matches:
                if len({t.point for t in matches}) == 1:
                    return matches[0]
                buttons = [t for t in matches if t.role == "Button"]
                if len(buttons) == 1 and all(t.role in {"StaticText", "Button"} for t in matches):
                    return buttons[0]
                raise ValueError(f"ambiguous label {ref!r}, matching references: {[t.idx for t in matches]}")
            number = re.fullmatch(r"(?:ref\s*:\s*)?(\d+)", ref.strip(), re.IGNORECASE)
            if not number:
                raise ValueError(f"missing label {ref!r} in this observation")
            ref = int(number.group(1))
        target = self.by_ref(ref)
        if target is None:
            raise ValueError(f"missing reference {ref} in this observation")
        return target


def safe_key(key):
    return (
        key.lower()
        .replace("command+", "cmd+")
        .replace("option+", "alt+")
        .replace("control+", "ctrl+")
        .replace("return", "enter")
    )


class Device:
    """One foreground input lane and an independent observation connection."""

    def __init__(self, scope, *, app=None, title="", observation="hybrid"):
        if scope not in CHAT_SCOPES or observation not in ("ax", "hybrid"):
            raise ValueError("Expected desktop/window and ax/hybrid")
        if scope == "window" and not (app and title):
            raise ValueError("Window scope requires an app and exact window title")
        self.scope, self.app, self.title, self.observation = scope, app, title, observation
        self.computer = self.reader = self.display = None
        self.input = ThreadPoolExecutor(max_workers=1, thread_name_prefix="input")
        self.observer = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ax")
        self.revoked = threading.Event()
        self.guard = threading.Lock()
        self.catalog = None
        self.open_refs = {}
        self.initial_error = None
        self.acquisition = {}

    async def _on(self, pool, fn, *args):
        return await asyncio.get_running_loop().run_in_executor(pool, fn, *args)

    async def __aenter__(self):
        from .sdk_surface import SDKReader

        try:
            start = stamp()
            self.computer = await self._on(self.input, foreground_connection)
            self.acquisition["sdkMs"] = ms(start)
            select = stamp()
            self.reader = await self._on(self.observer, SDKReader, self.scope, self.app, self.title)
            self.reader.window_lookup = True
            self.reader.prefer_diff = True
            self.acquisition.update(
                selection="computer_use", observer="App.read", observerInputMode=INPUT_MODE, sdkReads=self.reader.reads
            )
            if self.observation == "hybrid":
                if self.scope == "desktop":
                    from .vision import Display

                    self.display = Display(jpeg=True)
                    self.acquisition.update(observer="Computer.watch", hybrid="paired foreground AX and display")
                else:
                    self.acquisition["observer"] = "App.read (window image)"
            try:
                await self._on(self.observer, self.reader.start)
                if self.scope == "window" and self.reader.bound:
                    await self._on(self.input, self.reader.bind_inputs, self.computer)
            except Exception as exc:  # noqa: BLE001 - preserve the original SDK failure for the reader
                self.initial_error = exc
            self.acquisition["selectionMs"] = ms(select)
        except BaseException:
            await self.__aexit__(None, None, None)
            raise
        return self

    async def __aexit__(self, *args):
        self.revoked.set()
        try:
            if self.display:
                await self.display.close()
        finally:
            try:
                if self.computer is not None:
                    await self._on(self.input, self.computer.close)
            finally:
                try:
                    if self.reader:
                        await self._on(self.observer, self.reader.close)
                finally:
                    self.input.shutdown(wait=True)
                    self.observer.shutdown(wait=True)

    async def read(self):
        if self.initial_error is not None:
            exc, self.initial_error = self.initial_error, None
            raise exc
        if self.display:
            return await self.display.read(self)
        if self.observation == "hybrid":
            from .vision import window_view

            return await self._on(self.observer, window_view, self.reader, True, True)
        return await self._on(self.observer, self.reader.read)

    def _apps(self):
        apps = list(self.computer.list_apps())
        self.catalog = apps
        return apps

    def _labels(self, app):
        return tuple(
            dict.fromkeys(
                filter(
                    None,
                    (
                        app.display_name,
                        *app.aliases,
                        app.identifier or str(app.id),
                    ),
                )
            )
        )

    def _app_row(self, app):
        ref = f"@app:{app.id}"
        self.open_refs[ref] = (app, None)
        row = {
            "name": app.display_name,
            "id": app.identifier or str(app.id),
            "appRef": ref,
            "running": app.is_running,
            "windowCount": app.visible_window_count,
        }
        aliases = [s for s in self._labels(app) if s not in (app.display_name, row["id"])]
        if aliases:
            row["aliases"] = aliases
        return row

    def _windows(self, apps):
        # One SDK query can contain several owners, including unrelated apps
        # with the same display name. Never distribute all titles to every owner.
        listings = {}
        for name in dict.fromkeys(a.display_name for a in apps):
            listings[name] = self.computer.list_windows(app_name=name)
        groups = []
        for app in apps:
            listing = listings[app.display_name]
            owned = [w for w in listing.windows if w.app_id == app.id]
            groups.append((app, owned, listing.stop_reasons))
        return groups

    def _window_row(self, app, windows, partial):
        # Publish only references in an actual tool result. A directory read
        # used internally to choose an activation grants no other references.
        row = self._app_row(app)
        row["windows"] = []
        for window in windows:
            ref = f"@window:{window.window_ref}"
            self.open_refs[ref] = (app, window.window_ref)
            row["windows"].append({"ref": ref, "title": window.title})
        if partial:
            row["partial"] = list(partial)
        return row

    def _lookup(self, cmd):
        query = cmd.get("query", "").casefold()
        apps = [
            a
            for a in self._apps()
            if not query or query == f"@app:{a.id}" or any(query in s.casefold() for s in self._labels(a))
        ]
        if cmd["op"] == "list_apps":
            return [self._app_row(a) for a in apps]
        groups = self._windows([a for a in apps if a.is_running and (query or a.visible_window_count)])
        return [self._window_row(app, windows, partial) for app, windows, partial in groups if windows or partial]

    async def lookup(self, cmd):
        return await self._on(self.input, self._lookup, cmd)

    def _show_observed(self, cmd, view, gate, started):
        # This reference came from App.read, not the input worker's catalogue.
        # Use its originating connection just as for an explicit window focus.
        ref = cmd["window"]
        app = json.loads(view.text)["app"]
        if self.scope != "desktop" or ref not in getattr(view, "window_refs", ()):
            raise ToolError(
                f"window={ref} is not a window in the decision tree. "
                "list_windows returns separate references for open.",
                code="unknown_reference",
            )
        if "app" in cmd and cmd["app"].casefold() != app.casefold():
            raise ToolError(
                f"window={ref} belongs to the observed application {app!r}. "
                "Use the exact displayed application name or the window alone.",
                code="ambiguous_app",
            )
        if self.revoked.is_set() or not gate():
            raise ScopeError("revoked")
        begin = stamp()
        if started is not None:
            started(begin)
        binding = {
            "name": app,
            "windowRef": f"window={ref}",
            "method": "Computer.show_window",
        }
        try:
            result = self.reader.computer.show_window(window=ref)
        except Exception as exc:
            raise ToolError(
                str(exc) or type(exc).__name__,
                code=getattr(exc, "code", None) or type(exc).__name__,
                effect=getattr(exc, "effect", None) or "unknown",
                activation=binding,
            ) from exc
        return (
            {
                "status": result.status,
                "observation": result.observation_status,
                "method": binding["method"],
                "activation": binding,
            },
            begin,
            stamp(),
        )

    async def show_observed(self, cmd, view, gate, started=None):
        try:
            return await self._on(self.observer, self._show_observed, cmd, view, gate, started)
        finally:
            if self.display:
                self.display.last_input = time.time()

    def _resolve_app(self, name, alternate=None, *, allow_lookup=False):
        def matches(apps, query):
            return {
                a.identifier or a.id for a in apps if any(query.casefold() == s.casefold() for s in self._labels(a))
            }

        found = matches(self.catalog or (), name) or matches(self._apps(), name)
        if not found and alternate:
            # Same catalog, before any SDK input. Never retry a launch.
            name = alternate
            found = matches(self.catalog, name)
        if not found and allow_lookup:
            # A string selector lets the SDK check localized aliases not
            # published by the unfiltered catalog. No input has been sent.
            return None
        if not found:
            raise ToolError(
                f"No installed application matched {name!r}. Use one exact name, alias or identifier from list_apps.",
                code="app_not_found",
            )
        if len(found) > 1:
            raise ToolError(
                f"Multiple matches for {name!r}: {sorted(found, key=str)}",
                code="ambiguous_app",
                activation={"candidates": [self._app_row(a) for a in self.catalog if (a.identifier or a.id) in found]},
            )
        return found.pop()

    def _binding(self, name, alternate):
        if name.startswith(("@app:", "@window:")):
            if name not in self.open_refs:
                raise ToolError(
                    f"No input reference {name!r} was listed in this turn.",
                    code="unknown_reference",
                )
            info, window = self.open_refs[name]
            if window is not None:
                return info, window
            owners = [info]
        else:
            bundle = self._resolve_app(name, alternate, allow_lookup=True)
            matches = [a for a in self.catalog if (a.identifier or a.id) == bundle]
            owners = [a for a in matches if a.is_running] or matches
        if not owners:
            return None, None  # Let the SDK check an unpublished localized name.
        if len(owners) == 1:
            info = owners[0]
            if not (self.demand_reads and info.is_running and info.visible_window_count == 1):
                return info, None
        if owners[0].is_running:
            groups = self._windows(sorted(owners, key=lambda app: app.id))
            windows = [(app, w.window_ref) for app, owned, _ in groups for w in owned]
            if len(windows) == 1 and not any(partial for _, _, partial in groups):
                return windows[0]
            if len(owners) == 1:
                return owners[0], None
            rows = [self._window_row(*group) for group in groups]
        else:
            rows = [self._app_row(a) for a in owners]
        raise ToolError(
            f"{name!r} resolves to multiple applications without one unambiguous "
            "window. Names and bundle IDs do not select an instance. "
            "Reopening requires a unique running target for the installation.",
            code="ambiguous_app",
            activation={"candidates": rows},
        )

    def _activate(self, name, gate, started, alternate=None):
        try:
            info, window = self._binding(name, alternate)
        finally:
            # A later open by name needs current membership, even after failure.
            self.catalog = None
        if self.revoked.is_set() or not gate():
            raise ScopeError("revoked")
        begin = stamp()
        if started is not None:
            started(begin)
        binding = self._app_row(info) if info else {"selector": alternate or name}
        try:
            status = self._open_target(info, window, binding)
        except Exception as exc:
            raise ToolError(
                str(exc) or type(exc).__name__,
                code=getattr(exc, "code", None) or type(exc).__name__,
                effect=getattr(exc, "effect", None) or "unknown",
                activation=binding,
            ) from exc
        if info:
            status["application"] = info.identifier or info.id
        status["activation"] = binding
        return status, begin, stamp()

    def _open_target(self, info, window, binding):
        if window is not None:
            binding.update(method="Computer.show_window", windowRef=f"@window:{window}")
            self.open_refs[binding["windowRef"]] = (info, window)
            shown = self.computer.show_window(window=window)
            return {
                "status": shown.status,
                "observation": shown.observation_status,
                "method": binding["method"],
            }
        # Foreground-mode App.read requests activation through the SDK. Do not
        # retry a failed launch through a shell command or a different transport.
        selector = info.id if info else binding["selector"]
        app = self.computer.app(selector)
        if info and info.is_running and info.visible_window_count == 0:
            binding["method"] = "App.reopen"
            result = app.reopen()
            binding["reopen"] = result.status
            if result.status not in {"verified", "dispatched"}:
                return {
                    "status": result.status,
                    "observation": result.observation_status,
                }
        binding["method"] = "App.read"
        self.acquisition["activationReads"] = self.acquisition.get("activationReads", 0) + 1
        try:
            app.read(view="tree", visual="never")
        except Exception as exc:
            if binding.get("reopen") == "dispatched":
                return {
                    "status": "dispatched",
                    "observation": "unavailable",
                    "observation_error": str(exc),
                    "method": "App.reopen",
                }
            if info or getattr(exc, "code", None) != "element_not_found":
                raise
            raise ToolError(
                f"No exact name, alias or identifier in list_apps for {selector!r}. "
                f"The SDK also checked the selector and reported: {exc}",
                code=exc.code,
                effect=getattr(exc, "effect", "unknown"),
            ) from exc
        return {
            "status": "dispatched",
            "observation": "available",
            "method": "App.read",
            **({} if info else {"selector": selector}),
        }

    def _issue(self, cmd, target, gate, started):
        from computer_use import ClickOption

        op = cmd["op"]
        c = self.computer
        if op == "key":
            key = safe_key(cmd["key"])
        if op == "open" and self.scope == "desktop":
            return self._activate(cmd["app"], gate, started, cmd.get("alternate"))
        explicit_focus = self.scope == "window" and op == "focus_window"
        # Only the window explicitly selected by the user is in scope.
        if (
            self.scope == "window"
            and not explicit_focus
            # The bound SDK image point is local to its original screenshot.
            # Only raw global points use the AX screen rectangle.
            and not self.reader.selected(target.point if target and target.anchor is None else None)
        ):
            raise ScopeError("outside the selected window")
        with self.guard:
            if self.revoked.is_set() or not gate():
                raise ScopeError("revoked")
            begin = stamp()
        if started is not None:
            started(begin)
        if explicit_focus:
            reply = self.reader.focus()
            return (
                {
                    "status": reply.status,
                    "observation": reply.observation_status,
                    "method": "Computer.show_window",
                },
                begin,
                stamp(),
            )
        if op == "click" and target.anchor is not None:
            # A window screenshot Target belongs to its originating SDK session.
            # This is still the single foreground input queue.
            r = self.reader.computer.click(target=target.anchor.at(target.point))
        elif op in ("click", "double"):
            r = c.click(
                at=target.point,
                options=ClickOption(button=cmd.get("button", "left"), count=2 if op == "double" else 1),
            )
        elif op == "scroll":
            r = c.scroll(cmd["direction"], at=target.point, pages=1)
        elif op == "type":
            s = cmd["text"]
            paste = bool(cmd.get("via")) or any(t in s for t in "\r\n\t")
            r = c.paste(s) if paste else c.type_text(s)
        elif op == "key":
            # Bare shifted symbols are not physical key names in this SDK. Use
            # the requested glyph directly, without assuming a US keyboard.
            r = c.type_text(key) if key in {"+", "*", "(", ")"} else c.press_key(key)
        else:
            raise ValueError("unexpected op")
        end = stamp()
        result = {"status": r.status, "observation": r.observation_status}
        if getattr(r, "observation_error", None):
            result["observation_error"] = str(r.observation_error)
        if op == "type":
            result["text_channel"] = "paste" if paste else "type_text"
            if getattr(r, "impact", None):
                result["clipboard_restoration"] = [
                    attempt.actual.clipboard_restoration for attempt in r.impact.attempts if attempt.actual
                ]
        if target is not None:
            result["point"] = target.point
        result["semantic"] = False
        if getattr(r, "impact", None):
            result["input_transports"] = sorted(
                {
                    effect.transport
                    for attempt in r.impact.attempts
                    if attempt.actual
                    for effect in attempt.actual.effects
                    if effect.stage == "input"
                }
            )
        return result, begin, end

    async def issue(self, cmd, target, gate, started=None):
        def dispatch():
            # A foreground App.read can raise its target after an open on the
            # input connection. Finish the old observation before switching,
            # then let the next read resolve the new front app. Window image
            # targets also require exclusive access to the reader connection.
            switching = self.scope == "desktop" and cmd["op"] == "open"
            if switching or (target is not None and target.anchor is not None):
                with self.reader.lock:
                    return self._issue(cmd, target, gate, started)
            return self._issue(cmd, target, gate, started)

        try:
            result = await self._on(self.input, dispatch)
        except Exception:
            # The effect of a failed SDK call can be unknown. Invalidate an
            # overlapping observation without replaying the request.
            if self.display:
                self.display.last_input = time.time()
            raise
        if self.display:
            self.display.last_input = time.time()
        return result
