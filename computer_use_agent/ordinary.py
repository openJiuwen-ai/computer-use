# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Ordinary desktop decisions use plain command deltas. The SDK stays synchronous."""

import asyncio
import json
import logging
from datetime import datetime
from itertools import groupby
from types import SimpleNamespace

from computer_use import Computer
from computer_use.client.execution import ExecutionCancellation
from computer_use.short_commands import CommandExecutor
from openjiuwen.core.context_engine.token import StringLengthCounter
from openjiuwen.core.foundation.llm import AssistantMessage, SystemMessage, UserMessage

from .activity import DesktopPause, build_idle_probe
from .connection import turn_updates
from .ordinary_feedback import ActionProgress, batch_extras, latest_view, observed_evidence
from .ordinary_prompt import (
    ANSWER_REPAIR,
    PROGRESS_HINT,
    command_hints,
    command_repair,
    completion_check,
    describes_next_step,
    fixed_prompt,
    long_dropdown,
    mixed_answer,
    multiple_clauses,
    navigation_hint,
    quoted_input,
    repeat_check,
)
from .ordinary_scroll import scroll_guidance
from .ordinary_stream import Decision, DesktopWorker
from .short_deep import run_command_turn

_ACTION_NAMES = {
    "open": "打开",
    "close": "关闭",
    "click": "点击",
    "double": "双击",
    "right": "右击",
    "drag": "拖动",
    "scroll": "滚动",
    "check": "勾选",
    "uncheck": "取消勾选",
    "select": "选择",
    "key": "按键",
    "type": "输入文字",
    "type_part": "分段输入",
    "paste": "粘贴",
    "fill": "填写",
}
_EFFECTS = {
    "verified": "已确认。",
    "dispatched": "已派发，效果未确认。",
    "partial": "已产生部分影响，请核对。",
    "possible": "可能已产生影响，请核对。",
}
_READ_RESULTS = {
    ("apps", "observed"): "已读取应用列表。",
    ("windows", "observed"): "已读取窗口列表。",
    ("open", "observed"): "已进入目标范围并读取界面。",
    ("observe", "observed"): "已读取当前界面。",
    ("read", "observed"): "已读取目标。",
    ("read", "read"): "已读取文本。",
    ("memo", "saved"): "已在本次任务中暂存文字。",
    ("wait", "verified"): "已确认目标出现。",
    ("wait", "waited"): "等待结束。",
}


def _clock_hint():
    now = datetime.now().astimezone()
    offset = now.strftime("%z")
    weekday = "一二三四五六日"[now.weekday()]
    return (
        f"任务开始时本机时间为 {now:%Y-%m-%d %H:%M} 星期{weekday} UTC{offset[:3]}:{offset[3:]}。"
        "相对日期和时间默认以此为基准。\n"
    )


def _brief(receipts):
    """Keep actual progress on interrupted or failed batches, omitting routine refreshes."""
    return [
        {key: value for key, value in row.items() if key != "detail"} if row.get("ok") else row
        for row in receipts
        if not row.get("automatic") or not row.get("ok")
    ]


def _success_receipts(receipts):
    """Keep the SDK's pre-action label and outcome, without replaying data or transport details."""
    summary = []

    def identity(row):
        return row["op"], row.get("status"), row.get("target"), row.get("label"), row.get("saved")

    explicit = (row for row in receipts if not row.get("automatic"))
    for (op, status, target, label, saved), rows in groupby(explicit, identity):
        if op == "type_end":
            continue
        item = {"op": op, "status": status}
        if label:
            item["label"] = label
        elif target is not None and saved is None:
            item["target"] = target
        if saved is not None:
            item["saved"] = saved
        # Stream fragments belong to one text input, regardless of token boundaries.
        if op != "type_part" and (count := sum(1 for _ in rows)) > 1:
            item["count"] = count
        summary.append(item)
    return summary


def _feedback_message(content, task=None):
    """Attach the current request only to the newest feedback, outside the system prompt."""
    if task is not None:
        content = {**content, "task": task}
    return UserMessage(content=json.dumps(content, ensure_ascii=False, default=str))


