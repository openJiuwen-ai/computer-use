# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Task-level routing: discover, filter, score, decide (execute/decompose/refuse), execute, verify, record."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace

from .executors import (
    CodeRunner,
    PathArgumentError,
    execute_api,
    execute_cli,
    execute_sdk,
    substitute,
    template_runners,
    validate_arguments,
)
from .metrics import MetricPriors, PathMetricsStore
from .paths import (
    GUI_FALLBACK_ID,
    ExecutionStatus,
    FailureClass,
    OutcomeRecord,
    RouteCandidate,
    RouteExecution,
    RoutePlan,
    RouteResult,
    SubtaskPlan,
    TaskPath,
    Verdict,
    VerifySpec,
    gui_fallback_metric_id,
    gui_fallback_path,
)
from .registry import PathRegistry
from .scorer import ScoreWeights, score_path
from .verifiers import verify

ConfirmCallback = Callable[[TaskPath, dict], Awaitable[bool]]
PreconditionProbe = Callable[[str], Awaitable[bool] | bool]


@dataclass(frozen=True, kw_only=True)
class RoutingPolicy:
    min_confidence: float = 0.45
    refuse_floor: float = 0.2  # refuse only when even the GUI fallback posterior stays below this
    refuse_after_attempts: int = 5
    allow_destructive: bool = False
    max_subtasks: int = 8
    task_keywords: int = 6


@dataclass(frozen=True, kw_only=True)
class RouterConfig:
    policy: RoutingPolicy = field(default_factory=RoutingPolicy)
    weights: ScoreWeights = field(default_factory=ScoreWeights)
    priors: MetricPriors = field(default_factory=MetricPriors)
    global_input_allowed: bool = True  # mirrors AgentConfig.allow_global_input


