# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Connection-local evidence for the current script and recent completions.

Only SDK write boundaries create steps. A cancelled RPC may have no tool
response at all, so the supervisor keeps the ordered facts it received before
the worker disappeared. No desktop object, code, image or command arguments
belong in this history.
"""

from collections import deque
from copy import deepcopy
from itertools import chain
from uuid import uuid4

from computer_use.protocol.primitives import is_exact_type

from .page_click import PageClick
from .receipts import process_preparation, process_preparation_lines

PROGRESS_HISTORY_LIMIT = 16
USER_STOP_NOTICE = "Execution stopped by the user (Esc)."
_TAIL = 8


def _fields(value, limits):
    return {key: value[key][:limit] for key, limit in limits.items() if isinstance(value.get(key), str)}


def _retained_receipt(receipt):
    """Retain the bound target and SDK's original control identity only."""
    item = _fields(receipt, {"status": 32, "target": 256, "intent": 64, "detail": 400, "scope_cleanup": 32})
    for key in ("number", "step"):
        if is_exact_type(receipt.get(key), int):
            item[key] = receipt[key]
    control = receipt.get("observed_control")
    if isinstance(control, dict):
        identity = _fields(control, {"role": 256, "identifier": 256, "name": 256})
        if isinstance(control.get("parent"), dict):
            identity["parent"] = _fields(control["parent"], {"role": 256, "identifier": 256})
        if identity:
            item["observed_control"] = identity
    return item


def _failure_summary(failure):
    item = _fields(failure, {"code": 128, "target": 256, "effect": 32, "scope_cleanup": 32})
    if isinstance(failure.get("receipt"), dict):
        item["receipt"] = _retained_receipt(failure["receipt"])
    return item


def _input_posted(impact):
    effects = impact.get("effects") if isinstance(impact, dict) else None
    return isinstance(effects, (list, tuple)) and any(
        isinstance(effect, dict)
        and effect.get("stage") == "input"
        and effect.get("device") in ("keyboard", "mouse")
        and effect.get("transport") in ("process", "globalHID")
        and effect.get("state") == "invoked"
        for effect in effects
    )


def _returned_post(step, command, value):
    """Keep only positive native submission evidence while the execute reply is outstanding."""
    if command["completion"] != "unknown" or not isinstance(value, dict):
        return
    if value.get("kind") != "input_activity" or value.get("version") != 1 or value.get("phase") != "didReturn":
        return
    if (
        value.get("nativeInvoked") is not True
        or value.get("device") not in ("keyboard", "mouse")
        or value.get("transport") not in ("process", "globalHID")
    ):
        return
    if value.get("eventRole") != "event":
        # Ending a held drag only posts an up. A rejected move can also
        # release the pair without moving it or confirming the drop.
        cleanup_release = value.get("eventRole") == "release" and value.get("stage") == "cleanup"
        if cleanup_release and value["device"] == "mouse" and value.get("intent") in ("drag_end", "drag_move"):
            command["mouseReleasePosted"] = True
        return
    if value.get("stage") == "preparation" and value["transport"] == "process":
        step.setdefault("processPreparation", {})[value["device"]] = "invoked"
    elif value.get("stage") == "input":
        # A down can precede a lost reply. A modifier can also precede
        # the requested key. Neither proves completion of the gesture.
        command["inputEventPosted"] = True


