# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Adapt realtime tool calls to the serial agent's foreground device."""

import asyncio
import threading
from contextlib import asynccontextmanager
from io import BytesIO
from time import monotonic

from computer_use import ComputerUseError
from PIL import Image

from ..async_agent import operand
from ..async_agent.agent import create_runtime, opened_runtime
from ..async_agent.commands import click_line
from ..async_agent.common import pack
from ..async_agent.device import Device, IncompleteCapture
from ..async_agent.journal import Journal
from ..async_agent.react import command_instructions
from ..async_agent.replies import output_lines
from ..async_agent.wire import DeviceTrace
from ..live.vision import MODEL_IMAGE, ActionVision, Frame, FrameSampler
from ..outcome import execution_facts
from .diagnostics import DesktopReadError
from .executor import ToolReply
from .report import DesktopReport
from .runtime import SKIPPED
from .session import ToolSpec
from .task import FINISH, INSTRUCTIONS, DesktopTask

COMMANDS = ToolSpec(
    "computer_use",
    "按当前桌面观察执行一批前台短指令。每轮仅调用一次，commands 每行一条，返回实际回执和最新观察。",
    {
        "type": "object",
        "properties": {"commands": {"type": "string"}},
        "required": ["commands"],
        "additionalProperties": False,
    },
)


def _wire_jpeg(jpeg):
    # Keep the device's pixel grid even for busy desktops that exceed the wire budget.
    if len(jpeg) <= MODEL_IMAGE.max_bytes:
        return jpeg
    with Image.open(BytesIO(jpeg)) as image:
        for quality in (75, 55, 35, 15, 5):
            output = BytesIO()
            image.save(output, "JPEG", quality=quality)
            if output.tell() <= MODEL_IMAGE.max_bytes:
                return output.getvalue()
    raise ValueError("Desktop frame exceeds the realtime image budget")


def _replay_key(lines):
    # Partial and final calls may spell the same right click differently.
    return tuple(click_line(line) for line in lines)


def _progress(receipts, dispatched, *, success=None):
    actions = [
        {"intent": item["command"]["op"], "status": item["status"]}
        for item in receipts
        if item["status"] in {"requested", "dispatched", "verified"}
    ]
    # Skips and actual SDK refusals can both have effect="none". Only the latter are failures.
    failed = next((item for item in receipts if item["status"] != "not sent" and "effect" in item), None)
    # A failed read or cancellation can interrupt execute before it returns a batch result.
    if success is None:
        success = failed is None
    progress = {
        "completion": "finished",
        "isError": not success,
        "receipts": actions,
        "receiptCount": len(actions),
        "dispatchCount": dispatched,
    }
    if not success and failed is not None:
        progress["failure"] = {"code": failed.get("code"), "effect": failed["effect"]}
    return progress


def _usable_image(screenshot):
    # With no AX bindings, the image must decode on the device's coordinate grid.
    try:
        with Image.open(BytesIO(screenshot.jpeg), formats=("JPEG",)) as image:
            if image.size != (screenshot.width, screenshot.height):
                return False
            image.load()
            return True
    except (OSError, ValueError):
        return False


class _ForegroundDevice(Device):
    image_only_platforms = (*Device.image_only_platforms, "darwin")

    def __init__(self, port, journal, cancelled, metrics):
        super().__init__(port, journal, cancelled)
        self.metrics = metrics

    async def _observe(self, previous):
        # An action and its receipt precede the read. Never re-enter execute to recover a frame.
        retry = previous is not None
        while True:
            try:
                view, state = await super()._observe(previous)
                image_only = state.get("accessibility") == "unavailable"
                if image_only and not await asyncio.to_thread(_usable_image, view.image):
                    raise IncompleteCapture(view, "missing_desktop_image")
                return view, state
            except (ComputerUseError, RuntimeError, OSError, ValueError) as error:
                # Runtime.observe wraps sampling exceptions. Classify the cause without its text.
                cause = error.__cause__ if isinstance(error, RuntimeError) and error.__cause__ else error
                if isinstance(error, IncompleteCapture):
                    previous = error.view
                    cause = error.reason
                self.metrics.capture_failed("read", cause)
                reason = self.metrics.last_vision_error
                if not retry or reason in {"permission_required", "invalid_request"}:
                    self.metrics.vision_status("unavailable")
                    raise DesktopReadError(reason, self.issued) from error
                retry = False