class Router:
    """Owns candidate selection and execution; metrics are owned by PathMetricsStore."""

    def __init__(
        self,
        registry: PathRegistry | None = None,
        config: RouterConfig | None = None,
        *,
        store: PathMetricsStore | None = None,
        run_code: CodeRunner | None = None,
        confirm: ConfirmCallback | None = None,
        probe: PreconditionProbe | None = None,
    ):
        self.registry = registry or PathRegistry()
        self.config = config or RouterConfig()
        self.store = store or PathMetricsStore(self.config.priors)
        self._run_code = run_code
        self._confirm = confirm
        self._probe = probe

    async def plan(
        self,
        task: str,
        *,
        app: str | None = None,
        arguments: dict | None = None,
        subtasks: list[str] | None = None,
        choose: str | None = None,
        desktop: str = "computer",
    ) -> RoutePlan:
        if desktop not in ("computer", "agent_computer"):
            raise ValueError("desktop must be computer or agent_computer")
        if subtasks:
            plan = await self._plan_decomposition(task, app=app, subtasks=subtasks, desktop=desktop)
        else:
            candidates = await self._candidates(task, app=app, arguments=arguments, desktop=desktop)
            plan = await self._decide(task, candidates, choose, arguments, desktop)
        return replace(plan, desktop=desktop)

    async def _decide(
        self, task: str, candidates: list[RouteCandidate], choose: str | None, arguments: dict | None, desktop: str
    ) -> RoutePlan:
        if choose is not None:
            return await self._resolve_choice(task, candidates, choose, arguments or {}, desktop)
        eligible = [candidate for candidate in candidates if candidate.eligible]
        if not eligible:
            return RoutePlan(task=task, decision="refuse", candidates=tuple(candidates), reason="no eligible path")
        chosen = max(eligible, key=lambda candidate: candidate.score)
        if chosen.score >= self.config.policy.min_confidence:
            return RoutePlan(task=task, decision="execute", chosen=chosen, candidates=tuple(candidates))
        fallback = next((c for c in eligible if c.path.id == GUI_FALLBACK_ID), None)
        if fallback is None:
            return RoutePlan(
                task=task,
                decision="refuse",
                candidates=tuple(candidates),
                reason=(f"no path reaches confidence {self.config.policy.min_confidence} "
                        "and GUI fallback is unavailable"),
            )
        attempts = self.store.snapshot(gui_fallback_metric_id(desktop), fallback.path.kind).attempts
        if self._fallback_unproven(fallback, attempts):
            return RoutePlan(
                task=task,
                decision="refuse",
                candidates=tuple(candidates),
                reason=(
                    f"best path {chosen.path.id} score {chosen.score:.2f} below confidence "
                    f"{self.config.policy.min_confidence} and GUI fallback success rate is unproven "
                    f"({fallback.breakdown.get('success', 0):.2f} over {attempts} attempts)"
                ),
            )
        return RoutePlan(
            task=task,
            decision="execute",
            chosen=fallback,
            candidates=tuple(candidates),
            reason=f"no path reaches confidence {self.config.policy.min_confidence}; using GUI fallback",
        )

    async def execute_plan(self, plan: RoutePlan, arguments: dict | None = None) -> RouteResult:
        if plan.decision == "refuse":
            return RouteResult(plan=plan, success=False, summary=plan.reason or "refused")
        if plan.decision == "decompose":
            executions: list[RouteExecution] = []
            for subtask in plan.subtasks:
                result = await self.execute_plan(subtask.plan, arguments)
                executions.extend(result.executions)
                if result.success is not True:
                    summary = f"subtask {subtask.index} ({subtask.goal}) did not succeed: {result.summary}"
                    return RouteResult(plan=plan, executions=tuple(executions), success=result.success, summary=summary)
            return RouteResult(plan=plan, executions=tuple(executions), success=True, summary="all subtasks succeeded")
        chosen = plan.chosen
        if chosen is None:
            return RouteResult(plan=plan, success=False, summary="execute decision without a chosen path")
        if chosen.path.id == GUI_FALLBACK_ID:
            return RouteResult(
                plan=plan,
                success=None,
                summary=(
                    "gui fallback: no registered path justified itself; continue with computer_use"
                    + (" on agent_computer" if plan.desktop == "agent_computer" else "")
                ),
            )
        observation = _observation_code(chosen.path.verify, arguments or {})
        action, observe = template_runners(
            self._run_code,
            chosen.path,
            plan.desktop,
            keep_locals=chosen.path.sdk is not None and isinstance(observation, str),
        )
        validation_error = False
        try:
            execution = await self._dispatch(chosen.path, arguments or {}, action)
        except PathArgumentError as error:
            validation_error = True
            execution = RouteExecution(
                path_id=chosen.path.id,
                status=ExecutionStatus.FAILED,
                dispatched=False,
                latency_s=0.0,
                error=str(error),
            )
        verdict, verdict_detail = await self._verify(chosen.path, execution, observation, observe)
        success, verdict = _outcome_success(execution.status, verdict, validation_error)
        execution = RouteExecution(
            **{**execution.__dict__, "verdict": verdict, "detail": f"{execution.detail} {verdict_detail}".strip()}
        )
        failure = None
        if validation_error:
            failure = FailureClass.VALIDATION
        elif success is False:
            failure = FailureClass.VERIFICATION if verdict is Verdict.FAIL else FailureClass.EXECUTION
        self.store.record(
            OutcomeRecord(
                path_id=chosen.path.id,
                task=plan.task,
                latency_s=execution.latency_s,
                success=success,
                failure=failure,
                cost=execution.cost,
                detail=execution.error or execution.detail[:300],
            ),
            chosen.path.kind,
        )
        summary = _summarize(execution, success)
        return RouteResult(plan=plan, executions=(execution,), success=success, summary=summary)

    async def route(
        self,
        task: str,
        *,
        app: str | None = None,
        arguments: dict | None = None,
        subtasks: list[str] | None = None,
        choose: str | None = None,
        desktop: str = "computer",
    ) -> RouteResult:
        """Plan and, when the plan decides execution, run it in one call."""

        plan = await self.plan(task, app=app, arguments=arguments, subtasks=subtasks, choose=choose, desktop=desktop)
        if plan.decision == "refuse":
            return RouteResult(plan=plan, success=False, summary=plan.reason)
        return await self.execute_plan(plan, arguments)

    @staticmethod
    def _chosen_plan(task: str, candidates: list[RouteCandidate], choose: str) -> RoutePlan:
        """Model-directed choice: an explicit path id overrides score ranking, but never eligibility."""

        match = next((candidate for candidate in candidates if candidate.path.id == choose), None)
        if match is None:
            return RoutePlan(task=task, decision="refuse", candidates=tuple(candidates), reason=f"no path {choose!r}")
        if not match.eligible:
            return RoutePlan(
                task=task,
                decision="refuse",
                candidates=tuple(candidates),
                reason=f"chosen path {choose!r} is not eligible: {', '.join(match.reasons)}",
            )
        return RoutePlan(
            task=task,
            decision="execute",
            chosen=match,
            candidates=tuple(candidates),
            reason=f"model chose {choose!r} (score {match.score:.2f})",
        )

    async def _resolve_choice(
        self, task: str, candidates: list[RouteCandidate], choose: str, arguments: dict, desktop: str
    ) -> RoutePlan:
        """Resolve a model-chosen id even when app/keyword filtering excluded it from candidates."""

        match = next((candidate for candidate in candidates if candidate.path.id == choose), None)
        if match is not None:
            return self._chosen_plan(task, candidates, choose)
        path = self.registry.get(choose)
        if path is None:
            return RoutePlan(
                task=task,
                decision="refuse",
                candidates=tuple(candidates),
                reason=f"no registered path {choose!r}",
            )
        eligible, reason = await self._eligible(path, arguments, desktop)
        breakdown = score_path(path, self.store, self.config.weights).as_dict()
        match = RouteCandidate(
            path=path,
            score=breakdown["score"],
            eligible=eligible,
            reasons=() if eligible else (reason,),
            breakdown=breakdown,
        )
        return self._chosen_plan(task, [*candidates, match], choose)

    async def _plan_decomposition(self, task: str, *, app: str | None, subtasks: list[str], desktop: str) -> RoutePlan:
        if not subtasks or len(subtasks) > self.config.policy.max_subtasks:
            return RoutePlan(
                task=task,
                decision="refuse",
                reason=f"subtasks must number 1..{self.config.policy.max_subtasks}",
            )
        plans = []
        for index, goal in enumerate(subtasks):
            sub_plan = await self.plan(goal, app=app, desktop=desktop)
            if sub_plan.decision == "refuse":
                return RoutePlan(
                    task=task,
                    decision="refuse",
                    reason=f"subtask {index} ({goal}) has no route: {sub_plan.reason}",
                )
            plans.append(SubtaskPlan(index=index, goal=goal, plan=sub_plan))
        return RoutePlan(task=task, decision="decompose", subtasks=tuple(plans), reason=f"{len(plans)} subtasks routed")

    async def _candidates(
        self, task: str, *, app: str | None, arguments: dict | None, desktop: str
    ) -> list[RouteCandidate]:
        paths = self.registry.query(app=app)
        keywords = tuple(
            word.strip("，。,.!?？!") for word in task.split()[: self.config.policy.task_keywords] if word.strip()
        )
        if keywords:
            narrowed = self.registry.query(app=app, keywords=keywords)
            if narrowed:
                paths = narrowed
        fallback = gui_fallback_path()
        paths.append(fallback)
        candidates = []
        for path in paths:
            eligible, reason = await self._eligible(path, arguments or {}, desktop)
            metric_path = replace(fallback, id=gui_fallback_metric_id(desktop)) if path is fallback else path
            breakdown = score_path(metric_path, self.store, self.config.weights).as_dict()
            reasons = () if eligible else (reason,)
            if eligible:
                candidates.append(
                    RouteCandidate(path=path, score=breakdown["score"], eligible=True, breakdown=breakdown)
                )
            else:
                candidates.append(
                    RouteCandidate(
                        path=path, score=breakdown["score"], eligible=False, reasons=reasons, breakdown=breakdown
                    )
                )
        return candidates

    def _global_input_blocked(self, path: TaskPath) -> bool:
        return path.sdk is not None and path.sdk.requires_global_input and not self.config.global_input_allowed

    async def _eligible(self, path: TaskPath, arguments: dict, desktop: str) -> tuple[bool, str]:
        uses_gui = path.sdk is not None or path.verify is not None and path.verify.kind == "gui_observe"
        shared_template = not path.bind_desktop and path.id != GUI_FALLBACK_ID
        if desktop == "agent_computer" and uses_gui and shared_template:
            return False, ("this registered GUI template belongs to computer; "
                           "continue with computer_use on agent_computer")
        ok, reason = self.registry.check_preconditions(path)
        if ok and self._global_input_blocked(path):
            ok, reason = False, "path requires global input, disabled by the host (allow_global_input=False)"
        if not ok:
            return False, reason
        for precondition in path.preconditions:
            if self._probe is not None:
                try:
                    if not await _maybe_await(self._probe(precondition)):
                        return False, f"precondition failed: {precondition}"
                except Exception:
                    return False, f"precondition probe error: {precondition}"
        try:
            validate_arguments(path, arguments)
        except PathArgumentError as error:
            return False, str(error)
        if path.risk.value == "destructive":
            if not self.config.policy.allow_destructive and self._confirm is None:
                return False, "destructive path needs confirmation"
            if self._confirm is not None and not await _maybe_await(self._confirm(path, arguments)):
                return False, "destructive path denied by confirmation"
        return True, ""

    async def _verify(self, path: TaskPath, execution: RouteExecution, observation, observe) -> tuple[Verdict, str]:
        spec = path.verify
        if spec is None or spec.kind != "gui_observe":
            return await verify(spec, _evidence(execution))
        return await self._verify_gui_observe(spec, execution, observation, observe)

    @staticmethod
    async def _verify_gui_observe(
        spec: VerifySpec, execution: RouteExecution, observation, observe
    ) -> tuple[Verdict, str]:
        blocked = _gui_observe_block(spec, execution, observe is not None)
        if blocked is not None:
            return Verdict.UNKNOWN, blocked
        if isinstance(observation, PathArgumentError):
            return Verdict.UNKNOWN, f"gui_observe argument error: {observation}"
        try:
            outcome = await observe(observation)
        except Exception as error:  # pylint: disable=broad-exception-caught  # transport failure: no evidence either way
            return Verdict.UNKNOWN, f"gui_observe read unavailable: {error}"
        if not outcome.success:
            return Verdict.UNKNOWN, f"gui_observe read failed: {outcome.output[:200]}"
        return _observation_verdict(spec, outcome.output)

    def _fallback_unproven(self, fallback: RouteCandidate, attempts: int) -> bool:
        return (
            attempts >= self.config.policy.refuse_after_attempts
            and fallback.breakdown.get("success", 1.0) < self.config.policy.refuse_floor
        )

    @staticmethod
    async def _dispatch(path: TaskPath, arguments: dict, action) -> RouteExecution:
        if path.api is not None:
            return await execute_api(path, arguments)
        if path.cli is not None:
            return await execute_cli(path, arguments)
        if action is None:
            return RouteExecution(
                path_id=path.id,
                status=ExecutionStatus.FAILED,
                dispatched=False,
                latency_s=0.0,
                error="no code runner available for sdk/gui path",
            )
        return await execute_sdk(path, arguments, action)


