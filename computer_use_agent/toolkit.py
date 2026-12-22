# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Native openJiuwen tools backed by the existing Computer Use MCP service."""

import asyncio
import json
import logging
import time
from pathlib import Path
from uuid import uuid4

from computer_use_mcp.instructions import CODE_DESCRIPTION, DESCRIPTION, RESET_DESCRIPTION, TITLE_DESCRIPTION
from openjiuwen.core.foundation.tool import Tool, ToolCard
from openjiuwen.core.foundation.tool.base import render_payload_text
from openjiuwen.core.foundation.tool.mcp.base import extract_mcp_tool_result_content
from openjiuwen.core.foundation.tool.schema import ToolOutput
from openjiuwen.core.runner.runner import Runner

from . import conditional_click
from .activity import DesktopPause, build_idle_probe
from .config import AgentConfig
from .connection import McpConnection
from .live.scope import WindowActions, catalogue
from .outcome import annotate_result
from .prompt import system_prompt
from .recovery import WindowRecovery
from .routing import (
    GUI_FALLBACK_ID,
    OutcomeRecord,
    PathKind,
    PathMetricsStore,
    PathRegistry,
    Router,
    RouterConfig,
    RoutingPolicy,
    ScoreWeights,
)
from .routing.executors import CodeOutcome
from .routing.paths import ExecutionStatus, Verdict


def _integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _meta_receipts(raw):
    """Structured action receipts from a computer_use tool-result payload."""
    meta = raw.get("_meta") if isinstance(raw, dict) else None
    computer_use = meta.get("computer-use") if isinstance(meta, dict) else None
    receipts = computer_use.get("receipts") if isinstance(computer_use, dict) else None
    if not isinstance(receipts, list):
        return ()
    return tuple(item for item in receipts if isinstance(item, dict))


def _gui_disturbance_cost(receipts):
    """Disturbance charge for a free GUI sample: every receipt that disturbed the desktop
    (global input preparation, foreground moves) adds a small charge; quiet samples return
    None so the caller records only the neutral per-op prior."""
    charged = 0.0
    for receipt in receipts or ():
        if not isinstance(receipt, dict):
            continue
        impact = receipt.get("impact")
        if not isinstance(impact, dict):
            continue
        attempts = impact.get("attempts")
        if not isinstance(attempts, list):
            continue
        for attempt in attempts:
            if not isinstance(attempt, dict):
                continue
            preparation = attempt.get("preparation_potential")
            prepared_devices = ("mouse", "keyboard", "activation", "clipboard")
            disturbed = isinstance(preparation, dict) and any(preparation.get(key) == "yes" for key in prepared_devices)
            actual = attempt.get("actual")
            foreground = isinstance(actual, dict) and actual.get("foreground_changed") == "yes"
            if disturbed or foreground:
                charged += 0.001
    return charged or None


logger = logging.getLogger(__name__)

ROUTE_TASK_DESCRIPTION = """Rank every known way to accomplish a task — registered app API routes, shell CLI
routes, and direct GUI operation — by learned success rate, expected time and cost, then act on the best
eligible path. Call this before manipulating the UI when the task might be achievable through an API or shell
route. It executes the chosen registered path itself and reports the outcome. If it chooses gui://fallback,
no GUI task has been executed; continue with computer_use. If the decision is refuse, explain the reason and ask
the user instead of forcing operations. Pass subtasks to split the task into independently routed subtasks.
Pass choose to execute a specific path id from the returned candidate list (eligibility rules still apply).
The result is JSON: selection identifies the chosen path, outcome records task success and dispatch, and
next gives the follow-up action/tool. routing_status=completed means routing returned normally, not that the
task succeeded. outcome.success=null means unknown or unexecuted. Never retry an unknown effect blindly."""


class DesktopTool(Tool):
    def __init__(self, toolkit, *, name, description, properties, required):
        super().__init__(
            ToolCard(
                id=f"{toolkit.id}.{name}",
                name=name,
                description=description,
                idempotent=False,
                input_params={
                    "type": "object",
                    "properties": properties,
                    "required": required,
                    "additionalProperties": False,
                },
            )
        )
        self.toolkit = toolkit

    async def invoke(self, inputs, **kwargs):
        return await self.toolkit.call(self.card.name, inputs)

    async def stream(self, inputs, **kwargs):
        yield await self.invoke(inputs, **kwargs)

    def render_for_llm(self, output):
        return output.data["content"]


