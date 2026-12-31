"""Bridge a synchronous desktop to the event loop. Only the foreground can submit inputs."""

import asyncio
import base64
import json
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import count

from computer_use.realtime_interface import MENU_SETTLE_MS, Observation

from computer_use_agent.turn_updates import turn_updates

from .archive import failure_details
from .commands import decode
from .targets import scroll_step
from .wait import changed, settle
from .windows import Windows


def _failure_evidence(value):
    """Snapshot optional SDK diagnostics without stringifying private exceptions."""
    try:
        encoded = json.dumps(value, default=lambda item: type(item).__name__, allow_nan=False, ensure_ascii=False)
        return json.loads(encoded.encode("utf-8"))
    except (TypeError, ValueError, RecursionError):
        return type(value).__name__


def _input_evidence(impact, op):
    # Older SDKs return nested mappings on failures. Public result objects also support attributes.
    def field(record, name):
        return record[name] if isinstance(record, Mapping) else getattr(record, name)

    actual = []
    for item in field(impact, "attempts"):
        step = field(item, "actual")
        if step is not None:
            actual.append(step)
    effects = (event for step in actual for event in field(step, "effects"))
    transports = {
        field(event, "transport") for event in effects
        if field(event, "stage") == "input" and field(event, "state") == "invoked"
    }
    if not all(isinstance(name, str) for name in transports):
        raise TypeError("Invalid input transport")
    evidence = {"input_transports": sorted(transports)}
    if op in {"type", "paste"}:
        evidence["clipboard_restoration"] = [field(step, "clipboard_restoration") for step in actual]
        if not all(isinstance(status, str) for status in evidence["clipboard_restoration"]):
            raise TypeError("Invalid clipboard status")
    return evidence


def has_menu(frame):
    # A closing menu can keep its own window after its items disappear.
    tree = frame.state().get("tree") or ""
    return re.search(r"(?m)^(?:[ \t]*\d+ menu item\b|Menu for (?:W\d+|window=\d+):)", tree)


def desktop_handles(port):
    return getattr(port, "scope", "desktop") == "desktop"


@dataclass(frozen=True)
class Frame:
    seq: int
    view: Observation
    image: str
    observed_ms: float
    windows: Windows | None = None
    web: dict | None = None

    def state(self, previous=None):
        if self.web is not None:
            return {"browser_action": self.web}
        state = self.view.state(after=previous.view) if previous and previous.web is None else self.view.state()
        # Keep native display geometry in the observation journal. Only the
        # decision image has coordinates the model should refer to.
        if "display" in state.get("screen", {}):
            state["screen"] = {k: state["screen"][k] for k in ("width", "height", "area", "accessibility")}
        return self.windows.project(self.view, state) if self.windows else state


class _DispatchGuard:
    """Cancellation during focus handoff must survive until the SDK's final check."""

    def __init__(self, cancelled, updates):
        self.cancelled = cancelled
        self.updates = updates
        self.aborted = False

    def is_set(self):
        if self.cancelled.is_set() or self.updates.blocked:
            self.aborted = True
        return self.aborted


class IncompleteCapture(RuntimeError):
    """Keep the rejected sample as a cursor only, never as a decision frame."""

    def __init__(self, view, reason):
        super().__init__("Incomplete Hybrid capture")
        self.view = view
        self.reason = reason