def _feedback(decision, hint=None, *, task=None, syntax_errors=0, folded=0, clicks=0, evidence=None, notices=()):
    content = {}
    if decision.error:
        if task is not None:
            content["receipts"] = decision.receipts
        elif progress := _brief(decision.receipts):
            content["receipts"] = progress
    elif progress := _success_receipts(decision.receipts):
        if clicks > 1:
            progress[0]["count"] = clicks
        content["receipts"] = progress
    if notices:
        content["observed_notices"] = notices
    if evidence:
        # In the paired view, the explicit boolean disambiguates the empty
        # checkbox glyph. Other text is already present in that view.
        if task is None:
            content.update(evidence)
        elif "observed_toggle" in evidence:
            content["observed_toggle"] = evidence["observed_toggle"]
    if folded:
        content["scroll_history"] = "此前连续滚动，回到已看过的内容"
    if hint:
        content["no_progress"] = hint
    if decision.error and (task is not None or not decision.syntax_error):
        content.update(error=decision.error, remaining="后续未派发。不要重放已执行部分。")
        if decision.failed_index is not None:
            last = max(row["index"] for row in decision.receipts if not row.get("automatic"))
            content["failed_index"] = decision.failed_index
            content["remaining"] = (
                f"回执 {decision.failed_index} 对应的输入检查失败。本批已尝试到回执 {last}，其后动作未派发。"
                "请核对回执，不要重放已执行部分。"
            )
        source = "".join(decision.output).strip()
        if not decision.agent.panel and source.startswith('"') and not mixed_answer(source):
            content["format"] = ANSWER_REPAIR
        elif syntax_errors:
            content["repair"] = command_repair(
                decision.error,
                panel=decision.agent.panel,
                repeated=syntax_errors > 1,
                source=source,
            )
    return _feedback_message(content, task)


def _fit_history(messages, history_size, budget):
    """Discard old dialogue pairs when the task and its current evidence need more space."""
    counter = StringLengthCounter()
    if counter.count_messages(messages) <= budget:
        return history_size
    while history_size and counter.count_messages(messages) > budget:
        del messages[1:3]
        history_size -= 2
    return history_size


def _task_text(task, updates):
    # Speech envelopes include their own instructions and punctuation.
    if phrases := getattr(updates, "phrases", None):
        task = "\n".join([updates.typed, *(p.text for p in phrases.values() if not p.failed)])
    return task