class ConditionalClickTool(DesktopTool):
    """One structured choice for the model, with the same MCP and execution guards."""

    def __init__(self, toolkit):
        super().__init__(
            toolkit,
            name="click_when_ready",
            description=conditional_click.DESCRIPTION,
            properties=conditional_click.PROPERTIES,
            required=list(conditional_click.REQUIRED),
        )

    async def invoke(self, inputs, **kwargs):
        try:
            request = conditional_click.request(inputs)
        except ValueError as error:
            return ToolOutput(success=False, data={"content": str(error)}, error=str(error))
        self.toolkit.emit("conditional_click", {"tool": self.card.name, "arguments": inputs})
        return await self.toolkit.call("computer_use", request)


class ComputerUseToolkit:
    """Pass tools to create_deep_agent; retain the toolkit for the conversation."""

    def __init__(self, config: AgentConfig | None = None, *, on_event=None, stderr=None, window_scope=None):
        self.id = uuid4().hex
        self.config = config or AgentConfig()
        self.connection = McpConnection(self.config.mcp_config(), stderr=stderr)
        self.on_event = on_event
        self._closing = None
        self._desktop_checked = False
        self._desktop_check_lock = asyncio.Lock()
        self._pause = DesktopPause(build_idle_probe()) if self.config.pause_on_user_input else None
        self._route_depth = 0
        self.recovery = WindowRecovery(self.config.allow_global_input)
        self.window_scope = WindowActions(window_scope) if window_scope is not None else None
        if window_scope is not None:
            from .live.scope import DESCRIPTION as window_description

            if self.config.allow_global_input or self.config.mcp is not None:
                raise ValueError("Window scope requires local MCP with global input disabled")
            self.routing = None
            self.tools = [
                DesktopTool(
                    self,
                    name="computer_use",
                    description=window_description,
                    properties={"clicks": {"type": "array", "items": {"type": "string"}}},
                    required=["clicks"],
                )
            ]
            return
        self.routing = self._build_router()
        self.tools = [
            DesktopTool(
                self,
                name="computer_use",
                description=DESCRIPTION,
                properties={
                    "title": {"type": "string", "description": TITLE_DESCRIPTION},
                    "code": {"type": "string", "description": CODE_DESCRIPTION},
                },
                required=["code"],
            ),
            DesktopTool(self, name="computer_use_reset", description=RESET_DESCRIPTION, properties={}, required=[]),
        ]
        # Only the bundled desktop worker speaks this SDK method. Host environment
        # and working-directory overrides do not change the launch command.
        worker = self.config.mcp_config()
        bundled = AgentConfig(allow_global_input=self.config.allow_global_input).mcp_config()
        if (worker.command, worker.args) == (bundled.command, bundled.args):
            self.tools.append(ConditionalClickTool(self))
        if self.routing is not None:
            self.tools.append(
                DesktopTool(
                    self,
                    name="route_task",
                    description=ROUTE_TASK_DESCRIPTION,
                    properties={
                        "task": {"type": "string", "description": "The task to route, in the user's language."},
                        "app": {"type": "string", "description": "Optional target app hint."},
                        "arguments": {
                            "type": "object",
                            "description": "Optional path arguments matching the chosen path's schema.",
                        },
                        "subtasks": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Optional decomposition; each subtask is routed independently.",
                        },
                        "choose": {
                            "type": "string",
                            "description": "Optional path id from a previous candidate list; overrides the top score.",
                        },
                    },
                    required=["task"],
                )
            )

    def _build_router(self) -> Router | None:
        routing = self.config.routing
        if not routing.enabled:
            return None
        registry = PathRegistry()
        if routing.paths_file:
            registry.load_file(routing.paths_file)
        store = PathMetricsStore(persistence_path=self._metrics_path())
        policy = RoutingPolicy(
            min_confidence=routing.min_confidence,
            refuse_floor=routing.refuse_floor,
            refuse_after_attempts=routing.refuse_after_attempts,
            allow_destructive=routing.allow_destructive,
        )
        weights = ScoreWeights(
            time=routing.time_weight,
            cost=routing.cost_weight,
            exploration=routing.exploration,
            time_scale_s=routing.time_scale_s,
            cost_scale=routing.cost_scale,
            gui_ops_estimate=routing.gui_ops_estimate,
        )
        return Router(
            registry,
            RouterConfig(policy=policy, weights=weights, global_input_allowed=self.config.allow_global_input),
            store=store,
            run_code=self._run_routed_code,
        )

    def _metrics_path(self):
        routing = self.config.routing
        if routing.metrics_file:
            return routing.metrics_file
        if not self.config.workspace:
            return None
        return Path(self.config.workspace) / "routing" / "metrics.jsonl"

    @property
    def system_prompt(self):
        if self.window_scope is not None:
            from .live.scope import PROMPT

            return PROMPT
        prompt = system_prompt(routing=self.routing is not None)
        if self.config.allow_global_input:
            prompt += (
                "\nOn macOS app.reopen() requests a background window only. To show an observed window to the "
                "user, use computer.show_window(window=ref) if supported. Check visibility and foreground. "
                "For an intended foreground click use computer.click(target=app.point((x, y), window=ref)) "
                "directly, including when onScreen=false. Never use desktop coordinates for a window image. "
                "On split buttons, distinguish the primary icon from its dropdown label. "
                "After a dispatched navigation click, check computer.list_windows(app_name=display_name) "
                "and inspect any new window before deciding on another action."
            )
        if self.config.continuous_observation:
            prompt += (
                "\nGroup already determined operations into one computer_use script. Recheck after navigation. "
                "For independent Element clicks with a separate final read, use .click(observe=False). "
                "After interruption inspect current state before deciding what remains. Never repeat uncertain input."
            )
        return prompt

    def emit(self, kind, data):
        if self.on_event is not None:
            try:
                self.on_event(kind, data)
            except Exception:
                logger.exception("Computer Use observer failed after %s", kind)

    async def check_desktop(self):
        if not self.config.check_desktop or self._desktop_checked:
            return
        async with self._desktop_check_lock:
            if self._desktop_checked:
                return
            self.emit("desktop_check", {})
            try:
                async with asyncio.timeout(45):
                    result = await self.connection.call(
                        "computer_use", {"code": "len(computer.list_apps())", "title": "Check application catalogue"}
                    )
            except Exception as error:  # noqa: BLE001 - this opted-in probe is diagnostic
                self.emit("desktop_check_failed", {"error": str(error) or type(error).__name__})
            else:
                if result.isError:
                    detail = next((block.text for block in reversed(result.content) if block.type == "text"), "")
                    self.emit("desktop_check_failed", {"error": detail[-1000:] or "Application catalogue unavailable."})
            self._desktop_checked = True

    async def call(self, name, inputs):
        if self.window_scope is not None and name != "computer_use_reset":
            if name != "computer_use" or not isinstance(inputs, dict) or set(inputs) != {"clicks"}:
                return ToolOutput(
                    success=False, data={"content": "仅接受 clicks 数组。"}, error="invalid window action"
                )
            try:
                clicks = inputs.get("clicks")
                code = await self.window_scope.script(clicks)
            except ValueError as exc:
                return ToolOutput(success=False, data={"content": str(exc)}, error=str(exc))
            inputs = {"code": code, "title": "操作目标窗口" if clicks else "读取目标窗口"}
            result = await self.execute(name, inputs)
            self.window_scope.reconcile(clicks, result.data.get("mcp_result"))
            if result.success:
                self.window_scope.controls, summary = catalogue(result.data["mcp_result"])
                result.data["content"] = summary
            return result
        return await self.execute(name, inputs)

    async def execute(self, name, inputs):
        code = inputs.get("code") if isinstance(inputs, dict) else None
        watch = name == "computer_use" and self.window_scope is None and isinstance(code, str)
        if not watch:
            self.recovery.reset()
        else:
            message = self.recovery.before(code)
            if message:
                self.emit("desktop_recovery", {"reason": "repeated_cycle"})
                return ToolOutput(success=False, data={"content": message}, error=message)
        if name == "route_task":
            self.emit("tool_call", {"name": name, "arguments": inputs})
            output = await self.route_task(inputs)
            self.emit(
                "tool_result",
                {
                    "name": name,
                    "result": {
                        "success": output.success,
                        "route": output.data["route"],
                        "diagnostics": output.data["diagnostics"],
                        "error": output.error,
                    },
                },
            )
            return output
        self.emit("tool_call", {"name": name, "arguments": inputs})
        pause = self._pause if name == "computer_use" else None
        if pause is not None:
            try:
                advisory = await pause.wait(self.emit)
            except asyncio.CancelledError:
                self.emit(
                    "tool_cancelled",
                    {"name": name, "effect": "none", "error": "Call cancelled before dispatch."},
                )
                raise
            if advisory is not None:
                result = {"isError": True, "content": [{"type": "text", "text": advisory}]}
                self.emit("tool_result", {"name": name, "result": result})
                return ToolOutput(success=False, data={"content": advisory}, error=advisory)
        started = time.monotonic()
        try:
            result = await self.connection.call(name, inputs)
        except asyncio.CancelledError:
            self.emit("tool_cancelled", {"name": name, "effect": "possible"})
            self._record_gui_sample(name, inputs, started, None, ())
            raise
        except Exception as error:
            logger.exception("Computer Use tool transport failed")
            self.emit("tool_error", {"name": name, "error": str(error), "effect": "possible"})
            self._record_gui_sample(name, inputs, started, None, ())
            raise
        completed = time.monotonic()
        raw = result.model_dump(mode="json", by_alias=True, exclude_none=True)
        self._record_gui_sample(name, inputs, started, result.isError is False, _meta_receipts(raw))
        self.emit("tool_result", {"name": name, "result": raw})
        converted = extract_mcp_tool_result_content(result, include_image_content=True, tool_name=name)
        data = converted.data if hasattr(converted, "data") else {"content": converted or ""}
        # The MCP extractor wraps text-only failures in a result envelope.
        # Keep their text in the same model-facing format as successful replies.
        error_text = data.get("result")
        if result.isError and set(data) == {"result"} and isinstance(error_text, str):
            data = {"content": error_text}
        images = [block for block in raw["content"] if block["type"] == "image"]
        for index, (item, block) in enumerate(zip(data.get("multimodal", ()), images), start=1):
            metadata = block.get("_meta", {}).get("computer-use", {})
            identifier = metadata.get("imageId", str(index))
            caption = metadata.get("caption", "")
            # The framework renders source_path beside each image, including
            # images forwarded in a separate multimodal message.
            label = f"Image {identifier}"
            after_action = metadata.get("capturedAfterAction")
            if _integer(after_action) and after_action > 0:
                label += f"\nCaptured after Action #{after_action}."
            item["source_path"] = label + (f"\n{caption}" if caption else "")
            scope = metadata.get("observationScope")
            if isinstance(scope, str) and scope:
                item["observation_scope"] = scope
        data = {**data, "content": render_payload_text(data) or "Execution returned no text."}
        data = {**data, "mcp_result": raw}
        tool_metadata = raw.get("_meta", {}).get("computer-use")
        progress = tool_metadata.get("progress") if isinstance(tool_metadata, dict) else None
        if isinstance(progress, dict) and _integer(progress.get("executionId")):
            data["execution_progress"] = progress
            if pause is not None:
                pause.record_input(started, completed, progress)
        data, error = annotate_result(data, getattr(converted, "error", None))
        if watch and not result.isError and any(isinstance(t, ConditionalClickTool) for t in self.tools):
            hint = conditional_click.guidance(data["content"])
            if hint and "click_when_ready" not in code:
                data["content"] += "\n\n" + hint
                self.emit("conditional_click_hint", {"tool": "click_when_ready"})
        if watch:
            advisory = self.recovery.observe(code, data.get("execution_progress"))
            if advisory:
                reason, guidance = advisory
                self.emit("desktop_recovery", {"reason": reason})
                data["content"] += "\n\n" + guidance
        return ToolOutput(success=not result.isError, data=data, error=error)

    def _record_gui_sample(self, name, inputs, started, success, receipts):
        routing = self.routing
        if routing is None or name != "computer_use" or self._route_depth > 0:
            return
        if not self.config.routing.auto_record_gui:
            return
        # Charge on top of the neutral per-op prior so disturbed samples cost more than quiet
        # ones; quiet samples still record the base prior, keeping the EMA unbiased.
        base = routing.store.priors.cost_prior.get(PathKind.GUI, 0.0)
        routing.store.record(
            OutcomeRecord(
                path_id=GUI_FALLBACK_ID,
                task=str(inputs.get("title") or "")[:200],
                latency_s=time.monotonic() - started,
                success=success,
                cost=base + (_gui_disturbance_cost(receipts) or 0.0),
                detail="operation-level sample of free computer_use",
            ),
            PathKind.GUI,
        )

    async def _run_routed_code(self, code):
        self._route_depth += 1
        try:
            output = await self.call("computer_use", {"title": "Routed path execution", "code": code})
        finally:
            self._route_depth -= 1
        data = output.data if isinstance(output.data, dict) else {}
        mcp_result = data.get("mcp_result")
        receipts = _meta_receipts(mcp_result) if isinstance(mcp_result, dict) else ()
        return CodeOutcome(output.success, data.get("content", ""), receipts)

    async def route_task(self, inputs):
        router = self.routing
        task = str(inputs.get("task") or "")
        result = None
        status, error = "completed", None
        if router is None:
            status, error = "disabled", "routing disabled"
        else:
            try:
                subtasks = inputs.get("subtasks")
                if subtasks is not None:
                    subtasks = [str(item) for item in subtasks]
                result = await router.route(
                    task,
                    app=inputs.get("app"),
                    arguments=inputs.get("arguments"),
                    subtasks=subtasks,
                    choose=inputs.get("choose"),
                )
            except Exception as exc:
                logger.exception("Routing failed")
                status, error = "error", str(exc) or type(exc).__name__
        route, diagnostics = _route_payload(task, result, status=status, error=error)
        return ToolOutput(
            success=status == "completed",
            data={
                "content": json.dumps(route, ensure_ascii=False, separators=(",", ":")),
                "route": route,
                "diagnostics": diagnostics,
            },
            error=error,
        )

    async def reset(self):
        return await self.call("computer_use_reset", {})

    async def close(self):
        if self._closing is None:
            self._closing = asyncio.create_task(self._close())
        await asyncio.shield(self._closing)

    async def _close(self):
        try:
            await self.connection.cancel_current()
            if self.connection.session is not None:
                async with asyncio.timeout(10):
                    await self.reset()
        finally:
            try:
                await self.connection.close()
            finally:
                for tool in self.tools:
                    if Runner.resource_mgr.get_tool(tool.card.id) is not None:
                        Runner.resource_mgr.remove_tool(tool.card.id)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        try:
            await self.close()
        except Exception:
            if exc_type is None:
                raise
            logger.exception("Computer Use cleanup failed while handling %s", exc_type.__name__)