class Device:
    image_only_platforms = ("win32",)

    def __init__(self, port, journal, cancelled, *, window_ids=None, web=None):
        self.web = web
        self.cfg = port
        self.windows = Windows(window_ids or count(1)) if desktop_handles(port) else None
        self.port, self.journal, self.cancelled = port, journal, cancelled
        self.current = None
        self.issued = 0
        self.last_dispatch = None

    async def wait_scene(self, frame, *, final=False, raw=None):
        try:
            if frame.web is not None:
                level = await self.web.wait_scene(frame.web, final=final, raw=raw)
                if level == "pending":
                    self.journal.trace.event("scene_pending", frame=frame.seq)
                    # Never turn a scoped final check into an open-ended subscription.
                    level = await self.web.wait_scene(frame.web, final=final, raw=raw)
                    if final and level == "pending":
                        return True
                return level
            return await changed(self.port, frame, self.journal.trace.now, final=final)
        except Exception as exc:
            # Optional signal loss must not submit inputs or leak private device details.
            self.journal.trace.event("scene_unavailable", frame=frame.seq, error=type(exc).__name__)
            if final:
                raise RuntimeError("Scene verification failed before dispatch") from exc
            return False

    async def publish_scene(self, frame):
        if self.cancelled.is_set():
            raise asyncio.CancelledError
        if frame.web is None:
            await self.refresh()
        else:
            receipt, image = await self.web.refresh(frame.web)
            event = self.journal.add("observer", "observation", source="browser", status=receipt["status"])
            self.current = Frame(event.seq, frame.view, image, self.journal.trace.now(), web=receipt)
        self.journal.trace.event("scene_changed", previous=frame.seq, frame=self.current.seq)

    async def _observe(self, previous):
        try:
            view = await asyncio.to_thread(self.port.observe, after=previous)
        except Exception as exc:
            self.journal.add("observer", "observation_error", reason=str(exc))
            raise
        state = view.state()
        unavailable = state.get("accessibility") == "unavailable"
        for issue in view.issues:
            self.journal.add("observer", "observation_error", reason=issue)
        # An empty tree alone does not establish that the SDK returned an image-only observation.
        image_only = unavailable and sys.platform in self.image_only_platforms
        missing_tree = not state.get("tree", "").strip() and not image_only
        missing_image = not view.image or not view.image.jpeg
        if missing_image or missing_tree:
            self.journal.add("observer", "observation_error", reason="Incomplete Hybrid capture")
            raise IncompleteCapture(view, "missing_desktop_image" if missing_image else "missing_tree")
        if unavailable:
            self.journal.add(
                "observer", "observation_error", code="missing_ax", reason="当前观察缺少无障碍树，仅有截图。"
            )
        return view, state

    async def refresh(self):
        trace = self.journal.trace
        start = trace.now()
        previous = self.current.view if self.current else None
        view, state = await self._observe(previous)
        now = trace.now()
        if self.windows:
            state = self.windows.project(view, state)
        event = self.journal.add("observer", "observation", **state)
        encoded = base64.b64encode(view.image.jpeg).decode("ascii")
        self.current = Frame(event.seq, view, encoded, now, self.windows)
        pixels = view.image.frame
        trace.event(
            "capture",
            frame=event.seq,
            observed_ms=now,
            read_ms=round(now - start, 3),
            sdk_frame=view.id,
            hybrid=state.get("accessibility") != "unavailable",
            confirmed_at=pixels.confirmed_at if pixels else None,
        )

    def _record(self, actor, call, frame, raw, command, receipt):
        t = self.journal.trace
        if receipt.dispatch_ns is not None and receipt.effect != "none":
            self.issued += 1
            self.last_dispatch = (receipt.dispatch_ns - t.zero) / 1e6
            t.event(
                "dispatch",
                frame=frame.seq,
                call=call,
                request=raw,
                command=command,
                dispatch=self.last_dispatch,
                end=(receipt.finished_ns - t.zero) / 1e6,
                prepare_ms=(receipt.dispatch_ns - receipt.started_ns) / 1e6,
                sdk_request=receipt.request,
            )
        data = dict(receipt.feedback, call=call, frame=frame.seq, request=raw, command=command, status=receipt.status)
        if receipt.impact:
            try:
                data.update(_input_evidence(receipt.impact, command["op"]))
            except (AttributeError, KeyError, TypeError, ValueError) as exc:
                # Optional evidence must never turn a dispatched action into an exception or a retry.
                t.event("receipt_error", call=call, frame=frame.seq, op=command["op"], failure=failure_details(exc))
        if not receipt.ok:
            data.update(code=receipt.code, reason=receipt.detail, effect=receipt.effect or "unknown")
            failure = getattr(receipt, "failure", None)
            if failure is not None:
                t.event("sdk_error", call=call, frame=frame.seq, op=command["op"], failure=_failure_evidence(failure))
            if receipt.dispatch_ns is not None and receipt.effect == "none":
                t.event("rejected", frame=frame.seq, call=call, request=raw, command=command, code=receipt.code)
        if self.windows and data.get("result") and command["op"] == "list_windows":
            data["result"] = self.windows.directory(data["result"], call)
            data["usage"] = "窗口切换写 open 后接对应的完整 W 引用。"
        elif command["op"] == "list_windows" and command.get("query") and receipt.ok:
            data["usage"] = "本次只查询了匹配 query 的窗口。要列出全部可见窗口，单独一行写 list_windows。"
        if self.windows and data.get("activation"):
            binding = dict(data["activation"])
            t.event("window_binding", call=call, command=command, activation=binding.copy())
            binding.pop("windowRef", None)
            if "handle" in command:
                binding["windowRef"] = command["handle"]
            if binding.get("candidates"):
                binding["candidates"] = self.windows.directory(binding["candidates"], call)
            data["activation"] = binding
        if "image_xy" in data:
            if data.get("semantic") and receipt.ok:
                data["image_xy_source"] = "AX 中心估计。本次直接激活控件，无鼠标落点。"
            else:
                ref = command.get("ref")
                source = (
                    "决策帧的请求点"
                    if isinstance(ref, dict) and "pixel" in ref
                    else "决策帧的 AX 中心估计，控件未必可见"
                )
                data["image_xy_source"] = source + "，不代表实际命中。用最新截图核对目标与效果。"
        self.journal.add(actor, "receipt", **data)

    async def _skip(self, actor, call, frame, line, failed=False):
        updates = turn_updates.get()
        if updates is not None and updates.held:
            await updates.wait_ready()
        if self.cancelled.is_set():
            raise asyncio.CancelledError
        if not failed and not (updates is not None and updates.changed):
            return False
        self.journal.add(
            actor,
            "receipt",
            frame=frame.seq,
            call=call,
            request=line,
            status="not sent",
            effect="none",
            reason="Earlier command in this batch failed" if failed else "用户指令已更新，请按最新版继续。",
        )
        return True

    async def _ready_to_send(self, actor, call, frame, line, *, dispatched=False, raw=None):
        acquire = getattr(self.port, "wait_for_input", None)
        if acquire is not None:
            await asyncio.to_thread(acquire, self.cancelled)
        if line == "browser_action":
            verify = frame.web is not None
        else:
            verify = dispatched or acquire is not None
        updates = turn_updates.get()
        while True:
            if await self._skip(actor, call, frame, line):
                return False
            if not verify:
                return True
            if not await self.wait_scene(frame, final=True, raw=raw):
                # A voice correction can arrive during the asynchronous scene check.
                # If paused, wait for release and verify the scene again.
                if updates is not None and updates.held:
                    continue
                return not await self._skip(actor, call, frame, line)
            self.journal.add(
                actor, "receipt", call=call, frame=frame.seq, request=line,
                status="not sent", effect="none", reason="Scene changed before dispatch",
            )
            if frame.web is not None:
                await self.publish_scene(frame)
            return False

    async def _web_step(self, actor, call, frame, raw, scoped):
        # Keep page text and arguments out of panel events. The decision frame holds the receipt.
        if await self._skip(actor, call, frame, "browser_action"):
            return
        command = {"op": "browser_action"}
        self.journal.add(actor, "submitted", call=call, frame=frame.seq, command=command, request="browser_action")
        if not await self._ready_to_send(
            actor, call, frame, "browser_action", raw=raw if scoped else None,
        ):
            return
        receipt, image = await self.web.call(raw)
        status = receipt["status"]
        effects = [attempt.get("dispatch") for attempt in receipt.get("attempts", [])]
        if any(effect in ("dispatched", "partial", "unknown") for effect in effects):
            self.issued += 1
            self.last_dispatch = self.journal.trace.now()
        event = self.journal.add(
            actor, "receipt", call=call, frame=frame.seq, command=command, request="browser_action",
            status=status if status in ("ok", "needs_grounding") else "error", dispatch=effects,
        )
        try:
            receipt = await self.web.observe_after(receipt)
        except Exception as exc:
            # A failed follow-up read does not undo the action. Keep its receipt.
            self.journal.trace.event("followup_unavailable", frame=frame.seq, error=type(exc).__name__)
        self.current = Frame(event.seq, frame.view, image, self.journal.trace.now(), web=receipt)

    async def execute(self, actor, call, frame, lines, *, scoped=False):
        if self.web is not None:
            if lines == ["desktop"]:
                await self.refresh()
                return
            if len(lines) == 1 and lines[0].startswith("browser_action "):
                await self._web_step(actor, call, frame, lines[0].partition(" ")[2], scoped)
                return
            if frame.web is not None or any(line.split()[0] in ("browser_action", "desktop") for line in lines):
                self.journal.add(
                    actor, "receipt", call=call, frame=frame.seq, request="switch", status="error", effect="none",
                    reason="No commands sent. Use one browser_action per batch or act on this fresh desktop view.",
                )
                await self.refresh()
                return
        failed = False
        updates = turn_updates.get()
        dispatched = False
        for line in lines:
            if await self._skip(actor, call, frame, line, failed):
                continue
            command = None
            try:
                command, sdk_line = decode(line, self.port)
                if command["op"] == "wait":
                    await self._wait(actor, call, frame, line, command)
                    continue
                if "handle" in command:
                    if self.windows is None:
                        raise ValueError("No window directory in the current scope")
                    sdk_line = self.windows.resolve(command["handle"], frame.view, call)
                if isinstance(command.get("ref"), str):
                    ref = await asyncio.to_thread(frame.view.resolve_label, command["ref"])
                    if await self._skip(actor, call, frame, line):
                        continue
                    sdk_line = f"{command['op']} {ref}"
                    if "button" in command:
                        sdk_line += f" {command['button']}"
                    if "direction" in command:
                        sdk_line += f" {command['direction']}"
                    if "pages" in command:
                        sdk_line += f" pages={command['pages']}"
                    command["resolved"] = ref
                if command["op"] == "scroll" and "pages" not in command and desktop_handles(self.port):
                    command = scroll_step(frame.view, command)
                    sdk_line += f" pages={command['pages']}"
            except Exception as exc:  # noqa: BLE001 - no input sent during parsing or binding
                self.journal.add(
                    actor,
                    "receipt",
                    frame=frame.seq,
                    call=call,
                    request=line,
                    command=command,
                    status="error",
                    effect="none",
                    code=getattr(exc, "code", "syntax"),
                    reason=str(exc),
                )
                failed = True
                continue
            cancel = self.cancelled if updates is None else _DispatchGuard(self.cancelled, updates)
            self.journal.add(actor, "submitted", call=call, request=line, command=command, frame=frame.seq)
            if not await self._ready_to_send(
                actor, call, frame, line, dispatched=dispatched,
            ):
                failed = True
                continue
            dispatched = True
            task = asyncio.create_task(asyncio.to_thread(self.port.execute, sdk_line, frame=frame.view, cancel=cancel))
            try:
                receipt = await asyncio.shield(task)
            except asyncio.CancelledError:
                # A submitted call may still have an effect. Retain its real receipt.
                self.cancelled.set()
                self._record(actor, call, frame, line, command, await task)
                raise
            self._record(actor, call, frame, line, command, receipt)
            failed = not receipt.ok
        await self.refresh()
        return not failed

    async def settle_menu(self, old):
        new, trace = self.current, self.journal.trace
        # A highlighted entry can outlive the input that accepted it. One
        # extra sample only while both views show a menu, never a retry.
        if not (has_menu(old) and has_menu(new)):
            return
        last = next(
            (e["end"] for e in reversed(trace.log["events"]) if e["kind"] == "dispatch"),
            None,
        )
        if last is None or last < old.observed_ms:
            return
        remaining = last + MENU_SETTLE_MS - trace.now()
        if remaining > 0:
            trace.event("menu_sample", frame=new.seq, delay_ms=remaining)
            await asyncio.sleep(remaining / 1000)
            await self.refresh()

    async def _wait(self, actor, call, frame, line, command):
        if "ms" in command:
            anchor = frame.observed_ms if self.last_dispatch is None else self.last_dispatch
            began = self.journal.trace.now()
            remaining = max(0, anchor + command["ms"] - began)
            await asyncio.sleep(remaining / 1000)
            details = {
                "requested_ms": command["ms"],
                "anchor_ms": anchor,
                "remaining_ms": round(remaining, 3),
                "started_ms": began,
                "slept_ms": round(self.journal.trace.now() - began, 3),
            }
        else:
            details = await settle(self, call, frame)
        self.journal.add(
            actor,
            "receipt",
            call=call,
            frame=frame.seq,
            request=line,
            command=command,
            status="waited",
            usage="每批操作后自动返回新观察。只为查看结果，结束本批即可，不要例行追加等待。等待界面稳定用 wait，固定时间用 wait 毫秒数。",
            **details,
        )