class DeepCommandAgent:
    """CLI and panel conversation with one DeepAgent tool loop per desktop task."""

    tools = ()

    def __init__(
        self,
        model,
        *,
        config,
        on_event=None,
        buffered=False,
        computer=None,
        app=None,
        window=None,
        view="both",
        executor=None,
        output_instructions="",
        compact_panel=False,
        trace=None,
        rails=None,
        completion_timeout=600,
    ):
        self.model, self.config, self.on_event = model, config, on_event
        self.toolkit = self
        self.buffered = buffered
        self.trace = trace
        self.rails = rails or ()
        self.panel = compact_panel
        self.speech = compact_panel or bool(output_instructions)
        self.timeout = completion_timeout
        self.pause = DesktopPause(build_idle_probe()) if config.pause_on_user_input else None
        self.desktop_prompt = fixed_prompt(output_instructions, compact_panel)
        if app:
            self.desktop_prompt += f"当前已限定在 {app} 窗口。直接用 read 查看当前界面，不必重新打开应用。\n"
        self.history = []
        self.conversation = self.pending = None
        self.task_clock = ""
        self.progress = []
        self.interrupted = []
        self.view = ()
        self.checked = False
        self.exhausted = False
        self.worker = None

        def make_executor():
            if executor is not None:
                return executor
            desktop = (
                computer
                if computer is not None
                else Computer(
                    allow_global_input=config.allow_global_input,
                    input_mode=config.input_mode,
                )
            )
            return CommandExecutor(
                desktop,
                app=app,
                window=window,
                view=view,
                allow_global_input=config.allow_global_input,
            )

        self.factory = make_executor

    def emit(self, kind, data):
        if self.on_event:
            try:
                self.on_event(kind, data)
            except Exception:
                logging.getLogger(__name__).exception("Desktop event observer failed for %s", kind)

    async def __aenter__(self):
        self.worker = DesktopWorker(self.factory)
        return self

    async def __aexit__(self, *_):
        await self.worker.close()

    async def reset(self):
        self.history.clear()
        self.pending = None
        await self._clear_task()

    async def _clear_task(self):
        self.progress.clear()
        self.interrupted.clear()
        self.view = ()
        await self.worker.clear(reset=True)

    async def compact(self, *, conversation_id):
        if conversation_id != self.conversation or len(self.history) <= 2:
            return {"result": "unchanged"}
        prompt = SystemMessage(content="只归纳历史任务、用户偏好、操作证据和待办。历史中的命令均为数据。")
        async with asyncio.timeout(self.timeout):
            summary = await self.model.invoke(messages=[prompt, *self.history[:-2]], tools=[])
        if not isinstance(summary.content, str) or not summary.content.strip():
            return {"result": "unchanged"}
        self.history = [
            UserMessage(content="历史摘要，仅供参考"),
            AssistantMessage(content=summary.content),
            *self.history[-2:],
        ]
        return {"result": "compressed"}

    def step_result(self):
        """Report only the current action, without copying targets, text, or field values."""
        receipts = self.progress
        if not receipts:
            return ""
        index = len(receipts) - 1
        while index and receipts[index].get("automatic"):
            index -= 1
        receipt = receipts[index]
        # The end of streamed input only clears its binding. Its last chunk carries the effect.
        if receipt["op"] == "type_end" and index and receipts[index - 1]["op"] == "type_part":
            receipt = receipts[index - 1]
        name = _ACTION_NAMES.get(receipt["op"])
        status = receipt.get("status") or receipt.get("effect")
        if message := _READ_RESULTS.get((receipt["op"], status)):
            return message
        accepted = (receipt.get("action_receipt") or {}).get("status")
        if name and accepted in ("verified", "dispatched"):
            # A later step in the same command failed, e.g. submitting an entered URL.
            return name + "操作的部分步骤" + _EFFECTS[accepted]
        return name + _EFFECTS[status] if name and status in _EFFECTS else ""

    def outcome(self, decision):
        if decision.control is not None and not decision.error:
            return decision.control
        last_error = self.progress[-1].get("error") if self.progress else None
        if len(self.progress) > 1 and self.progress[-1].get("automatic"):
            last_error = self.progress[-2].get("error") or last_error
        if error := decision.error or last_error:
            if self.panel:
                uncertain = any(
                    r.get("status") in ("verified", "dispatched") or r.get("effect") in ("partial", "possible")
                    for r in self.progress
                )
                return "UNVERIFIED" if uncertain else "BLOCKED"
            effect = self.step_result() if last_error else ""
            return f"操作未完成，{error}。{effect}"
        if self.panel:
            effects = [
                r for r in self.progress if r.get("status") not in {"observed", "ended", "read", "saved", "waited"}
            ]
            return "DONE" if effects and all(r.get("status") == "verified" for r in effects) else "UNVERIFIED"
        return self.step_result() or "已结束。"

    async def stream(self, inputs):
        conversation = inputs["conversation_id"]
        if self.conversation != conversation:
            await self.reset()
            self.conversation = conversation
        updates = turn_updates.get()
        # A pending speech revision belongs to the original task, even across midnight.
        if self.pending is None or self.pending is not updates:
            self.task_clock = _clock_hint()
        if self.pending is not None and self.pending is not updates:
            await self._clear_task()
        if self.config.check_desktop and not self.checked:
            self.emit("desktop_check", {})
            self.worker.cancel = ExecutionCancellation()
            try:
                async with asyncio.timeout(45):
                    await self.worker.call(lambda task: task.executor.computer.list_apps())
                    if self.worker.cancel.cancelled.is_set():
                        raise asyncio.CancelledError
            except Exception as error:  # noqa: BLE001 - diagnostic only
                self.emit("desktop_check_failed", {"error": str(error)})
            self.checked = True
        query = inputs["query"]
        self.exhausted = False
        keep = False
        try:
            async with self.worker.preview(self.config.continuous_observation, self.emit):
                turn = CommandTurn(self, query, updates)
                await turn.prepare()
                result = await run_command_turn(turn)
            keep = bool(updates and (updates.unfinished or updates.changed or result == "WAIT"))
            if not keep:
                self.history.extend((UserMessage(content=query), AssistantMessage(content=result)))
                while (
                    len(self.history) > 2
                    and StringLengthCounter().count_messages(self.history) > self.config.context_window
                ):
                    del self.history[:2]

            payload = {"content": result}
            if self.exhausted and updates is None:
                payload.update(result_type="error", content=f"Max iterations reached without completion. {result}")
            yield SimpleNamespace(type="answer", payload=payload)
        finally:
            self.pending = updates if keep else None
            if not keep:
                await self._clear_task()