def _evidence(execution: RouteExecution) -> dict:
    try:
        return json.loads(execution.detail) if execution.detail else {}
    except ValueError:
        return {"output": execution.output}


def _outcome_success(status: ExecutionStatus, verdict: Verdict, validation_error: bool) -> tuple[bool | None, Verdict]:
    """Map execution status and verdict onto the recorded outcome; UNKNOWN never fakes a failure."""

    if validation_error:
        return None, verdict  # caller error; must not degrade the path's success posterior
    if status is ExecutionStatus.COMPLETED:
        if verdict is Verdict.PASS:
            return True, verdict
        if verdict is Verdict.FAIL:
            return False, verdict
        return None, verdict  # outcome unconfirmed; excluded from the posterior instead
    if status is ExecutionStatus.EFFECT_UNKNOWN:
        return None, Verdict.UNKNOWN
    return False, verdict


def _observation_code(spec: VerifySpec | None, arguments: dict) -> str | PathArgumentError | None:
    if spec is not None and spec.kind == "gui_observe" and spec.field:
        try:
            return substitute(spec.field, arguments)
        except PathArgumentError as error:
            return error
    return None


def _gui_observe_block(spec: VerifySpec, execution: RouteExecution, has_runner: bool) -> str | None:
    """Only a completed execution may be re-read: observing a failed or undispatched path
    would fire a real session call for nothing and mislabel EXECUTION failures as VERIFICATION."""

    if execution.status is not ExecutionStatus.COMPLETED:
        return f"execution {execution.status.value}; target state not re-read"
    if not has_runner:
        return "gui_observe verifier needs a code runner"
    if not spec.field:
        return "gui_observe verifier needs observation code in 'field'"
    return None