class ExecutionProgress:
    """A bounded tail of receipts and actual write attempts, numbered separately."""

    def __init__(self, session_id, execution_id, generation):
        self.identity = {"sessionId": session_id, "executionId": execution_id, "workerGeneration": generation}
        self.receipts = deque(maxlen=_TAIL)
        self.steps = deque(maxlen=_TAIL)
        self.omitted_posts = {}
        self.page_click = PageClick.optional()  # Never included in progress history.
        # History is bounded independently of live SDK calls. A slow write can
        # outlive the whole tail while another controller finishes its work.
        self._draining = {}
        self.receipt_count = self.dispatch_count = self.verified_count = self.step_count = 0

    @property
    def writing(self):
        return bool(self._draining) or any(step["completion"] == "running" for step in self.steps)

    def record_receipt(self, receipt):
        self.receipt_count += 1
        if receipt.get("status") == "dispatched":
            self.dispatch_count += 1
        elif receipt.get("status") == "verified":
            self.verified_count += 1
        item = _retained_receipt(receipt)
        if len(self.receipts) == _TAIL:
            # Receipt order can differ from step order. An automatic read may
            # still be running after its receipt falls out of the tail.
            oldest = self.receipts[0]
            for step in self.steps:
                if step["number"] == oldest.get("step") and "nativeRequest" in step and "number" in oldest:
                    step["receiptNumber"] = oldest["number"]
                    break
        self.receipts.append(item)
        active = self._draining.get(item.get("step"))
        if active is not None:
            active.pop("nativeRequest", None)

    def record_event(self, event):
        kind = event.get("kind")
        if kind == "sdk_observation_end":
            # A borrowed explicit capture or script-end read completes the
            # original step without reporting another write or restarting it.
            for step in reversed(self.steps):
                if step["operationId"] == event.get("operationId") and isinstance(event.get("observationStatus"), str):
                    step["observationStatus"] = event["observationStatus"][:32]
                    break
            return
        if kind == "write_start":
            if not is_exact_type(event.get("step"), int) or not isinstance(event.get("operationId"), str):
                return
            self.step_count = event["step"]
            if len(self.steps) == _TAIL:
                oldest = self.steps[0]
                if oldest["completion"] == "running":
                    active = {key: oldest[key] for key in ("operationId", "number", "completion")}
                    native = _unreceipted_native(oldest, self.receipts)
                    if native:
                        active["nativeRequest"] = native
                    self._draining[active["number"]] = active
                elif oldest.get("failure"):
                    self.omitted_posts.update(_step_posts(oldest, self.receipts))
            self.steps.append(
                {
                    "number": self.step_count,
                    "sourceId": event.get("sourceId") if is_exact_type(event.get("sourceId"), int) else None,
                    "operationId": event["operationId"][:64],
                    "completion": "running",
                }
            )
            return
        if not self.steps or kind not in {"sdk_operation_end", "command_start", "command_end", "backend_diagnostic"}:
            return
        if kind == "backend_diagnostic" and (event.get("partial") or not event.get("traceId")):
            return
        for step in chain(reversed(self.steps), self._draining.values()):
            if step["completion"] != "running":
                continue
            if kind in ("command_end", "backend_diagnostic"):
                command = step.get("nativeRequest")
                if command and command["traceId"] == event.get("traceId"):
                    if kind == "backend_diagnostic":
                        if self.page_click is not None:
                            self.page_click.record(command["traceId"], event.get("value"))
                        _returned_post(step, command, event.get("value"))
                        return
                    if event.get("stage") == "connection":
                        # A local lost-reply diagnostic ends the transport
                        # attempt. The native command can still be in flight.
                        return
                    command["completion"] = "finished"
                    # A drained error covers only this native request. The SDK
                    # step can still be cancelled after earlier preparation.
                    if event.get("stage") == "backend" and isinstance(event.get("failure"), dict):
                        command.update(_fields(event["failure"], {"effect": 32}))
                    result = event.get("result")
                    if isinstance(result, dict):
                        # One SDK step can prepare in a separate native request.
                        # Retain no free text, device IDs, or event parameters.
                        impact = result.get("impact")
                        sent = process_preparation(impact, step.get("processPreparation"))
                        # Terminal impact and live diagnostics use different
                        # pipes. Either can establish the same submission.
                        if _input_posted(impact):
                            command["inputEventPosted"] = True
                        if sent:
                            step["processPreparation"] = sent
                        for key in ("dispatch", "cleanup"):
                            if isinstance(result.get(key), str):
                                command[key] = result[key][:32]
                    return
                continue
            if step["operationId"] != event.get("operationId"):
                continue
            if kind == "command_start" and event.get("method") == "execute" and isinstance(event.get("traceId"), str):
                # This request can be preparation. Even a terminal native reply
                # does not prove that the requested input was sent.
                step["nativeRequest"] = {"traceId": event["traceId"][:64], "completion": "unknown"}
            elif kind == "sdk_operation_end":
                step["completion"] = "finished"
                if event.get("status") == "error":
                    step["failure"] = _failure_summary(event.get("failure") or {"effect": "unknown"})
                elif isinstance(event.get("outcome"), str):
                    step["outcome"] = event["outcome"][:32]
                    step.pop("nativeRequest", None)
                    step.pop("receiptNumber", None)
                    step.pop("processPreparation", None)
                if isinstance(event.get("observationStatus"), str):
                    step["observationStatus"] = event["observationStatus"][:32]
                if self._draining.pop(step["number"], None) is not None:
                    self.omitted_posts.update(_step_posts(step, self.receipts))
            return

    def link_delivered(self, content, observations):
        """Link only final blocks to receipts, independently of observation completeness."""
        if not self.receipts:
            return
        receipts = {item["number"]: item for item in self.receipts if "number" in item}
        marked = {
            item["index"]: item.get("capturedAfterAction")
            for item in observations
            if isinstance(item, dict) and is_exact_type(item.get("index"), int)
        }
        for index, block in enumerate(content):
            number = marked.get(index)
            if block["type"] == "image":
                number = block.get("_meta", {}).get("computer-use", {}).get("capturedAfterAction")
            if is_exact_type(number, int) and number in receipts:
                receipts[number].setdefault("deliveredBlocks", []).append(index)

    def _earlier_posts(self):
        # Only a closed failure has a stable receipt gap. A late receipt can
        # still settle a native event while its SDK operation remains open.
        posts = self.omitted_posts.copy()
        for active in self._draining.values():
            posts.update(_step_posts(active, self.receipts))
        return posts

    def pending_notice(self):
        note = incomplete_steps(self.steps, self.receipts, omitted=self._earlier_posts())
        return note + " Do not replay." if note else ""

    def snapshot(self, completion="running", *, failed=False, failure=None, stopped=False):
        record = {
            **self.identity,
            "completion": completion,
            "receiptCount": self.receipt_count,
            "dispatchCount": self.dispatch_count,
            "receipts": list(self.receipts),
        }
        if self.verified_count:
            record["verifiedCount"] = self.verified_count
        posts = self._earlier_posts()
        if posts:
            record["omittedStepPosts"] = posts
        if self.steps:
            record["stepCount"] = self.step_count
            record["steps"] = [
                {**step, "completion": "unknown"}
                if completion != "running" and step["completion"] == "running"
                else step
                for step in self.steps
            ]
        if stopped:
            record["stopReason"] = "user_stopped"
        if failed:
            record["isError"] = True
        if failure is not None:
            record["failure"] = _failure_summary(failure)
        return record