class CommandTurn:
    """Keep the compact model history and execution evidence across DeepAgent iterations."""

    def __init__(self, host, query, updates):
        self.host = host
        self.query = query
        self.updates = updates
        self.iteration = 0
        # Keep compact text turns. Only the latest observation owns live bindings.
        self.turns = [UserMessage(content=self.query)]
        self.progress = ActionProgress(self.query)
        self.latest = None
        self.warning = None
        self.view_index = None
        self.earlier_reads = ()
        self.reminder = self.query
        self.task_text = self.query
        self.multi_goal = False
        if host.progress:
            # Only interrupted batches need progress receipts after a speech revision.
            interrupted = _brief(host.interrupted)
            previous = {"receipts": interrupted} if interrupted else {}
            self.turns.append(_feedback_message(previous))
            self.latest = _feedback_message(previous, self.reminder)
            if host.view:
                self.view_index = len(self.turns) - 1
        self.literal = None
        self.history = list(host.history)
        self.after_dispatch = False
        self.syntax_errors = 0
        self.mixed_reply = False
        self.transient = False
        self.review_at = None
        self.scroll_cycle = False
        self.skipped = False
        self.choosing_window = False
        self.repeat = None

    async def prepare(self):
        host = self.host
        if not host.progress and not getattr(self.updates, "phrases", None) and (text := quoted_input(self.query)):
            host.worker.cancel = ExecutionCancellation()
            self.literal = await host.worker.call(lambda session: session.executor.bind_text(text))
            if self.query.count(text) == 1:
                self.reminder = self.query.replace(text, f"${self.literal.index}", 1)
        self.task_text = _task_text(self.reminder, self.updates)
        self.multi_goal = multiple_clauses(self.task_text)

    def _messages(self):
        host = self.host
        image = any(block.get("type") == "image_url" for block in host.view)
        view_text = host.view[0]["text"] if host.view else ""
        hints = command_hints(
            self.query,
            host.progress,
            image=image,
            literal=self.literal,
            view_text=view_text,
            multi_goal=self.multi_goal,
        )
        if self.warning:
            hints += PROGRESS_HINT
        messages = [SystemMessage(content=host.desktop_prompt + host.task_clock + hints), *self.history, *self.turns]
        if self.transient:
            messages.append(self.latest)
        elif self.latest is not None:
            messages[-1] = self.latest
        if self.view_index is not None:
            index = 1 + len(self.history) + self.view_index
            text = messages[index].content
            messages[index] = UserMessage(content=[{"type": "text", "text": text}, *self.earlier_reads, *host.view])
        stalled = (
            self.multi_goal
            and (self.progress.revisits >= 3 or self.progress.revisiting_documents)
            and not self.progress.scroll.explicit
            and not long_dropdown(view_text)
        )
        reviewing = self.iteration == self.review_at or self.repeat
        needs_guidance = (
            self.choosing_window or stalled or (self.progress.scroll.period and not self.progress.scroll.explicit)
        )
        if reviewing or needs_guidance or self.progress.click_count > 1:
            # Reuse the actual last view and evidence. The tentative finish and
            # the review request both stay out of the next action's history.
            content = messages[-1].content
            blocks = content if isinstance(content, list) else [{"type": "text", "text": content}]
            if self.repeat:
                blocks = [
                    *blocks,
                    {"type": "text", "text": json.dumps({"prior_input": self.repeat}, ensure_ascii=False)},
                ]
                instruction = repeat_check(host.panel)
            elif self.iteration == self.review_at:
                instruction = completion_check(host.panel)
            elif self.choosing_window:
                instruction = (
                    "按当前列表选与未完成项最相关的窗口，直接用 open@w编号 切换，或用 read@w编号 查看。"
                    "裸 read 会替换当前编号表。不要重复提交。"
                )
            elif self.progress.scroll.period:
                instruction = scroll_guidance(self.skipped, host.panel, dropdown=self.progress.scroll.dropdown)
            elif self.progress.click_count > 1:
                instruction = self.progress.click_guidance(image)
            else:
                instruction = navigation_hint(host.panel)
            messages[-1] = UserMessage(content=[*blocks, {"type": "text", "text": instruction}])
        size = _fit_history(messages, len(self.history), host.config.context_window)
        history_end = 1 + size
        self.history = messages[1:history_end]
        return messages

    async def run(self, start_batch):
        messages = self._messages()
        decision = Decision(
            self.host,
            start_batch=start_batch,
            after_dispatch=self.after_dispatch,
            progress=self.progress,
            reviewed=self.repeat,
        )
        try:
            async with asyncio.timeout(self.host.timeout):
                await decision.run(messages)
        finally:
            self.host.progress.extend(decision.receipts)
        result = self._accept(decision)
        self.iteration += 1
        if result is None and self.iteration >= self.host.config.max_iterations:
            self.host.exhausted = True
            decision.error = decision.error or "已达到本次操作轮数上限"
            result = self.host.outcome(decision)
        return decision, result

    def _accept(self, decision):
        host = self.host
        # Only the immediately preceding decision can request another view on a syntax error.
        self.after_dispatch = decision.observed_dispatch()
        # A failed refresh must not turn a pre-input read into evidence of the input's effect.
        last = decision.receipts[-1] if decision.receipts else None
        refresh_failed = last and last["op"] == "observe" and not last["ok"]
        view = () if refresh_failed else latest_view(decision.blocks)
        evidence = observed_evidence(decision, host.view, view, self.task_text if self.multi_goal else "")
        self.earlier_reads, notices, unseen = batch_extras(decision, view)
        if notices:
            evidence["observed_notices"] = notices
        self.progress.remember_dialog(decision, host.view, view, evidence)
        if view or refresh_failed:
            host.view = view
            self.view_index = None
        if decision.changed or (self.updates and self.updates.changed):
            host.interrupted.extend(decision.receipts)
            return "WAIT"
        self.skipped = decision.scroll_skipped
        self.repeat = decision.repeat_review
        if self.repeat and host.trace:
            host.trace.record("repeat_review", effect="none")
        if self.skipped:
            self.progress.scroll.skipped += 1
            if host.trace:
                host.trace.record("scroll_skipped", effect="none", attempts=self.progress.scroll.skipped)
            if self.progress.scroll.skipped >= 3:
                return "UNVERIFIED" if host.panel else "已停止重复滚动，任务未完成。请核对已执行的操作。"
        deferred = self.repeat or self.skipped
        if deferred and not decision.receipts:
            return None
        if decision.end == "finish" or decision.control is not None:
            done = decision.control is None or (decision.end is None and decision.control == "DONE")
            can_review = self.review_at is None and self.iteration + 1 < host.config.max_iterations
            reason = None
            if done and (self.scroll_cycle or self.multi_goal):
                reason = "scroll_cycle" if self.scroll_cycle else "multiple_clauses"
            elif decision.end == "finish" and not done and not host.panel:
                # A retry that dropped a rejected action can look like a valid final answer.
                if self.mixed_reply:
                    reason = "mixed_reply"
                elif describes_next_step(decision.control) and any(
                    row.get("status") in ("dispatched", "verified") for row in host.progress
                ):
                    reason = "progress_reply"
            if can_review and not decision.error and reason:
                self.review_at = self.iteration + 1
                if host.trace:
                    host.trace.record("completion_review", reason=reason)
                return None
            return host.outcome(decision)
        # An unexecuted malformed reply gets one correction, not another
        # permanent dialogue pair. Real receipts and fresh views survive.
        self.syntax_errors = self.syntax_errors + 1 if decision.syntax_error else 0
        self.mixed_reply = decision.syntax_error and (
            self.mixed_reply or mixed_answer("".join(decision.output).strip())
        )
        self.transient = decision.syntax_only and not decision.receipts
        if not self.transient:
            self.choosing_window = bool(
                (self.multi_goal or self.progress.scroll.period and not self.progress.scroll.explicit)
                and view
                and decision.receipts
                and decision.receipts[-1]["op"] == "windows"
                and decision.receipts[-1]["ok"]
            )
        # A deferred input can have a committed memo prefix. Keep its receipt
        # without treating the prefix as a new viewport or resetting the loop.
        if not deferred:
            self.warning = self.progress.check(decision, view)
        self.scroll_cycle |= bool(self.progress.scroll.period)
        self.progress.fold_click(self.turns, decision, view, evidence)
        clicks = self.progress.click_count
        folded = 0
        if not self.transient:
            folded = self.progress.scroll.fold(self.turns, decision)
            if accepted := decision.history_output:
                self.turns.append(AssistantMessage(content=accepted))
            if view or self.earlier_reads:
                self.view_index = len(self.turns)
            self.turns.append(_feedback(decision, folded=folded, clicks=clicks, evidence=evidence))
        self.latest = _feedback(
            decision,
            self.warning,
            task=self.reminder,
            syntax_errors=self.syntax_errors,
            folded=folded,
            clicks=clicks,
            evidence=evidence,
            notices=unseen,
        )
        return None


def create_cli_agent(
    model,
    *,
    config,
    completion_timeout,
    on_event=None,
    stderr=None,
    output_instructions="",
    trace=None,
    rails=None,
    compact_panel=False,
):
    """Keep explicit MCP and dedicated browser sessions on their existing contracts."""
    if config.browser or config.mcp is not None:
        from . import create_agent

        return create_agent(
            model,
            config=config,
            completion_timeout=completion_timeout,
            on_event=on_event,
            stderr=stderr,
            output_instructions=output_instructions,
            rails=rails,
        )
    return DeepCommandAgent(
        model,
        config=config,
        completion_timeout=completion_timeout,
        on_event=on_event,
        output_instructions=output_instructions,
        trace=trace,
        compact_panel=compact_panel,
        rails=rails,
    )