def _observation_verdict(spec: VerifySpec, output: str) -> tuple[Verdict, str]:
    if not str(spec.expect):
        return Verdict.PASS, "observation completed"
    if str(spec.expect) in output:
        return Verdict.PASS, f"observation contains {spec.expect!r}"
    return Verdict.FAIL, f"observation missing {spec.expect!r}"


def _summarize(execution: RouteExecution, success: bool | None) -> str:
    if success is None:
        return f"{execution.path_id}: effect unknown ({execution.error or 'no response'})"
    if success:
        return f"{execution.path_id}: success in {execution.latency_s:.1f}s"
    return f"{execution.path_id}: failed ({execution.error or execution.detail})"


async def _maybe_await(value):
    if asyncio.iscoroutine(value) or isinstance(value, Awaitable):
        return await value
    return value


def render_plan(plan: RoutePlan) -> str:
    """Model-facing rendering of a plan with metric evidence."""

    lines = [f"task: {plan.task}", f"decision: {plan.decision}"]
    if plan.reason:
        lines.append(f"reason: {plan.reason}")
    for candidate in sorted(plan.candidates, key=lambda item: item.score, reverse=True):
        marker = "*" if plan.chosen is candidate else "-"
        state = "eligible" if candidate.eligible else f"ineligible ({', '.join(candidate.reasons)})"
        breakdown = candidate.breakdown
        lines.append(
            f"{marker} {candidate.path.id} [{candidate.path.kind}] {state} score={candidate.score:.2f} "
            f"success~{breakdown.get('success', 0):.2f} time~{breakdown.get('expected_latency_s', 0):.1f}s "
            f"cost~{breakdown.get('expected_cost', 0)}"
        )
    for subtask in plan.subtasks:
        lines.append(f"  subtask {subtask.index}: {subtask.goal} -> {subtask.plan.decision}")
    if plan.decision == "execute" and plan.chosen is not None:
        lines.append(f"next: execute {plan.chosen.path.id} (result included when already executed)")
    elif plan.decision == "refuse":
        lines.append("next: explain the reason to the user and ask how to proceed; do not force GUI operations")
    return "\n".join(lines)