class ProgressHistory:
    """Owned by one MCP connection, independent of Python worker generations."""

    def __init__(self):
        self.session_id = uuid4().hex
        self.current = None
        self._records = deque(maxlen=PROGRESS_HISTORY_LIMIT)

    @property
    def latest(self):
        return self._records[-1] if self._records else None

    def start(self, execution_id, generation):
        self.current = ExecutionProgress(self.session_id, execution_id, generation)

    def finish(self, completion, *, interrupted=False, **details):
        record = self.current.snapshot(completion, **details)
        if interrupted and completion == "finished":
            # Acknowledging cleanup does not deliver the lost script response.
            record["replyInterrupted"] = True
        self._records.append(deepcopy(record))
        self.current = None
        return record

    def read(self, *, session_id=None, execution_id=None):
        """Never substitute an unrelated newer execution for a missing record."""
        latest = self.current.snapshot() if self.current is not None else self.latest
        if session_id is not None or execution_id is not None:
            if session_id != self.session_id or not is_exact_type(execution_id, int):
                return {"progress": None}
            if latest is None or latest["executionId"] != execution_id:
                latest = next((item for item in reversed(self._records) if item["executionId"] == execution_id), None)
            return {"progress": deepcopy(latest)}
        result = {"progress": latest}
        for item in reversed(self._records):
            if item.get("stopReason") or item["completion"] == "unknown" or item.get("replyInterrupted"):
                if latest is not item:
                    result["interruptedProgress"] = item
                break
        return deepcopy(result)


def without_delivery(record):
    """Block indices identify only the script response they were issued with."""
    result = dict(record)
    if isinstance(record.get("receipts"), list):
        result["receipts"] = [
            {key: value for key, value in receipt.items() if key != "deliveredBlocks"}
            for receipt in record["receipts"] if isinstance(receipt, dict)
        ]
    return result