@asynccontextmanager
async def foreground_turn(args, metrics, tool_started, checking):
    cancelled = threading.Event()
    port = create_runtime("desktop", max_side=min(MODEL_IMAGE.max_size))
    async with opened_runtime(port, cancelled):
        journal = Journal()
        journal.begin(DeviceTrace(args.profile.provider, args.model))
        device = _ForegroundDevice(port, journal, cancelled, metrics)
        yield ForegroundTurn(device, args, metrics, tool_started, checking)


class ForegroundTurn:
    tools = (COMMANDS, FINISH)

    def __init__(self, device, args, metrics, tool_started, checking):
        self.device = device
        self.metrics = metrics
        self.tool_started = tool_started
        self.remaining = args.max_calls
        self.vision = ActionVision(FrameSampler(self, args.fps), continuous=False)
        commands = command_instructions(desktop=True, selection=operand.supported(device.port))
        self.instructions = f"{commands}\n{args.instructions}\n{INSTRUCTIONS}"
        self.report = DesktopReport(metrics)
        self.task = DesktopTask(self, checking)
        self.number = 0
        self.dispatched = False
        self.early = set()
        self.runtime = None
        self.readback = ()
        self.can_check_frame = False

    @property
    def final_results(self):
        return self.task.final_results

    def new_goal(self):
        self.readback = ()
        self.can_check_frame = False
        self.report.clear()

    async def capture(self, *, final=False):
        # Only advance at a decision boundary. Device.execute already refreshes after each batch.
        if not final:
            await self.device.refresh()
        frame = self.device.current
        image = frame.view.image
        size = image.width, image.height
        captured = monotonic()
        jpeg = await asyncio.to_thread(_wire_jpeg, image.jpeg)
        return Frame(jpeg, captured, size, size, 0, 0, epoch=frame.seq)

    @staticmethod
    def review_batch(calls):
        call = calls[0]
        commands = call.arguments.get("commands")
        single_batch = len(calls) == 1 and call.name == COMMANDS.name and set(call.arguments) == {"commands"}
        if not single_batch or not isinstance(commands, str) or not output_lines(commands):
            return 0, ("no_decision", "Call computer_use once with a nonempty commands string, one command per line.")
        return 1, None

    def would_replay(self, call):
        commands = call.arguments.get("commands")
        return isinstance(commands, str) and _replay_key(output_lines(commands)) in self.early

    async def run(self, runtime, query):
        self.runtime = runtime
        while True:
            calls = await self.task.next_calls(runtime, self.remaining)
            if not calls:
                return
            (call,) = calls
            if runtime.before_dispatch(call.call_id):
                reply = await self.execute(call, early=runtime.pending[call.call_id].partial)
            else:
                reply = ToolReply.skipped(SKIPPED)
            await runtime.result(call, reply)

    async def resume(self):
        self.dispatched = False
        self.early.clear()
        self.new_goal()
        self.task = DesktopTask(self, self.task.on_check)
        await self.run(self.runtime, None)

    async def execute(self, call, *, early):
        self.number += 1
        self.dispatched = True
        self.vision.final_observed = False
        if self.remaining is not None:
            self.remaining -= 1
        self.tool_started()
        self.report.dispatched()
        device = self.device
        previous, cut, issued = device.current, device.journal.cut, device.issued
        lines = output_lines(call.arguments["commands"])
        try:
            success = await device.execute("realtime", self.number, previous, lines)
            if early and device.issued > issued:
                self.early.add(_replay_key(lines))
            await device.settle_menu(previous)
        except (DesktopReadError, asyncio.CancelledError) as error:
            receipts = self._receipts(cut)
            facts = execution_facts({"execution_progress": _progress(receipts, device.issued - issued)})
            if isinstance(error, asyncio.CancelledError):
                self.report.stopped(facts)
            else:
                self.report.observation_failed(facts)
            raise
        receipts = self._receipts(cut)
        local = {"execution_progress": _progress(receipts, device.issued - issued, success=success)}
        state = device.current.state()
        self.can_check_frame = success
        self.readback = (state.get("tree", ""),) if success and state.get("accessibility") != "unavailable" else ()
        self.report.returned(execution_facts(local), success, None, self.readback)
        content = pack({"success": success, "receipts": receipts, "observation": state})
        self.metrics.tool_result(content, content)
        return ToolReply(success, content, local)

    def _receipts(self, cut):
        journal = self.device.journal
        return [event.value for event in journal.events(journal.cut, cut) if event.kind == "receipt"]
