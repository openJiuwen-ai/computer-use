# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Task-level routing: discover, filter, score, decide (execute/decompose/refuse), execute, verify, record."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace

from .executors import (
    CodeOutcome,
    CodeRunner,
    ObservationOutput,
    PathArgumentError,
    execute_api,
    execute_cli,
    execute_sdk,
    substitute,
    validate_arguments,
)
from .metrics import MetricPriors, PathMetricsStore
from .paths import (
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


@dataclass
class _PlanNotices:
    recovered: list[str] = field(default_factory=list)
    captures: dict[int, str] = field(default_factory=dict)
    worker: tuple[str, int] | None = None

    def record(self, script: CodeOutcome | None):
        # A replacement worker may reuse an identical variable for a
        # different capture. A lost response cannot confirm the old binding.
        worker = script.worker if script else None
        if self.captures and self.worker != worker:
            self.captures.clear()
            self.recovered.append("\nDo not use earlier capture variables after a reset or lost connection.")
        self.worker = worker
        if script and worker is not None:
            self.captures.update(script.captures)
            if script.observation:
                self.captures.update(script.observation.captures)
            if script.capture_floor:
                self.captures = {n: note for n, note in self.captures.items() if n >= script.capture_floor}

    def summary(self, stopped: bool):
        notes = [] if stopped else list(self.captures.values())
        if len(notes) > 4:
            notes[2:-2] = [f"\n{len(notes) - 4} additional capture notices omitted."]
        return "".join(self.recovered + notes)


@dataclass(frozen=True)
class _Verification:
    verdict: Verdict
    detail: str
    user_stopped: bool = False
    recovery: str = ""
    observation: str = ""

    @classmethod
    def stopped(cls, script, *, observing=False):
        # A cancelled verification cannot change a completed dispatch into
        # a cancelled action. It still stops this route and later subtasks.
        subject = "the confirmation read" if observing else "this execution"
        if script.stop == "recovered":
            if observing and script.recovery:
                return cls(Verdict.UNKNOWN, script.recovery.lstrip(), True)
            subject = "an earlier execution"
        recovery = script.recovery if observing else ""
        if observing and script.stop == "current" and script.diagnostic:
            recovery = "\n" + script.diagnostic + recovery
        return cls(Verdict.UNKNOWN, f"The user stopped {subject}. Do not continue.", True, recovery)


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
    ) -> RoutePlan:
        if subtasks:
            return await self._plan_decomposition(task, app=app, subtasks=subtasks)
        candidates = await self._candidates(task, app=app, arguments=arguments)
        return await self._decide(task, candidates, choose, arguments)

    async def _decide(
        self, task: str, candidates: list[RouteCandidate], choose: str | None, arguments: dict | None
    ) -> RoutePlan:
        if choose is not None:
            return await self._resolve_choice(task, candidates, choose, arguments or {})
        eligible = [candidate for candidate in candidates if candidate.eligible]
        if not eligible:
            return RoutePlan(task=task, decision="refuse", candidates=tuple(candidates), reason="no eligible path")
        chosen = max(eligible, key=lambda candidate: candidate.score)
        if chosen.score >= self.config.policy.min_confidence:
            return RoutePlan(task=task, decision="execute", chosen=chosen, candidates=tuple(candidates))
        fallback = next((c for c in eligible if c.path.id == gui_fallback_path().id), None)
        if fallback is not None and await self._fallback_unproven(fallback):
            return RoutePlan(
                task=task,
                decision="refuse",
                candidates=tuple(candidates),
                reason=(
                    f"best path {chosen.path.id} is below the routing threshold "
                    "and GUI fallback success rate is unproven"
                ),
            )
        if fallback is not None:
            return RoutePlan(
                task=task,
                decision="execute",
                chosen=fallback,
                candidates=tuple(candidates),
                reason="no path reaches the routing threshold; using GUI fallback",
            )
        return RoutePlan(
            task=task,
            decision="refuse",
            candidates=tuple(candidates),
            reason="no path reaches the routing threshold and GUI fallback is unavailable",
        )

    async def execute_plan(self, plan: RoutePlan, arguments: dict | None = None) -> RouteResult:
        # A successful confirmation may carry a lost reply. A later subtask
        # replaces the summary, so attach these notices once to the whole plan.
        notices = _PlanNotices()
        result = await self._execute_plan(plan, arguments, notices)
        suffix = notices.summary(result.user_stopped)
        return replace(result, summary=result.summary + suffix) if suffix else result

    async def _execute_plan(self, plan: RoutePlan, arguments: dict | None, notices: _PlanNotices) -> RouteResult:
        if plan.decision == "refuse":
            return RouteResult(plan=plan, success=False, summary=plan.reason or "refused")
        if plan.decision == "decompose":
            executions: list[RouteExecution] = []
            for subtask in plan.subtasks:
                result = await self._execute_plan(subtask.plan, arguments, notices)
                executions.extend(result.executions)
                if result.success is not True:
                    summary = f"subtask {subtask.index} ({subtask.goal}) did not succeed: {result.summary}"
                    return RouteResult(
                        plan=plan, executions=tuple(executions), success=result.success, summary=summary,
                        user_stopped=result.user_stopped,
                    )
            return RouteResult(plan=plan, executions=tuple(executions), success=True, summary="all subtasks succeeded")
        chosen = plan.chosen
        if chosen is None:
            return RouteResult(plan=plan, success=False, summary="execute decision without a chosen path")
        if chosen.path.id == gui_fallback_path().id:
            return RouteResult(
                plan=plan,
                success=None,
                summary="GUI fallback selected; no GUI task has been dispatched",
            )
        validation_error = False
        try:
            execution, script = await self._dispatch(chosen.path, arguments or {})
        except PathArgumentError as error:
            validation_error = True
            script = None
            execution = RouteExecution(
                path_id=chosen.path.id,
                status=ExecutionStatus.FAILED,
                dispatched=False,
                latency_s=0.0,
                error=str(error),
            )
        if script is not None or (chosen.path.sdk and execution.status is ExecutionStatus.EFFECT_UNKNOWN):
            notices.record(script)
        check = await self._verify(chosen.path, execution, arguments or {}, script, notices)
        unsent = script is not None and script.dispatched is False
        if check.user_stopped or unsent:
            success, verdict = None, Verdict.UNKNOWN
        else:
            success, verdict = _outcome_success(execution.status, check.verdict, validation_error)
        execution = replace(
            execution, verdict=verdict, detail=f"{execution.detail} {check.detail}".strip(),
            observation=check.observation
        )
        failure = None
        if check.user_stopped:
            failure = FailureClass.CANCELLED
        elif validation_error:
            failure = FailureClass.VALIDATION
        elif success is False:
            mismatch = verdict is Verdict.FAIL and (script is None or script.success)
            failure = FailureClass.VERIFICATION if mismatch else FailureClass.EXECUTION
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
        summary = check.detail if check.user_stopped or unsent else _summarize(execution, success, check.detail)
        if check.recovery:
            notices.recovered.append(check.recovery)
        return RouteResult(
            plan=plan, executions=(execution,), success=success, summary=summary, user_stopped=check.user_stopped,
        )

    async def route(
        self,
        task: str,
        *,
        app: str | None = None,
        arguments: dict | None = None,
        subtasks: list[str] | None = None,
        choose: str | None = None,
    ) -> RouteResult:
        """Plan and, when the plan decides execution, run it in one call."""

        plan = await self.plan(task, app=app, arguments=arguments, subtasks=subtasks, choose=choose)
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
            reason=f"model chose {choose!r}",
        )

    async def _resolve_choice(
        self, task: str, candidates: list[RouteCandidate], choose: str, arguments: dict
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
        eligible, reason = await self._eligible(path, arguments)
        breakdown = score_path(path, self.store, self.config.weights).as_dict()
        match = RouteCandidate(
            path=path,
            score=breakdown["score"],
            eligible=eligible,
            reasons=() if eligible else (reason,),
            breakdown=breakdown,
        )
        return self._chosen_plan(task, [*candidates, match], choose)

    async def _plan_decomposition(self, task: str, *, app: str | None, subtasks: list[str]) -> RoutePlan:
        if not subtasks or len(subtasks) > self.config.policy.max_subtasks:
            return RoutePlan(
                task=task,
                decision="refuse",
                reason=f"subtasks must number 1..{self.config.policy.max_subtasks}",
            )
        plans = []
        for index, goal in enumerate(subtasks):
            sub_plan = await self.plan(goal, app=app)
            if sub_plan.decision == "refuse":
                return RoutePlan(
                    task=task,
                    decision="refuse",
                    reason=f"subtask {index} ({goal}) has no route: {sub_plan.reason}",
                )
            plans.append(SubtaskPlan(index=index, goal=goal, plan=sub_plan))
        return RoutePlan(task=task, decision="decompose", subtasks=tuple(plans), reason=f"{len(plans)} subtasks routed")

    async def _candidates(self, task: str, *, app: str | None, arguments: dict | None) -> list[RouteCandidate]:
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
            eligible, reason = await self._eligible(path, arguments or {})
            breakdown = score_path(path, self.store, self.config.weights).as_dict()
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

    async def _eligible(self, path: TaskPath, arguments: dict) -> tuple[bool, str]:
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

    async def _verify(
        self, path: TaskPath, execution: RouteExecution, arguments: dict, script: CodeOutcome | None,
        notices: _PlanNotices,
    ) -> _Verification:
        if script is not None and script.stop:
            return _Verification.stopped(script)
        if script is not None and (script.effect_unknown or script.dispatched is not True):
            # A match in a partial reply may describe only the first action.
            return _Verification(Verdict.UNKNOWN, execution.error)
        spec = path.verify
        if spec is not None and spec.kind == "gui_observe":
            return await self._verify_gui_observe(spec, execution, arguments, notices)
        if script is not None:
            checks_output = spec is not None and spec.kind in ("output_contains", "output_regex", "json_field")
            if not script.success and checks_output:
                # A diagnostic or a print before failure cannot satisfy the
                # output contract of the failed script.
                return _Verification(Verdict.FAIL, "script failed before producing a successful result")
            # An excerpt can manufacture an end-of-input regex match or
            # change JSON validity. Only the delivered script has those facts.
            evidence = {"output": script.output, "receipts": list(script.receipts)}
        else:
            evidence = _evidence(execution)
        return _Verification(*await verify(spec, evidence))

    async def _verify_gui_observe(
        self, spec: VerifySpec, execution: RouteExecution, arguments: dict, notices: _PlanNotices
    ) -> _Verification:
        blocked = _gui_observe_block(spec, execution, self._run_code is not None)
        if blocked is not None:
            return _Verification(Verdict.UNKNOWN, blocked)
        try:
            code = substitute(spec.field, arguments)
        except PathArgumentError as error:
            return _Verification(Verdict.UNKNOWN, f"gui_observe argument error: {error}")
        try:
            outcome = await self._run_code(code)
        except Exception as error:  # pylint: disable=broad-exception-caught  # transport failure: no evidence either way
            notices.record(None)
            return _Verification(Verdict.UNKNOWN, f"gui_observe read unavailable: {error}")
        notices.record(outcome)
        if outcome.stop:
            return _Verification.stopped(outcome, observing=True)
        if outcome.success:
            verdict, detail = _observation_verdict(spec, outcome)
        else:
            # An earlier tree can still be useful, but cannot confirm a failed script.
            verdict, detail = Verdict.UNKNOWN, "gui_observe read failed"
            if outcome.diagnostic:
                detail += f": {outcome.diagnostic}"
        match = str(spec.expect) if verdict is Verdict.PASS else ""
        excerpt = _confirmation_excerpt(outcome.observation, match) if outcome.observation else ""
        return _Verification(verdict, detail, recovery=outcome.recovery, observation=excerpt)

    async def _fallback_unproven(self, fallback: RouteCandidate) -> bool:
        attempts = self.store.snapshot(fallback.path.id, fallback.path.kind).attempts
        return (
            attempts >= self.config.policy.refuse_after_attempts
            and fallback.breakdown.get("success", 1.0) < self.config.policy.refuse_floor
        )

    async def _dispatch(self, path: TaskPath, arguments: dict) -> tuple[RouteExecution, CodeOutcome | None]:
        if path.api is not None:
            return await execute_api(path, arguments), None
        if path.cli is not None:
            return await execute_cli(path, arguments), None
        if self._run_code is None:
            return RouteExecution(
                path_id=path.id,
                status=ExecutionStatus.FAILED,
                dispatched=False,
                latency_s=0.0,
                error="no code runner available for sdk/gui path",
            ), None
        return await execute_sdk(path, arguments, self._run_code)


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


def _gui_observe_block(spec: VerifySpec, execution: RouteExecution, has_runner: bool) -> str | None:
    """Only a completed execution may be re-read: observing a failed or undispatched path
    would fire a real session call for nothing and mislabel EXECUTION failures as VERIFICATION."""

    if execution.status is not ExecutionStatus.COMPLETED:
        return f"execution {execution.status.value}; target state not re-read"
    if not has_runner:
        return "gui_observe verifier needs a code runner"
    if not isinstance(spec.field, str) or not spec.field:
        return "gui_observe verifier needs observation code in 'field'"
    return None


def _observation_verdict(spec: VerifySpec, outcome: CodeOutcome) -> tuple[Verdict, str]:
    if not str(spec.expect):
        return Verdict.PASS, "observation completed"
    observation = outcome.observation
    evidence = observation.searchable if observation else ((None, outcome.output),)
    if any(str(spec.expect) in text for _, text in evidence):
        return Verdict.PASS, f"observation contains {spec.expect!r}"
    if observation and observation.incomplete:
        if observation.captures:
            return Verdict.UNKNOWN, "deferred confirmation. Inspect the retained read before retrying."
        return Verdict.UNKNOWN, "incomplete confirmation. Read the same target with full=True before retrying."
    if observation and str(spec.expect) in outcome.output:
        return Verdict.UNKNOWN, "only tool metadata or a block boundary matched. Check the target value directly."
    return Verdict.FAIL, f"observation missing {spec.expect!r}"


def _confirmation_excerpt(observation: ObservationOutput, needle: str) -> str:
    # Once the worker has delivered a change, the next read can be unchanged.
    # Show that change now, without displacing the original action receipts.
    blocks = observation.blocks
    if not blocks:
        return ""
    body, fragment = next(
        ((block, part) for block, part in reversed(observation.searchable) if block and needle and needle in part),
        (None, ""),
    )
    note = ""
    if needle and body is None:
        # A focused print may have checked the same capture's full SDK text.
        # Preserve its actual match without copying unrelated script output.
        sample = repr(needle)
        if len(sample) > 180:
            sample = sample[:179] + "…"
        note = f"[Script output matched {sample}.]\n"
    text = "\n\n".join(blocks)
    if len(note) + len(text) <= 1500:
        return note + text
    note += "[Observation excerpt. Read the same target with full=True for omitted context.]\n"
    body = body or blocks[-1]
    room = 1500 - len(note)
    offset = body.find(fragment) + fragment.find(needle)
    if offset + len(needle) <= room or offset < 0:
        return note + body[:room]
    head = body[:180] + "\n…\n"
    start = max(0, offset - min(100, max(0, room - len(head) - len(needle))))
    return note + head + body[start:start + room - len(head)]


def _summarize(execution: RouteExecution, success: bool | None, verdict_detail: str) -> str:
    if success:
        return f"{execution.path_id}: success in {execution.latency_s:.1f}s"
    detail = execution.error or (verdict_detail[:360] + "…" if len(verdict_detail) > 360 else verdict_detail)
    if success is None:
        return f"{execution.path_id}: effect unknown ({detail or 'no response'})"
    return f"{execution.path_id}: failed ({detail})"


async def _maybe_await(value):
    if asyncio.iscoroutine(value) or isinstance(value, Awaitable):
        return await value
    return value