def _unreceipted_native(step, receipts):
    # A connection failure can finish the SDK step without any native result.
    # A receipt for another step says nothing about this request.
    native = step.get("nativeRequest") or {}
    failure = step.get("failure") or {}
    if not native or (not failure and step.get("completion") not in ("running", "unknown")):
        return {}
    if (
        failure.get("receipt") or is_exact_type(step.get("receiptNumber"), int)
        or any(item.get("step") == step.get("number") for item in receipts if isinstance(item, dict))
    ):
        return {}
    return native


def _step_posts(step, receipts):
    native = _unreceipted_native(step, receipts)
    posts = {}
    if native.get("dispatch") == "partial":
        posts["partialDispatch"] = True
    elif native.get("inputEventPosted") is True:
        posts["inputEventPosted"] = True
    # A rejected drag move may still have released the held button.
    if native.get("mouseReleasePosted") is True:
        posts["mouseReleasePosted"] = True
    # A native unit may be preparation. Keep it separate from input events
    # reported by the driver and from the action receipts counted by the SDK.
    if native.get("dispatch") == "dispatched":
        posts["requestDispatched"] = True
    return posts


def unconfirmed_posts(record):
    """Bounded lower bounds for a compacted recovery notice, with no target data."""
    posts = aggregate_posts(record.get("omittedStepPosts"))
    for step in record.get("steps") or ():
        posts.update(_step_posts(step, record.get("receipts") or ()))
    return posts


_POST_MESSAGES = {
    "partialDispatch": "A native request was partially dispatched.",
    "requestDispatched": "A native request was dispatched, possibly for preparation.",
    "inputEventPosted": "An input event was posted.",
    "mouseReleasePosted": "A mouse release was posted.",
}


def aggregate_posts(omitted):
    """Only transfer positive evidence from compacted interruptions."""
    if not isinstance(omitted, dict):
        return {}
    return {key: True for key in _POST_MESSAGES if omitted.get(key) is True}


def post_notice(native, *, aggregate=False):
    parts = [_POST_MESSAGES[key] for key in aggregate_posts(native)]
    if not parts:
        return ""
    summary = "The full action is unconfirmed."
    if aggregate and len(parts) > 1:
        summary = "These reports may concern separate actions. Completion is unconfirmed."
    return " ".join((*parts, summary))


def incomplete_steps(steps, receipts, *, brief=False, omitted=None):
    """A later verified release cannot erase an earlier partial move."""
    latest = next((step for step in reversed(steps) if step.get("completion") in ("running", "unknown")), None)
    notices = []
    prior = post_notice(omitted, aggregate=True)
    if prior:
        notices.append(f"Earlier steps: {prior}")
    for step in steps:
        posts = _step_posts(step, receipts)
        # The interrupted step may already have ended with a native
        # non-dispatch and a cleanup result, but no action receipt.
        failed = step is steps[-1] and step.get("failure") and _unreceipted_native(step, receipts)
        if not posts and step is not latest and not failed:
            continue
        native = step.get("nativeRequest", {})
        outcome = "failed" if step.get("failure") else "completion unknown"
        message = f"Step #{step['number']} {outcome}."
        if native.get("dispatch"):
            message += f" Native request dispatch: {native['dispatch']}."
            for key in ("inputEventPosted", "mouseReleasePosted"):
                if posts.get(key):
                    message += " " + _POST_MESSAGES[key]
        elif posts:
            message += " " + post_notice(posts)
        elif native.get("completion") == "unknown":
            message += " Native request completion unknown."
        if native.get("effect"):
            message += f" Native request effect: {native['effect']}."
        if native.get("cleanup"):
            message += f" Native cleanup: {native['cleanup']}."
        notices.append(message)
        notices.extend(process_preparation_lines(step.get("processPreparation")))
    text = " ".join(notices)
    if brief and len(text) > 190:
        # A single step may have several preparation effects. A long list
        # also needs to retain events from earlier failed operations.
        events = unconfirmed_posts({"steps": steps, "receipts": receipts, "omittedStepPosts": omitted})
        step = f"Step #{latest['number']} completion unknown. " if latest else ""
        return (step + post_notice(events, aggregate=True)).rstrip()
    return text