def _route_payload(task, result=None, *, status="completed", error=None):
    """One route contract for caller, model and journal; ranking estimates stay diagnostic."""

    def plan_payload(plan):
        return {
            "task": plan.task,
            "decision": plan.decision,
            "selection": {"id": plan.chosen.path.id, "kind": str(plan.chosen.path.kind)} if plan.chosen else None,
            "candidates": [
                {
                    "id": candidate.path.id,
                    "kind": str(candidate.path.kind),
                    "eligible": candidate.eligible,
                    "reasons": list(candidate.reasons),
                }
                for candidate in plan.candidates
            ],
            "subtasks": [{"index": subtask.index, **plan_payload(subtask.plan)} for subtask in plan.subtasks],
            "reason": plan.reason,
        }

    def plan_diagnostics(plan):
        return {
            "candidates": [
                {"id": candidate.path.id, "score": candidate.score, "breakdown": candidate.breakdown}
                for candidate in plan.candidates
            ],
            "subtasks": [{"index": subtask.index, **plan_diagnostics(subtask.plan)} for subtask in plan.subtasks],
        }

    route = {
        "task": task,
        "routing_status": status,
        "decision": None,
        "selection": None,
        "candidates": [],
        "subtasks": [],
        "next": {"action": "observe", "tool": "computer_use", "subtask_index": None},
        # An exception can occur after dispatch; absence of a result cannot prove no effect.
        "outcome": {"success": None, "dispatched": None if status == "error" else False, "executions": []},
        "reason": error or "",
        "error": error,
    }
    diagnostics = {"candidates": [], "subtasks": []}
    if result is None:
        if status == "disabled":
            route["next"].update(action="configure_routing", tool=None)
        return route, diagnostics

    route.update(plan_payload(result.plan))
    route["reason"] = result.summary or result.plan.reason
    executions = result.executions
    route["outcome"] = {
        "success": result.success if executions or result.success is True else None,
        "dispatched": any(execution.dispatched for execution in executions),
        "executions": [
            {
                "path_id": execution.path_id,
                "status": str(execution.status),
                "dispatched": execution.dispatched,
                "verdict": str(execution.verdict),
                "latency_s": execution.latency_s,
                "error": execution.error,
                "output": execution.output[:2000],
            }
            for execution in executions
        ],
    }
    diagnostics = plan_diagnostics(result.plan)
    next_step = route["next"]
    if result.plan.decision == "refuse":
        next_step.update(action="ask_user", tool=None)
    elif result.success is True:
        next_step.update(action="done", tool=None)
    elif any(
        execution.status is ExecutionStatus.EFFECT_UNKNOWN
        or (execution.dispatched and execution.verdict is Verdict.UNKNOWN)
        for execution in executions
    ):
        # Keep the default read-before-retry instruction whenever effects are uncertain.
        pass
    elif result.success is False or (executions and not executions[-1].dispatched):
        next_step.update(action="replan", tool="route_task")
    elif result.plan.chosen and result.plan.chosen.path.id == GUI_FALLBACK_ID:
        next_step.update(action="continue")
    elif result.plan.decision == "decompose":
        # Decomposition stops at its first uncompleted subtask. Unknown dispatched
        # effects were handled above, so the first GUI fallback is the pending goal.
        for subtask in result.plan.subtasks:
            if subtask.plan.chosen and subtask.plan.chosen.path.id == GUI_FALLBACK_ID:
                next_step.update(action="continue", subtask_index=subtask.index)
                break
    return route, diagnostics