def cooperative_stop_notice(progress):
    """A worker may catch a lost native reply before acknowledging Esc."""
    step = incomplete_steps(
        progress.get("steps", ()), progress.get("receipts", ()),
        brief=True, omitted=progress.get("omittedStepPosts"),
    )
    return f"{USER_STOP_NOTICE}\n{step}" if step else USER_STOP_NOTICE


def _execution_notice(earlier, *, lost, previous_turn=False):
    prefix = f"Execution #{earlier['executionId']}"
    stopped = earlier.get("stopReason") == "user_stopped"
    if earlier.get("completion") == "unknown":
        outcome = "completion unknown"
    elif stopped:
        outcome = "ended"
    elif earlier.get("completion") == "finished" and lost:
        outcome = "finished with an error" if earlier.get("isError") else "finished"
        outcome += " but its reply was lost"
    else:
        return ""
    receipts = earlier.get("receipts") or ()
    count = earlier.get("receiptCount")
    amount = str(count) if is_exact_type(count, int) else f"at least {len(receipts)}"
    suffix = ""
    for key, status in (("dispatchCount", "dispatched"), ("verifiedCount", "verified")):
        total = earlier.get(key)
        if is_exact_type(total, int) and total > 0:
            suffix += f" {total} {status}."
    if receipts and isinstance(receipts[-1], dict):
        item = receipts[-1]
        target = " ".join(str(item.get("target") or "").split())[:180]
        suffix += f" Last: {target} [{item.get('status', 'unknown')}]."
    for receipt in receipts:
        if isinstance(receipt, dict) and receipt.get("scope_cleanup") == "unknown":
            number = receipt.get("step")
            suffix += (
                f" Step #{number} scope cleanup unknown." if is_exact_type(number, int) else " Scope cleanup unknown."
            )
    steps = earlier.get("steps", ())
    gap = incomplete_steps(steps, receipts, omitted=earlier.get("omittedStepPosts"))
    if gap:
        suffix += " " + gap
    if steps and steps[-1].get("failure") and not _unreceipted_native(steps[-1], receipts):
        last = steps[-1]
        note = " ".join(process_preparation_lines(last.get("processPreparation")))
        if note:
            suffix += f" Step #{last['number']} failed. {note}"
    noun = "receipt" if count == 1 else "receipts"
    message = f"\n{prefix} {outcome}. Received {amount} action {noun}.{suffix}"
    if stopped and previous_turn:
        return message + " The user stopped that earlier request."
    return message + " Execution stopped by the user. Do not continue." if stopped else message


def interruption_notice(metadata, *, previous_turn=False):
    """Describe each lost response separately, including earlier undelivered recoveries."""
    latest = metadata.get("interruptedProgress") or metadata.get("progress")
    if not latest:
        return ""
    omitted = metadata.get("omittedInterruptions") or {}
    parts = []
    if omitted:
        parts.append(
            f"\n{omitted['count']} earlier interrupted replies omitted."
            f" Recorded at least {omitted['dispatchCount']} dispatched, {omitted['verifiedCount']} verified."
        )
        posted = post_notice(omitted, aggregate=True)
        if posted:
            parts.append(" " + posted)
    prior = metadata.get("earlierInterruptedProgress") or ()
    parts.extend(_execution_notice(item, lost=True, previous_turn=previous_turn) for item in prior)
    lost = bool(metadata.get("interruptedProgress") or latest.get("replyInterrupted"))
    parts.append(_execution_notice(latest, lost=lost, previous_turn=previous_turn))
    notice = "".join(parts)
    if previous_turn:
        if omitted.get("userStopped"):
            notice += " The user stopped an earlier request."
        return notice + " Missing receipts do not exclude input. Do not replay earlier actions." if notice else ""
    stopped = omitted.get("userStopped") or any(item.get("stopReason") == "user_stopped" for item in (*prior, latest))
    if stopped:
        return notice if notice.endswith("Do not continue.") else notice + " Stopped by the user. Do not continue."
    return notice + " Missing receipts do not exclude input. Do not replay." if notice else ""
