# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Worker-process entry point: persistent Python execution embedding the computer_use SDK."""

import argparse
import asyncio
import base64
import builtins
import hashlib
import io
import json
import logging
import os
import signal
import sys
import threading
import time
import types
from collections import deque
from contextvars import ContextVar
from dataclasses import replace
from itertools import islice, pairwise

from computer_use import Computer
from computer_use.client.execution import ExecutionCancellation, SessionExecutor, execution_scope
from computer_use.client.host import (
    disable_global_input_for_process,
    lookup_continuation_scope,
    set_action_handler,
    set_diagnostic_handler,
    set_drag_result_handler,
    set_execution_guard,
    set_observation_handler,
    set_preview_handler,
    set_text_page_handler,
)
from computer_use.client.images import (
    image_caption,
    image_delivered,
    image_metadata,
    image_output_scope,
    image_point_hints,
    require_image_delivery,
)
from computer_use.client.point_preview import point_preview_output
from computer_use.client.result_presentation import result_receipt
from computer_use.compile import ExperienceLibrary
from computer_use.diagnostics import _register_observation_diagnostic, _register_pipeline_transport
from computer_use.errors import ComputerUseError
from computer_use.identity import Record, WeakIdentityMap
from computer_use.interaction.read.presentation.actions.presentation import ActionPresentation
from computer_use.json import utf8
from computer_use.native.preview import latest_preview_sink
from computer_use.protocol.primitives import required_item
from computer_use.session.events import input_dispatched, observation_delivered
from computer_use.session.images import presented_capture
from computer_use.session.observation import (
    CapturedObservationText,
    LazyObservation,
    bind_observation_presentation,
    lazy_observation,
    observation_document,
    observation_marked,
    observation_presentation,
    observation_screenshot,
    peek_observation_text,
)
from computer_use.session.operations import (
    OperationDeadlineExceeded,
    application_activity_scope,
    current_operation_budget,
    operation_budget,
)
from computer_use.session.results import display_read_results, is_text_page, read_value_text
from computer_use.session.window_catalogue import native_window_identity
from computer_use.types import DragFeedback

from .drag_presentation import drag_result_record
from .image_delivery import ImageBudget, fit_image, prepare_image, project_document, visual_coordinates
from .image_presentation import PresentationImages, prepare_reprint
from .output import (
    ObservationOutput,
    ObservationPresenter,
    OutputBuffer,
    OutputReservation,
    compact_delivered_tree,
    observation_stdout,
    observed_window,
    scoped_window_image,
    script_selected_view,
)
from .preview.targets import PreviewTargets
from .receipts import failure_evidence, failure_text, receipt_evidence
from .receipts import receipt_summary as _receipt_summary
from .window_images import independent_window_images
from .worker_lifecycle import READY_ENV
from .worker_transport import PIPELINE_TAG_ENV, WorkerMessageWriter, consume_protocol, read_message

_runs = ContextVar("computer_use_execution", default=None)
_LOG = logging.getLogger(__name__)
_CAPTURED_IMAGE_BYTES = 32 * 1024 * 1024
_CAPTURED_OBSERVATIONS = 128
_RECEIPT_NOTICE_CHARS = 1024
_CATALOGUE_TIMEOUT_MS = 1200


def _observed_image(run, content, acknowledged):
    """Find the exact admitted image after deduplication and final block placement."""
    delivery = run.get("observedDelivery")
    if delivery is None or id(delivery) not in acknowledged:
        return None
    for image in run["imageOutputs"].values():
        if not any(member is delivery for member in image["deliveries"]):
            continue
        metadata = image["metadata"]
        if metadata.get("superseded") or not metadata.get("observationScope"):
            return None
        for index, block in enumerate(content):
            if block is image["block"]:
                return {"index": index, "imageId": metadata["imageId"], "sha256": delivery.digest.hex()}
    return None


def _catalogue_target(list_windows, target):
    """Match the observed SDK identity, never an AX caption or a script-provided string."""
    with display_read_results(lambda _: None):
        catalogue = list_windows(app_name=target["app"])
    rows = [
        item for item in catalogue.windows if item.app_id == target["appId"] and item.window_ref == target["windowRef"]
    ]
    if len(rows) != 1:
        return None
    row = rows[0]
    match = {"catalogueTitle": ""}
    identity = native_window_identity(row)
    if identity is not None:
        match["nativeIdentity"] = {"pid": identity[0], "windowId": identity[1]}
    # No cross-session binding by an ambiguous caption, even if a second
    # window closes between this lookup and the host's next capture.
    if row.title and sum(item.title == row.title for item in catalogue.windows) == 1:
        match["catalogueTitle"] = row.title
    return match


def _receipt_notice(run):
    # The action presenter already retains every receipt. Keep only references
    # and their dispatch numbers, rendering a bounded tail of the remaining gaps.
    omitted = run["omittedReceipts"]
    if not omitted:
        return ""
    tail = list(islice(reversed(omitted.values()), 8))
    notice = ""
    if len(omitted) > len(tail):
        notice = f"Last {len(tail)} of {len(omitted)} receipts over the output limit:\n"
    width = (_RECEIPT_NOTICE_CHARS - len(notice) - (len(tail) - 1)) // len(tail)
    texts = (ActionPresentation.for_notice(receipt, number) for receipt, number in reversed(tail))
    return notice + "\n".join(text if len(text) <= width else text[: width - 1] + "…" for text in texts)


def _preloaded_types() -> dict:
    """SDK types the usage contract asks the model to construct by name.

    The click validation message reads ``ClickOption(button=..., count=...)``,
    so the model sometimes writes that call without importing it first and eats
    a NameError round trip.  Preloading is additive: an explicit
    ``from computer_use import ClickOption`` still resolves.
    """
    try:
        from computer_use.types import ClickOption as PreloadedClickOption
    except Exception:  # a partial install must not break the worker
        return {}
    return {"ClickOption": PreloadedClickOption, "ComputerUseError": ComputerUseError}


# Resolved once: every execute() call reuses the same namespace entries, and the
# imports stop being retried on the hot path.
_PRELOADED_TYPES = _preloaded_types()


class Runtime:
    def __init__(self, send, computer_factory=Computer, *, send_observation=None, send_pipeline=None,
                 input_mode="default"):
        self.input_mode = input_mode
        self.send, self.computer_factory = send, computer_factory
        self.send_observation = send_observation
        self.send_pipeline = send_pipeline
        self.executor = SessionExecutor(loop=asyncio.get_running_loop())
        if os.environ.get("COMPUTER_USE_WINDOW_PREVIEW") == "1":
            self.executor.preview_targets = PreviewTargets(
                lambda target, application: self.send({"previewTarget": target, "applicationPreview": application})
            )
        self.presenter = ObservationPresenter()
        self.presentation_images = PresentationImages()
        self.command_runs = {}
        self._offered_experiences = set()
        self.executions = {}
        self.closed = False
        self._next_captured_observation = 0
        self._captured_observations = deque()
        self._next_captured_image = 0
        self._captured_images = deque()
        self._captured_image_bytes = 0
        require_image_delivery()
        set_execution_guard(self.guard)
        handler = self.diagnostic
        set_diagnostic_handler(handler)
        if send_observation is not None:
            _register_observation_diagnostic(handler, handler)
        if send_pipeline is not None:
            _register_pipeline_transport(handler, self.pipeline_transport)
        set_action_handler(self.action)
        set_drag_result_handler(self.drag_result)
        set_text_page_handler(self.text_page)
        set_observation_handler(self.observation)
        if os.environ.get("COMPUTER_USE_REMOTE_PREVIEW") == "1":

            async def preview(event):
                self.send(dict(preview=event))

            set_preview_handler(latest_preview_sink(preview))
        with execution_scope(self.executor):
            self.task_namespace = self.namespace()
            self._initial_computer = self.task_namespace["computer"]
        # Retain the host's original handle independently of later script assignments.
        self._list_windows = None
        if os.environ.get("COMPUTER_USE_REALTIME_WINDOW_CATALOGUE") == "1":
            computer = self.task_namespace["computer"]
            self._list_windows = computer.list_windows
            # The same numbers in a second Computer belong to a different namespace.
            # pylint: disable-next=protected-access
            self._catalogue_source = computer._controller

    @staticmethod
    def guard():
        run = _runs.get()
        if run is None or not run["active"] or run["phase"] != "code":
            raise RuntimeError("Tool execution ended. Command dispatch: not sent.")
        pending = asyncio.get_running_loop().create_future()
        run["pending"].add(pending)

        def done():
            run["pending"].discard(pending)
            if not pending.done():
                pending.set_result(None)

        return done

    def pipeline_transport(self, event):
        """Send primitive traces only in the ordinary diagnostic owner context."""
        if not self.executor.is_owner:
            return False
        run = _runs.get()
        return self.send_pipeline(event, run["id"] if run is not None else None)

    def diagnostic(self, event, observation_json=None):
        if not self.executor.is_owner:
            self.executor.call(self.diagnostic, event, observation_json)
            return
        run = _runs.get()
        execution_id = run["id"] if run is not None else None
        if run is not None and run.get("active") and event["kind"] in ("command_start", "sdk_operation_end"):
            budget = current_operation_budget()
            write = run["writeContexts"].get(id(budget))
            if write is not None and budget is not None:
                if event["kind"] == "command_start":
                    event = {**event, "operationId": budget.operation_id}
                elif event.get("operationId") == budget.operation_id:
                    event = self.complete_write(run, write, event)
                    run["writeContexts"].pop(id(budget), None)
        trace = event.get("traceId")
        if isinstance(trace, str):
            if event["kind"] == "command_start":
                self.command_runs[trace] = execution_id
                if len(self.command_runs) > 1024:
                    self.command_runs.pop(next(iter(self.command_runs)))
            else:
                execution_id = self.command_runs.get(trace)
        elif event["kind"] == "backend_diagnostic":
            execution_id = None
        message = dict(diagnostic=event, **({"executionId": execution_id} if execution_id is not None else {}))
        if observation_json is None:
            self.send(message)
        else:
            self.send_observation(message, observation_json)

    def complete_write(self, run, write, event):
        failure = event.get("failure")
        receipt = failure.get("receipt") if failure else None
        if receipt is None:
            return event
        # A failed cleanup can carry the only receipt. Capture it before
        # user code can catch the exception and issue a read.
        if "receipt" not in write:
            before = len(run["omittedReceipts"])
            try:
                self.action(receipt)
            except RuntimeError:
                if len(run["omittedReceipts"]) == before:
                    raise
        if "receipt" in write:
            # Foreground cleanup may freeze a distinct copy for the error.
            # Refer to its number even when only the terminal notice fits.
            run["errorAction"] = (receipt, write["receipt"])
        return {**event, "failure": {**failure, "receipt": _receipt_summary(receipt)}}

    def emit(self, block, merge_text=False, *, progress=None, receipt=None, stdout=False, reprinted=()):
        if not self.executor.is_owner:
            self.executor.call(
                self.emit, block, merge_text, progress=progress, receipt=receipt, stdout=stdout, reprinted=reprinted
            )
            return
        run = _runs.get()
        if run is None or not run["active"]:
            return
        # Receipt/stdout progress remains available to the supervisor if the
        # worker is interrupted. The final response is assembled from ordered
        # slots so superseded automatic observations need not reach the model.
        try:
            run["output"].append(dict(block), merge_text)
        except RuntimeError:
            if receipt is not None:
                # Output admission cannot undo an action, even if execution
                # disappears before the terminal metadata reaches the host.
                original, summary = receipt
                run["omittedReceipts"][id(original)] = (original, summary["number"])
                run["receiptNotice"] = _receipt_notice(run)
                self.send({"executionId": run["id"], "receipt": summary, "receiptNotice": run["receiptNotice"]})
            raise
        if not run["publishing"]:
            run["outputEntries"].append({
                "kind": "block", "block": dict(block), "merge": merge_text, "stdout": stdout,
                "observationSerial": run.get("observationSerial", 0),
            })
        output = block if progress is None else progress
        message = {"output": output, "mergeText": merge_text, "executionId": run["id"]}
        if stdout:
            message["stdout"] = True
        if receipt is not None:
            message["receipt"] = receipt[1]
        if reprinted:
            # Commit the exact receipts with this admitted block. A failed
            # print or an unrelated string cannot settle a presentation gap.
            for identity in reprinted:
                run["omittedReceipts"].pop(identity, None)
            message["receiptNotice"] = run["receiptNotice"] = _receipt_notice(run)
        self.send(message)

    def flush_observations(self, run, *, explicit=False):
        """Retain chronological slots; render only the facts actually delivered.

        The SDK's before-write boundary still records where earlier facts were
        captured. A successful later capture may supersede the same view, while
        a refused write leaves the preceding facts in their original position.
        Explicit reads and prints keep their requested historical view.
        """
        for observation in run["observations"].take():
            incoming = {self.presenter.tree_key(observation, tree) for tree in self.presenter.trees(observation)}
            for previous in run["observationEntries"]:
                if (
                    not previous["pinned"]
                    and not previous["superseded"]
                    and run["observations"].superseded(previous["observation"], observation, incoming)
                ):
                    previous["superseded"] = True
            entry = {
                "kind": "observation",
                "observation": observation,
                "pinned": explicit or bool(observation.get("explicitRead") or observation.get("full")),
                "superseded": False,
            }
            run["observationEntries"].append(entry)
            run["outputEntries"].append(entry)

    def publish_output(self, run, *, complete):
        """Commit baselines and image authority only for retained output slots."""
        run["publishing"] = True
        run["output"] = OutputBuffer()
        failure = None
        entries = run["outputEntries"]
        absent = run["observations"].absent_transients(run["observationEntries"], run["lastWrite"]) if complete else {}

        # The remaining text in each merge group needs one full block. Charge
        # its envelope to the last entry, so it stays reserved as the tail shrinks.
        ordinary = [entry for entry in entries if entry["kind"] == "block"]
        costs, reserved = {}, OutputReservation()
        for entry, following in pairwise((*ordinary, None)):
            merged = following is not None and OutputBuffer.merges(
                entry["block"], following["block"], previous_merge=entry["merge"], merge=following["merge"],
            )
            cost = costs[id(entry)] = OutputBuffer.cost(entry["block"], merged=merged)
            reserved.bytes += cost.bytes
            reserved.text += cost.text
            reserved.blocks += cost.blocks
        for index, entry in enumerate(entries):
            readback = index >= run["readbackStart"]
            try:
                if entry["kind"] == "block":
                    cost = costs[id(entry)]
                    reserved.bytes -= cost.bytes
                    reserved.text -= cost.text
                    reserved.blocks -= cost.blocks
                    run["output"].append(dict(entry["block"]), entry["merge"], stdout=entry["stdout"])
                elif entry["kind"] == "read":
                    preview = run["output"].append_read(entry["block"]["text"])
                    if preview is None or preview[1] is not entry["block"]["text"]:
                        continue
                elif entry["kind"] == "image":
                    self.emit_image(entry["delivery"], reserved=reserved)
                else:
                    # A superseded, missing or unrelated observation cannot
                    # keep an earlier window selected for the host.
                    run["observedWindow"] = None
                    run["observedDelivery"] = None
                    absent_ref = absent.get(id(entry))
                    if absent_ref is not None:
                        note = (
                            f"Window {absent_ref} was observed earlier and is absent from the latest "
                            "complete application observation."
                        )
                        block = {"type": "text", "text": note}
                        if run["output"].admits(block, reserved=reserved):
                            self.emit(block)
                    elif not entry["superseded"]:
                        self.publish_observation(
                            run, entry["observation"], reserved, readback=readback,
                            stdout=observation_stdout(entries, index),
                        )
                if readback and entry.get("readback"):
                    run["output"].mark_readback(entry["block"]["text"])
            except Exception as error:  # noqa: BLE001 - retain later receipts, then rethrow the rendering failure
                # Rendering an earlier capture must not erase receipts for
                # later inputs which already completed in the script.
                if failure is None:
                    failure = error
        if failure is not None:
            raise failure

    def retain_capture(self, run, observation):
        state = observation.get("sourceState", observation["state"])
        # No alias shown now may be evicted before the next script can use it.
        retained = run.get("retainedCaptures", 0)
        if not isinstance(state, LazyObservation) or retained >= _CAPTURED_OBSERVATIONS:
            return None
        run["retainedCaptures"] = retained + 1
        namespace = self.task_namespace
        while True:
            self._next_captured_observation += 1
            name = f"captured_observation_{self._next_captured_observation}"
            if name not in namespace:
                break
        namespace[name] = state
        self._captured_observations.append((self._next_captured_observation, name, state))
        return name

    def historical_notices(self, run):
        """Expired views cannot be published or advance the live baseline."""
        if run["cancellation"].cancelled.is_set():
            return
        for observation in run.get("retiredCaptures", ()):
            name = self.retain_capture(run, observation)
            if name:
                number = observation.get("capturedAfterAction")
                after = f" after Action #{number}" if number is not None else ""
                if observation.get("kind") == "retired-read":
                    after = " from the explicit read before cleanup"
                yield self._next_captured_observation, (
                    f"Historical capture{after}. Driver session ended. Old references are invalid. "
                    f"print({name}.read_details())"
                )

    def publish_observation(self, run, observation, reserved, *, readback, stdout=""):
        gap = observation.get("presentationGap")
        context = {}
        text = gap or self.presenter.text(observation, context=context)
        reduced = False
        if not gap:
            captured = getattr(observation.get("sourceState") or observation.get("state"), "text", "")
            captured_text = captured if isinstance(captured, str) else ""
            selected = script_selected_view(stdout, text, captured_text)
            if selected is not None:
                # The model sees the printed lines. Do not acknowledge a tree
                # baseline it did not receive, or the next reply becomes a diff.
                text = selected
                reduced = True
                context = {}
            text = compact_delivered_tree(text)
        delivery = observation.get("imageDelivery")
        # Reserve only the minimum retrieval instructions. emit_image can
        # then try the real caption, including any context the body supplies.
        held = self.image_reservations(delivery, reserved)[0] if delivery is not None else reserved
        block = {"type": "text", "text": text}
        remaining = run["output"].remaining_text_bytes - held.text
        text_limit = len(utf8(text)) > remaining
        deferred = text_limit or not run["output"].admits(block, reserved=held)
        if deferred and delivery is not None and not run["output"].admits({"type": "text", "text": ""}, reserved=held):
            # The last block can still carry the original tree and a
            # terminal diagnostic when two instructions cannot fit.
            deferred = not run["output"].admits(block, reserved=reserved)
        if deferred:
            budget = "MCP text budget" if text_limit else "MCP output budget"
            text = f"Tree: deferred ({budget})."
            name = self.retain_capture(run, observation)
            if name is not None:
                # Print the page including its continuation cursor. The tool
                # guide covers paging, so two deferred sources can fit together.
                text += f"\np = {name}.read_details()\nprint(p)"
            else:
                text += " Captured detail pages are unavailable."
            block = {"type": "text", "text": text}
        fits = not deferred or run["output"].admits(block, reserved=held)
        if fits:
            self.emit(block)
            # Retain the object, not its position. A stopped run can lose
            # output blocks before its final response is assembled.
            mark = {"sha256": hashlib.sha256(utf8(text)).hexdigest()}
            if gap or deferred:
                # A continuation identifies missing evidence. It never
                # acknowledges a tree, nor can it confirm a GUI predicate.
                if deferred and name is not None:
                    mark["capture"] = self._next_captured_observation
                run.setdefault("omittedObservations", {})[id(run["output"].content[-1])] = (text, mark)
            else:
                if "capturedAfterAction" in observation:
                    mark["capturedAfterAction"] = observation["capturedAfterAction"]
                if context:
                    mark["context"] = {key: required_item(context, key) for key in ("id", "mode", "requires")}
                run.setdefault("publishedObservations", {})[id(run["output"].content[-1])] = (text, mark)
                if readback:
                    document = observation.get("document")
                    window = run["observedWindow"] = observed_window(document, catalogue=self._list_windows is not None)
                    if window and self._list_windows is not None:
                        # Missing or hidden windows cannot lend their AX caption to a
                        # different visible window. Existing hosts can keep a pinned ID.
                        matched = observation is run.get("catalogueObservation")
                        window.update(run["catalogueTarget"] if matched else {"catalogueTitle": ""})
                    if window and delivery is not None and scoped_window_image(document, window["windowRef"]):
                        run["observedDelivery"] = delivery
                if readback and observation["view"] != "image":
                    run["output"].mark_readback(text)
                if not reduced:
                    self.presenter.delivered(observation, context=context)
                run["deliveredObservations"].append(observation.get("sourceState", observation["state"]))
        elif deferred and name is not None:
            run.setdefault("missedCaptures", []).append((self._next_captured_observation, name))
        if delivery is not None:
            if not fits and not run["output"].admits(reserved=held):
                raise RuntimeError(f"Output limit reached. The image continuation did not fit.\n{text}")
            if fits and not deferred and not gap:
                run["imageContexts"].set(delivery.source, observation.get("document"))
            self.emit_image(
                delivery, captured_after_action=observation.get("capturedAfterAction"), reserved=reserved,
            )
        if not fits:
            raise RuntimeError(f"Output limit reached.\n{text}")

    def action(self, receipt):
        if not self.executor.is_owner:
            self.executor.call(self.action, receipt)
            return
        run = _runs.get()
        if run is None or not run["active"]:
            return
        self.flush_observations(run)
        run["readbackStart"] = len(run["outputEntries"])
        with run["actions"].render_for_output(receipt) as (number, text):
            budget = current_operation_budget()
            write = run["writeContexts"].get(id(budget))
            summary = {"number": number, **_receipt_summary(receipt)}
            if write is not None:
                write["dispatched"] = input_dispatched(receipt)
                write["action"] = (budget, number) if write["dispatched"] else None
                write["receipt"] = number
                if write["dispatched"]:
                    run["receiptWrites"][number] = write
                if budget is not None:
                    summary["step"] = write["step"]
            self.emit({"type": "text", "text": text}, True, receipt=(receipt, summary))
            # A click receipt can be delayed until foreground cleanup. Only group
            # the adjacent automatic capture from this write in the final output.
            if write and write.get("action") and not run["publishing"]:
                budget, _ = write["action"]
                entries = run["outputEntries"]
                start = len(entries) - 1
                while budget is not None and start > 0:
                    entry = entries[start - 1]
                    if entry is write.get("observationGap"):
                        start -= 1
                        continue
                    if entry["kind"] != "observation" or entry["pinned"]:
                        break
                    event = entry["observation"]
                    if event.get("write") is not write or event.get("operationBudget") is not budget:
                        break
                    if event.get("source") is not write["source"] or "capturedAfterAction" in event:
                        break
                    event["capturedAfterAction"] = number
                    start -= 1
                if start < len(entries) - 1:
                    entries.insert(start, entries.pop())
                    run["readbackStart"] = start + 1

    def text_page(self, source, page):
        if not self.executor.is_owner:
            self.executor.call(self.text_page, source, page)
            return
        run = _runs.get()
        if run is None or not run["active"]:
            return
        self.flush_observations(run)
        run["textPage"] = page

    def read_result(self, value):
        # Observation and drag events already carry their images and delivery context.
        # Formatting the returned observation here would materialize its full accessibility tree.
        if isinstance(value, (LazyObservation, DragFeedback)):
            return
        if not self.executor.is_owner:
            self.executor.call(self.read_result, value)
            return
        run = _runs.get()
        if run is None or not run["active"]:
            return
        if any(original is value for original, _ in run["dragResults"]):
            return
        self.flush_observations(run)
        text = read_value_text(value)
        preview = run["output"].append_read(text)
        if preview is None:
            return
        index, shown = preview
        # Guides and pages of a retained observation are not fresh desktop reads.
        fresh = not isinstance(value, str) and (not is_text_page(value) or value is run.get("textPage"))
        entry = {"kind": "read", "block": {"type": "text", "text": shown}, "readback": fresh and shown is text}
        run["outputEntries"].append(entry)
        self.send({"output": entry["block"], "readResult": True, "executionId": run["id"]})
        if shown is text:
            run["readResults"][id(value)] = (value, index, entry)

    def pin_printed_read(self, run, value):
        """Reserve an unchanged preview once. Omitted reads and edited lists print normally."""
        displayed = run["readResults"].get(id(value))
        if displayed is None:
            return False
        original, index, entry = displayed
        if original is not value or read_value_text(value) != entry["block"]["text"]:
            return False
        if entry["kind"] == "read":
            run["output"].pin_read(index)
            entry.update(
                kind="block", merge=True, stdout=True, observationSerial=run.get("observationSerial", 0),
            )
            self.send({"pinRead": index, "executionId": run["id"]})
        return True

    def observation(self, event):
        if not self.executor.is_owner:
            self.executor.call(self.observation, event)
            return
        if event["kind"] == "invalidate":
            # Driver watchers keep the context in which the connection started.
            # Retirement applies to this source in all still-open replies.
            source = event["source"]
            if not self.executions:
                self.presenter.invalidate(source)
            for active in self.executions.values():
                retired = active.setdefault("retiredCaptures", [])
                for entry in active["observationEntries"]:
                    observation = entry["observation"]
                    if observation["source"] is source and not entry["superseded"]:
                        entry["superseded"] = True
                        if entry["pinned"] or "capturedAfterAction" in observation:
                            retired.append(observation)
                for observation in active["observations"].invalidate(source):
                    if observation.get("explicitRead") or "capturedAfterAction" in observation:
                        retired.append(observation)
            return
        run = _runs.get()
        if run is None or not run["active"]:
            return
        if event["kind"] == "retired-read":
            # Keep this explicit evidence ahead of any older automatic capture
            # invalidated by the same shutdown. It has no live UI bindings.
            retired = run.setdefault("retiredCaptures", [])
            retired.insert(0, event)
            del retired[_CAPTURED_OBSERVATIONS:]
            return
        if event["kind"] == "before-write":
            self.flush_observations(run)
            run["readbackStart"] = len(run["outputEntries"])
            budget = current_operation_budget()
            pending = run["writeContexts"].get(id(budget)) if budget is not None else None
            if pending is not None and pending["source"] is event["source"] and "receipt" not in pending:
                # A global input can delegate to a bound write under the same
                # SDK operation. Both boundaries flush reads, only one owns the outcome.
                run["lastWrite"] = pending
                return
            write = run["lastWrite"] = {"source": event["source"], "dispatched": False, "budget": budget}
            # The executor can interleave independent SDK calls. A later
            # before-write event cannot adopt a different call's receipt.
            run["writeContexts"][id(budget)] = write
            if budget is not None:
                run["writeCount"] += 1
                write["step"] = run["writeCount"]
                try:
                    source_id = self.presenter.source_id(event)
                except TypeError:
                    # A non-weak-referenceable source can still accept input.
                    source_id = None
                self.diagnostic({
                    "kind": "write_start",
                    "step": write["step"],
                    "sourceId": source_id,
                    "operationId": budget.operation_id,
                })
            return
        if event["kind"] == "action-observation":
            result = event["result"]
            failure = isinstance(result, ComputerUseError)
            data = vars(result) if failure else result
            self.flush_observations(run)
            gap = data["observation_error"]
            number = None if failure else run["actions"].number_for(result_receipt(result))
            target = data["target"] if number is None else f"action #{number}"
            message = f"Related observation [{data['observation_status']}] for {target}: {gap['detail']}"
            if number is None:
                message += f"\nEffect: {result.effect}" if failure else f"\nAction: {result['status']}"
            if data["window_lifecycle"] == "closed":
                message += "\nOriginal window: closed."
            if data["choices"]:
                message += "\nCurrent windows:\n" + "\n".join(
                    f"window={choice['id']} {choice['title'] or '<untitled>'}" for choice in data["choices"]
                )
            if gap.get("session_usable") is False:
                message += "\nRead the app again for current window and element references."
            self.emit({"type": "text", "text": message}, True)
            if failure and result.action_receipt is not None and not run["publishing"]:
                # The enclosing operation publishes the input receipt after
                # cleanup, possibly after a partial capture and its gap notice.
                pending = run["writeContexts"].get(id(current_operation_budget()))
                if pending is not None and "receipt" not in pending:
                    pending["observationGap"] = run["outputEntries"][-1]
            return
        budget = current_operation_budget()
        write = run["writeContexts"].get(id(budget), run["lastWrite"])
        observation = dict(event["observation"], write=write)
        self.flush_observations(run)
        action = write.get("action") if write is not None and write["source"] is observation["source"] else None
        if "afterReceipt" in observation:
            # A deferred read can finish in a new budget, after another step was
            # refused. The receipt object, source and execution must all match.
            number = run["actions"].number_for(observation.pop("afterReceipt"))
            owner = run["receiptWrites"].get(number)
            shared = observation.pop("sharedRead", False)
            same_source = owner is not None and owner["source"] is observation["source"]
            if same_source and (shared or not observation.get("explicitRead")):
                observation["write"] = owner
                observation["capturedAfterAction"] = number
        else:
            same_action = action is not None and budget is not None and action[0] is budget
            if same_action and not observation.get("explicitRead"):
                observation["capturedAfterAction"] = action[1]
        failure = None
        try:
            if budget is not None:
                budget.checkpoint()
            presented = self.present_observation(observation)
            presented = self.presenter.prepare(presented, budget)
        except OperationDeadlineExceeded as error:
            # Source facts and an already encoded image remain usable evidence.
            # This suffix neither acknowledges the unpublished tree nor grants
            # another deadline to render it during finish().
            failure = error
            original = observation["state"]
            png = observation_screenshot(original)
            visual = original.get("visual")
            key = id(png) if visual is None else (id(png), id(visual))
            cached = run["preparedImages"].get(key) if png is not None else None
            ready = (
                png
                if cached is not None and cached[1].source is png and cached[0] == hashlib.sha256(png).digest()
                else None
            )
            document = observation.get("document") or observation_document(original)
            presented = dict(
                observation,
                sourceState=original,
                state=lazy_observation(document, ready),
                presentationGap=(
                    "Observation presentation: partial [original operation deadline]. "
                    + str(error)
                    + ". Captured source facts remain retained. Tree delivery: not acknowledged. "
                    + ("Prepared image: available." if ready is not None else "Prepared image: unavailable.")
                ),
                operationBudget=budget,
                imageDelivery=cached[1] if ready is not None else None,
                imageScope=cached[4] if ready is not None else None,
            )
        run["presentations"][id(observation["state"])] = presented
        if "deliverySerial" not in presented:
            run["observationSerial"] = run.get("observationSerial", 0) + 1
            presented["deliverySerial"] = run["observationSerial"]
        run["observations"].observe(presented)
        run["observationLogs"].append(observation)
        data = dict(kind="observation_captured", scope=observation["scope"], view=observation["view"])
        if budget is not None:
            data.update(
                operationId=budget.operation_id,
                operationElapsedMs=budget.elapsed_ms,
                presentationPrepared=failure is None,
            )
        if observation.get("document") is not None:
            data["presentation"] = observation["document"].summary_data()
        if "observed" in observation:
            data["observed"] = observation["observed"]
        self.send(dict(diagnostic=dict(**data, elementRefs=list(observation["refs"])), executionId=run["id"]))
        if failure is not None:
            raise failure

    def log_observations(self, run, *, materializedOnly=False):
        """Record captured evidence in acquisition order at the text output boundary.

        The retained document supplies the original snapshot; materialized text follows
        its paired public view. Logging does not reacquire or change the baseline. During an explicit
        print, stop at the first unrendered capture so unrelated views remain structured.
        """
        while run["observationLogs"]:
            observation = run["observationLogs"][0]
            materialized = peek_observation_text(observation["state"])
            if materializedOnly and materialized is None:
                break
            data = dict(
                kind="observation",
                scope=observation["scope"],
                view=observation["view"],
            )
            if materialized is not None:
                data["text"] = materialized
            else:
                # The captured graph and actual delivery are logged separately.
                # Logging a diff must not force another full-tree render.
                data["textMaterialized"] = False
                document = observation.get("document")
                if document is not None:
                    data["presentation"] = document.summary_data()
            if "observed" in observation:
                data["observed"] = observation["observed"]
            self.send(dict(diagnostic=dict(**data, elementRefs=list(observation["refs"])), executionId=run["id"]))
            run["observationLogs"].popleft()

    def prepared_image(self, png, *, marked=None, visual=None):
        """Use one actual encoded delivery for both geometry and image output."""
        run = _runs.get()
        options = {"marked": marked, "visual": visual} if visual is not None else {}
        if run is None:
            return prepare_image(png, **options)
        prepared = self._source_delivery(run, png, **options)
        budget = ImageBudget(run["output"])
        for entry in run["outputEntries"]:
            if entry["kind"] == "image":
                budget.reserve(entry["delivery"])
            elif entry["kind"] == "observation" and not entry["superseded"]:
                delivery = entry["observation"].get("imageDelivery")
                if delivery is not None:
                    budget.reserve(delivery)
        ready = self._fit_delivery(run, prepared, budget, budget.remaining)
        operation = current_operation_budget()
        if operation is not None:
            operation.checkpoint()
        return ready[1]

    def _fit_delivery(self, run, prepared, budget, available):
        fingerprint, delivery, data, metadata, scope, members = prepared
        key = budget.key(delivery)
        if members:
            fitted = tuple(
                self._fit_delivery(run, member, budget, share)
                for member, share in zip(members, budget.member_shares(delivery.members))
            )
            if any(a is not b for a, b in zip(fitted, members)):
                result = replace(delivery, members=tuple(member[1] for member in fitted))
                prepared = (fingerprint, result, data, metadata, scope, fitted)
        elif not budget.contains(delivery):
            previous = run["imageVariants"].get(key)
            if previous is not None and budget.contains(previous[1]):
                # Equal frames from the same coordinate domain share pixels,
                # while each acknowledgement keeps its own native capture.
                result = replace(previous[1], source=delivery.source)
                prepared = (fingerprint, result, previous[2], metadata, scope, ())
            elif delivery.base64_bytes > available:
                operation = current_operation_budget()
                if operation is not None:
                    operation.checkpoint()
                intact = not delivery.annotations and fingerprint == hashlib.sha256(delivery.source).digest()
                result = fit_image(delivery, available, source_intact=intact)
                data = base64.b64encode(result.png).decode("ascii")
                prepared = (fingerprint, result, data, metadata, scope, ())
            budget.reserve(prepared[1])
        run["imageVariants"][key] = prepared
        run["preparedDeliveries"][id(prepared[1])] = prepared
        return prepared

    def _source_delivery(self, run, png, *, marked=None, visual=None):
        presented = self.presentation_images.prepared(png)
        if presented is not None:
            return prepare_reprint(presented, run["preparedDeliveries"], base64.b64encode)
        png = presented_capture(png)
        options = {"marked": marked, "visual": visual} if visual is not None else {}
        fingerprint = hashlib.sha256(png).digest()
        key = id(png) if visual is None else (id(png), id(visual))
        cached = run["preparedImages"].get(key)
        if cached is None or cached[0] != fingerprint or cached[1].source is not png:
            if run["phase"] == "draining":
                raise RuntimeError(
                    "Image was not prepared within its originating operation; no late image encoding started"
                )
            budget = current_operation_budget()
            if budget is not None:
                budget.checkpoint()
            delivery = prepare_image(png, **options)
            # Numbered regions on a composite use its single canvas. Splitting
            # it would remove the badges and replace the regions' pixel space.
            has_table = visual is not None and visual.elements
            members = () if has_table else tuple(
                self._source_delivery(run, member) for member in independent_window_images(png)
            )
            if members:
                delivery = replace(delivery, members=tuple(member[1] for member in members))
            cached = (
                fingerprint,
                delivery,
                base64.b64encode(delivery.png).decode("ascii"),
                image_metadata(png),
                image_output_scope(png),
                members,
            )
            run["preparedImages"][key] = cached
            # Slots retain their original encoding even if the caller mutates
            # this source object and prepares another delivery before finish.
            run["preparedDeliveries"][id(delivery)] = cached
            if budget is not None:
                budget.checkpoint()
        return cached

    def present_observation(self, observation):
        """Retain source facts separately from model-facing image geometry."""
        run = _runs.get()
        original = observation["state"]
        cached = run["presentations"].get(id(original))
        if cached is not None and cached["sourceState"] is original:
            return cached
        document = observation.get("document") or observation_document(original)
        view = observation_presentation(original)
        png = view.screenshot if view is not None else observation_screenshot(original)
        marked = observation_marked(original) if view is None else None
        delivery = self.prepared_image(png, marked=marked, visual=original.get("visual")) if png is not None else None
        coordinates = delivery.coordinates if delivery is not None else None
        projected_view = view is not None and view.coordinates is not None and coordinates is not None
        if (
            projected_view and png is observation_marked(original)
            and coordinates.source_size == view.coordinates.delivered_size
        ):
            # An overlay drawn on an already delivered view begins in that
            # view's grid, including its rulers. Project the source only once.
            coordinates = view.coordinates.followed_by(coordinates)
        if view is not None and (view.coordinates is None or view.coordinates == coordinates):
            presented = dict(observation, state=original, document=view.document, sourceState=original)
        elif document is not None and delivery is not None:
            projected = project_document(document, coordinates, independent_windows=bool(delivery.members))
            screenshot = self.presentation_images.create(run["preparedDeliveries"][id(delivery)])
            if view is None and isinstance(original, LazyObservation):
                bind_observation_presentation(original, projected, screenshot, coordinates=coordinates)
                state = original
            else:
                state = lazy_observation(projected, screenshot)
            presented = dict(observation, state=state, document=projected, sourceState=original)
        else:
            presented = dict(observation, sourceState=original)
        presented["imageDelivery"] = delivery
        presented["imageScope"] = run["preparedDeliveries"][id(delivery)][4] if delivery is not None else None
        run["presentations"][id(original)] = presented
        return presented

    def drag_result(self, result, **context):
        """Publish each exact SDK result once per execution, independent of Python syntax."""
        if not self.executor.is_owner:
            self.executor.call(self.drag_result, result, **context)
            return
        run = _runs.get()
        if run is None or not run["active"]:
            return
        if any(original is result for original, _record in run["dragResults"]):
            return
        self.flush_observations(run)
        action = result_receipt(result.action) if isinstance(result, DragFeedback) else None
        number = run["actions"].number_for(action) if action is not None else None
        record = drag_result_record(result, action_number=number, **context)
        run["dragResults"].append((result, record))
        self.emit({"type": "text", "text": "Drag feedback: " + json.dumps(record, ensure_ascii=False)}, True)

    def print(self, *values, sep=" ", end="\n", file=None, flush=False):
        if not self.executor.is_owner:
            self.executor.call(self.print, *values, sep=sep, end=end, file=file, flush=flush)
            return
        run = _runs.get()
        if run is None or not run["active"]:
            return
        if file is not None and file not in (sys.stdout, sys.stderr):
            _original_print(*values, sep=sep, end=end, file=file, flush=flush)
            return
        if len(values) == 1 and end in (None, "\n") and self.pin_printed_read(run, values[0]):
            return
        ordinary = []
        reprinted = set()

        def emit_ordinary():
            if not ordinary:
                return
            text = (" " if sep is None else sep).join(read_value_text(value) for value in ordinary)
            if end not in (None, "\n"):
                text += end
            # These receipts must also survive terminal stdout reclamation.
            self.emit({"type": "text", "text": text}, True, stdout=not reprinted, reprinted=reprinted)
            ordinary.clear()
            reprinted.clear()

        for value in values:
            if isinstance(value, DragFeedback) or any(original is value for original, _record in run["dragResults"]):
                emit_ordinary()
                self.drag_result(value)
                continue
            if isinstance(value, ComputerUseError):
                feedback = getattr(value, "drag_feedback", None)
                if isinstance(feedback, DragFeedback):
                    emit_ordinary()
                    self.drag_result(feedback, error=value)
                ordinary.append(failure_text(value))
                continue
            if is_text_page(value):
                self.flush_observations(run)
                ordinary.append(value)
                continue
            receipt = result_receipt(value)
            if receipt is not None:
                summary = run["actions"].for_print(receipt, standalone=len(values) == 1)
                if summary is not None:
                    ordinary.append(summary)
                    if id(receipt) in run["omittedReceipts"]:
                        reprinted.add(id(receipt))
                continue
            captured = (
                value
                if isinstance(value, LazyObservation)
                else (value.observation if isinstance(value, CapturedObservationText) else None)
            )
            if captured is None:
                ordinary.append(value)
                continue
            emit_ordinary()
            # A captured observation (including a slice of its text) requests
            # the same model presentation as its automatic delivery. SDK text
            # stays complete; no string matching can promote arbitrary output
            # into an observation or commit a partial slice as a full baseline.
            if run["observations"].contains(captured):
                self.flush_observations(run, explicit=True)
            elif any(
                entry["kind"] == "observation"
                and not entry["superseded"]
                and entry["observation"].get("sourceState", entry["observation"]["state"]) is captured
                for entry in run["outputEntries"]
            ):
                for entry in run["outputEntries"]:
                    if (
                        entry["kind"] == "observation"
                        and entry["observation"].get("sourceState", entry["observation"]["state"]) is captured
                    ):
                        entry["pinned"] = True
            elif not any(state is captured for state in run["deliveredObservations"]):
                self.emit(dict(type="text", text="Retained observation: previously delivered or superseded."), True)
        if not values:
            self.emit(dict(type="text", text="" if end in (None, "\n") else end), True)
        emit_ordinary()

    def present_point_preview(self, png):
        """Keep the queued preview independent of edits to its public PNG, as with observations."""
        if not self.executor.is_owner:
            return self.executor.call(self.present_point_preview, png)
        delivery = self._queue_image(png)
        return self.presentation_images.create(_runs.get()["preparedDeliveries"][id(delivery)])

    def print_image(self, png):
        if not self.executor.is_owner:
            self.executor.call(self.print_image, png)
            return
        if not isinstance(png, (bytes, bytearray, memoryview)):
            raise TypeError("print_image() expects PNG bytes, such as state.screenshot.")
        self._queue_image(png)

    def _queue_image(self, png):
        run = _runs.get()
        if run is not None and run["active"] and not run["publishing"]:
            # Put the observation/caption before its explicit image, including
            # related popup views captured before this parent-window read.
            self.flush_observations(run, explicit=True)
            delivery = self.prepared_image(png)
            run["outputEntries"].append({"kind": "image", "delivery": delivery})
            return delivery
        delivery = self.prepared_image(png)
        self.emit_image(delivery)
        return delivery

    def image_continuations(self):
        """Plan names without retaining unseen frames or changing the script namespace."""
        index = self._next_captured_image
        while True:
            index += 1
            name = f"captured_image_{index}"
            if name not in self.task_namespace:
                text = f"Image: deferred\nprint_image({name})"
                yield index, name, {"type": "text", "text": text}

    def image_reservations(self, delivery, reserved):
        """Leave space for a retrieval instruction per remaining independent window."""
        notices = self.image_continuations()
        costs = [OutputBuffer.cost(next(notices)[2]) for _ in delivery.members or (delivery,)]
        holds = [reserved or OutputReservation()]
        for cost in reversed(costs):
            tail = holds[-1]
            holds.append(OutputReservation(tail.bytes + cost.bytes, tail.text + cost.text, tail.blocks + cost.blocks))
        return holds[::-1]

    def defer_image(self, run, prepared, reserved, *, pixels_shown=False):
        """Keep the prepared frame available for explicit delivery in a later call."""
        delivery = prepared[1]
        identity = id(delivery)
        if identity in run["deferredImages"]:
            return
        size = len(delivery.source) + 2 * len(delivery.png) + len(prepared[2])
        namespace = self.task_namespace
        self._next_captured_image, name, note = next(self.image_continuations())
        if not run["output"].admits(note, reserved=reserved):
            if pixels_shown:
                # Keep the admitted image and receipts. The extra OCR was not delivered.
                return
            raise RuntimeError(f"{OutputBuffer.LIMIT_ERROR} The image continuation did not fit.")
        if size > _CAPTURED_IMAGE_BYTES:
            raise RuntimeError(f"{OutputBuffer.LIMIT_ERROR} The image could not be retained for a later call.")
        while self._captured_images and self._captured_image_bytes + size > _CAPTURED_IMAGE_BYTES:
            execution, previous_name, previous_value, previous_size = self._captured_images[0]
            if execution == run["id"]:
                break  # This reply still needs to tell the caller about that frame.
            self._captured_images.popleft()
            self._captured_image_bytes -= previous_size
            if namespace.get(previous_name) is previous_value:
                namespace.pop(previous_name)
        if self._captured_image_bytes + size > _CAPTURED_IMAGE_BYTES:
            raise RuntimeError(f"{OutputBuffer.LIMIT_ERROR} The image could not be retained for a later call.")
        value = self.presentation_images.create(prepared)
        namespace[name] = value
        self._captured_images.append((run["id"], name, value, size))
        self._captured_image_bytes += size
        self.emit(note)
        run["deferredImages"].add(identity)

    @staticmethod
    def replace_image_caption(run, image, caption, label, *, reserved=None):
        metadata = dict(image["metadata"], caption=label)
        text = dict(image["text"], text=f"Image {metadata['imageId']}\n{caption}")
        block = dict(image["block"], _meta={**image["block"]["_meta"], "computer-use": metadata})
        if not run["output"].replace((image["text"], text), (image["block"], block), reserved=reserved):
            return False
        image["metadata"] = metadata
        return True

    def emit_image(self, delivery, *, captured_after_action=None, reserved=None):
        if delivery.members:
            tails = self.image_reservations(delivery, reserved)[1:]
            for member, tail in zip(delivery.members, tails):
                self.emit_image(member, captured_after_action=captured_after_action, reserved=tail)
            return
        run = _runs.get()
        png = delivery.source
        prepared = run["preparedDeliveries"][id(delivery)] if run is not None else None
        source_matches = prepared is None or prepared[0] == hashlib.sha256(png).digest()
        scope = image_output_scope(png) if source_matches else None
        context_shown = run is not None and run["imageContexts"].has(png)
        # Mutated bytes cannot borrow their replacement's provenance or map.
        # The immutable encoded output still depicts the originally printed image.
        caption_source = png if source_matches else delivery.png
        caption = image_caption(caption_source, context_shown, delivery.coordinates)
        # Equal pixels can have different foreground samples or capture gaps.
        output_key = (
            scope if scope is not None else ("source", id(png)), delivery.digest,
            caption.window_state, caption.facts.get("stopReasons", ()),
        )
        label = caption if context_shown else image_caption(caption_source, True, delivery.coordinates)
        if delivery.annotations:
            output_key += (delivery.annotations,)
        if delivery.annotations is not None and context_shown and caption.facts.get("mappingAvailable", False):
            # The exact numbered table or empty report was delivered with
            # this image. Standalone and deferred images keep the raw caption.
            caption = replace(caption, facts={k: v for k, v in caption.facts.items() if k != "visualText"})
            label = caption
        if context_shown and caption.history and caption.history_in(run["imageContexts"].get(png)):
            # The client can retain the image after dropping the observation text.
            # Keep its metadata label self-contained, shorten only the inline caption.
            caption = replace(caption, facts={**caption.facts, "omitContext": True})
        previous = run["imageOutputs"].get(output_key) if run is not None and run["active"] else None
        if previous:
            visual = caption.facts.get("visualText")
            prior = previous["caption"].facts.get("visualText")
            if visual and prior and visual != prior:
                # Raw or deferred images can share exact pixels but carry
                # different recognized text, rectangles or failure reasons.
                output_key += (json.dumps(visual, sort_keys=True, separators=(",", ":")),)
        if run is not None and run["active"] and output_key in run["imageOutputs"]:
            # Prefer a later identical bitmap that carries richer OCR evidence so
            # auto's escalate capture is not lost to pixel-only deduplication.
            existing = run["imageOutputs"][output_key]
            richer = self._caption_has_visual_refs(caption) and not self._caption_has_visual_refs(existing["caption"])
            if richer:
                if not self.replace_image_caption(run, existing, caption.render(), label.render(), reserved=reserved):
                    self.defer_image(run, prepared, reserved, pixels_shown=True)
                    return
                existing["caption"] = caption
                existing["label"] = label
            if self.record_image(run, delivery, coalesced=True):
                existing["deliveries"].append(delivery)
            return
        data = prepared[2] if prepared is not None else base64.b64encode(delivery.png).decode("ascii")
        identifier = f"{run['id']}.{len(run['imageOutputs']) + 1}" if run is not None else "standalone"
        text = {"type": "text", "text": f"Image {identifier}\n{caption.render()}"}
        metadata = {"imageId": identifier, "caption": label.render()}
        if scope is not None:
            # Only native, coordinate-bound captures can replace earlier images.
            # A desktop capture's coordinate scope holds a weak reference.
            metadata["observationScope"] = (
                "desktop" if scope[0] == "desktop" else hashlib.sha256(utf8(repr(scope))).hexdigest()
            )
        if captured_after_action is not None:
            metadata["capturedAfterAction"] = captured_after_action
        block = {"type": "image", "mimeType": "image/png", "data": data, "_meta": {"computer-use": metadata}}
        if run is None or not run["active"]:
            return
        fits = run["output"].admits(text, block, reserved=reserved)
        if not fits and caption.facts.get("kind") == "window" and caption.hints.points:
            # The image metadata retains the full reminder. Keep the exact
            # window point commands and capture facts in the inline caption.
            caption = replace(caption, facts={**caption.facts, "omitWindowReminder": True})
            text["text"] = f"Image {identifier}\n{caption.render()}"
            fits = run["output"].admits(text, block, reserved=reserved)
        if not fits:
            if not OutputBuffer().admits(text, block):
                raise RuntimeError(f"{OutputBuffer.LIMIT_ERROR} This image does not fit in a single MCP response.")
            self.defer_image(run, prepared, reserved)
            return
        # An interrupted worker can return the images already streamed, but
        # only the completed response can say which coordinate maps survived.
        passive_text = dict(text, text=f"Image {identifier}\n{caption.render(set(), suggest_input=False)}")
        self.emit(text, progress=passive_text)
        text_block = run["output"].content[-1]
        try:
            passive_label = label.render(set(), suggest_input=False)
            self.emit(block, progress=dict(block, _meta={"computer-use": dict(metadata, caption=passive_label)}))
        except Exception:
            run["output"].replace((text_block, passive_text))
            raise
        run["imageOutputs"][output_key] = {
            "caption": caption,
            "label": label,
            "text": text_block,
            "metadata": metadata,
            "block": run["output"].content[-1],
            "deliveries": [delivery],
        }
        self.record_image(run, delivery, coalesced=False)

    def record_image(self, run, delivery, *, coalesced):
        if any(image.source is delivery.source and image.png == delivery.png for image in run["images"]):
            return False
        run["images"].append(delivery)
        captured = run["preparedDeliveries"][id(delivery)][3]
        self.send(
            {
                "diagnostic": {"kind": "image_output", "capture": captured, "coalesced": coalesced},
                "executionId": run["id"],
            }
        )
        return True

    @staticmethod
    def _caption_has_visual_refs(caption):
        visual = getattr(caption, "facts", {}).get("visualText")
        # Empty and unavailable reports also carry evidence for the caller.
        return visual is not None

    @classmethod
    def reconcile_image_hints(cls, run, acknowledged, pending_point=None):
        """Describe usable maps and identify an exact newly delivered point mapping."""
        images = []
        current_windows = {}
        pending_source, pending_window = pending_point or (None, None)
        pending_image = None
        for image in run["imageOutputs"].values():
            eligible = set()
            caption = image["caption"]
            identifier = image["metadata"]["imageId"]
            for delivery in image["deliveries"]:
                if id(delivery) not in acknowledged:
                    continue
                current = image_point_hints(delivery.source)
                eligible.update(current.keys())
                for window_ref, point in zip(current.windows, current.points):
                    if point in caption.hints.points and current.owner is not None:
                        current_windows[id(current.owner), window_ref] = (current.generation, identifier)
                        if delivery.source is pending_source and window_ref == pending_window:
                            pending_image = identifier
            images.append((image, eligible))

        stopped = run["cancellation"].cancelled.is_set()
        for image, eligible in images:
            caption, label, metadata = image["caption"], image["label"], image["metadata"]
            if not stopped and (caption.hints.keys() | label.hints.keys()) <= eligible:
                continue
            hints = caption.hints
            if hints.points and not eligible and "observationScope" in metadata:
                # Retain the scope for history compaction while retiring the comparison frame.
                image["metadata"] = {**metadata, "superseded": True}
            notes = []
            for window_ref, point in zip(hints.windows, hints.points):
                replacement = current_windows.get((id(hints.owner), window_ref))
                if point in eligible or replacement is None or replacement[0] <= hints.generation:
                    continue
                note = f"Window {window_ref} coordinates superseded."
                if not stopped:
                    note += f" Use Image {replacement[1]} pixels."
                if len(note) <= len(point):
                    # The final caption must fit the budget reserved for its original hints.
                    notes.append("\n" + note)
            note = "".join(notes)
            current_caption = caption.render(eligible, suggest_input=not stopped)
            current_label = label.render(eligible, suggest_input=not stopped)
            replaced = cls.replace_image_caption(run, image, current_caption + note, current_label + note)
            if note and not replaced:
                replaced = cls.replace_image_caption(run, image, current_caption, current_label)
            if not replaced:
                cls.replace_image_caption(run, image, "", "")
                if pending_image == metadata["imageId"]:
                    pending_image = None
        if pending_image is None or stopped:
            return ""
        return (
            f"\nUse the attached image (Image {pending_image}, Window {pending_window}) in the next computer_use call."
        )

    async def finish(self, error: BaseException | None = None):
        run = _runs.get()
        if run is None or not run["active"] or run["phase"] != "code":
            return
        run["phase"] = "draining"
        if run["cancellation"].cancelled.is_set():
            await self.executor.drain(run["cancellation"])
            cancellation = run["cancellation"]
            interrupted, cancellation.interrupted_input = cancellation.interrupted_input, None
            if interrupted is not None and (
                error is None or isinstance(error, (_ExecutionCancelled, asyncio.CancelledError))
            ):
                error = interrupted
        if run["pending"]:
            if error is None:
                error: BaseException | None = RuntimeError(
                    ("Computer operations outlived their script. Pending operations have finished.")
                )
            await asyncio.gather(*list(run["pending"]), return_exceptions=True)
        script_failed = error is not None
        try:
            feedback = getattr(error, "drag_feedback", None)
            if isinstance(feedback, DragFeedback):
                self.drag_result(feedback, error=error)
            self.flush_observations(run)
            self.publish_output(run, complete=error is None)
        except Exception as failure:
            if error is None:
                error = failure
        try:
            self.log_observations(run)
        except Exception as failure:
            if error is None:
                error = failure
        acknowledged = set()
        for delivery in run["images"]:
            if run["preparedDeliveries"][id(delivery)][0] == hashlib.sha256(delivery.source).digest():
                image_delivered(delivery.source, delivery.coordinates, pixels=delivery.png)
                acknowledged.add(id(delivery))
        for state in run["deliveredObservations"]:
            observation_delivered(state)
        # Host-only failure metadata retains exact pending pixels for delivery feedback.
        # pylint: disable-next=protected-access
        pending_point = error._pending_point_image if isinstance(error, ComputerUseError) else None
        point_hint = self.reconcile_image_hints(run, acknowledged, pending_point)
        run["active"] = False
        run["phase"] = "finished"
        output = run["output"]
        content = None
        result = {
            "_meta": {"computer-use": {"receipts": [receipt_evidence(item) for item in run["actions"].receipts()]}},
        }
        if run["dragResults"]:
            result["_meta"]["computer-use"]["dragResults"] = [record for _original, record in run["dragResults"]]
        # A caught display error only leaves a gap if no subsequent print
        # delivered the same receipt to this caller.
        if error is None and run.get("receiptNotice"):
            error = RuntimeError("Output limit reached while displaying action receipts.")
        if isinstance(error, _ExecutionCancelled):
            # Let the supervisor fit the stop notice and receipts together.
            if run.get("receiptNotice"):
                result["_meta"]["computer-use"]["stopReceipts"] = run["receiptNotice"]
            result["isError"] = True
        elif error is not None:
            if isinstance(error, ComputerUseError):
                result["_meta"]["computer-use"]["failure"] = failure_evidence(error)
            menu_hint = ""
            if (
                isinstance(error, ComputerUseError)
                and error.observed_menu_window is not None
                and any(state is error.observation for state in run["deliveredObservations"])
            ):
                menu_hint = (
                    f"\nA new AX menu was observed in Window {error.observed_menu_window} after the input. "
                    f"Use its menu elements in Window {error.observed_menu_window}. Exact opener unconfirmed."
                )
            hints = menu_hint + point_hint
            if run.get("receiptNotice"):
                hints += "\n" + run["receiptNotice"]
            if isinstance(error, ComputerUseError) and error.effect == "none":
                actions = result["_meta"]["computer-use"]["receipts"]
                count = sum(item["status"] == "dispatched" for item in actions)
                if count:
                    noun = "action" if count == 1 else "actions"
                    hints = (
                        "\nThis effect applies to the failed operation only. "
                        f"Check {count} dispatched {noun} in this call before retrying."
                    ) + hints
            verification = getattr(error, "experience_verification", None)
            if isinstance(verification, dict):
                result["_meta"]["computer-use"]["verification"] = verification
                if verification.get("hint"):
                    hints += "\n" + verification["hint"]
            if not run.get("evaluationStarted"):
                hints += "\nCode execution: not started."
            limit = 4096 - len(hints)
            if isinstance(error, ComputerUseError):
                accepted, number = run.get("errorAction", (None, None))
                published = number if error.action_receipt is accepted else None
                message = failure_text(error, limit=limit, action_number=published) + hints
            else:
                reason = str(error)
                if isinstance(error, StopIteration) and not reason:
                    reason = "no next item."
                message = (type(error).__name__ + ": " + reason)[:limit] + hints
            # A script error takes precedence over a later publication error.
            # Keep access to its deferred pages without losing the original
            # diagnostic, receipt counts or any already admitted evidence.
            notes = list(self.historical_notices(run))
            if script_failed and not run["cancellation"].cancelled.is_set():
                for number, name in run.get("missedCaptures", ()):
                    notes.append((number, f"Deferred capture: print({name}.read_details())"))
            combined = message
            notice_ids = []
            for number, note in notes:
                if len(combined) + len(note) + 1 <= 4096:
                    combined += "\n" + note
                    notice_ids.append(number)
            meta = result["_meta"]["computer-use"]
            content = output.fit_reads(combined)
            if content is None and not output.append_terminal_diagnostic(combined):
                if output.reclaim_stdout_for_diagnostic(combined) or combined == message:
                    meta["terminalDiagnostic"] = combined
                else:
                    combined = message
                    if not output.append_terminal_diagnostic(message):
                        output.reclaim_stdout_for_diagnostic(message)
                        meta["terminalDiagnostic"] = message
            if "failure" not in meta and "terminalDiagnostic" not in meta:
                # A script exception can share the final block with prints
                # or a tree. Mark its exact suffix without copying the text.
                meta["terminalSuffixChars"] = len(combined)
            if combined != message:
                meta["captureNotices"] = notice_ids
            result["isError"] = True
        else:
            for number, note in self.historical_notices(run):
                if output.append_if_fits({"type": "text", "text": note}):
                    break
                result["_meta"]["computer-use"].setdefault("captureNotices", []).append(number)
            content = output.final_content(metadata=result["_meta"]["computer-use"])
            if not content:
                content.append({"type": "text", "text": "Completed (no output)."})
        if len(self._captured_observations) >= _CAPTURED_OBSERVATIONS:
            # Older automatic names will be evicted before the next script.
            result["_meta"]["computer-use"]["captureFloor"] = self._captured_observations[-_CAPTURED_OBSERVATIONS][0]
        result["content"] = output.final_content() if content is None else content

        def marks(observed):
            marked = []
            for index, block in enumerate(result["content"]):
                entry = observed.get(id(block))
                if not entry:
                    continue
                text, mark = entry
                if block["text"] != text:
                    # A diagnostic can share the last text block. Never mark
                    # it as a trimmable tree. A retained continuation still
                    # belongs to this capture if its entire prefix survived.
                    if "capture" not in mark or not block["text"].startswith(text + "\n\n"):
                        continue
                    mark = {**mark, "sha256": hashlib.sha256(utf8(block["text"])).hexdigest()}
                marked.append({"index": index, **mark})
            return marked

        meta = result["_meta"]["computer-use"]
        if "backgroundClick" in run:
            meta["backgroundClick"] = run["backgroundClick"]
        if "observedWindow" in run and not result.get("isError"):
            window = run["observedWindow"]
            image = _observed_image(run, result["content"], acknowledged)
            identified = window and (window["title"].strip() or "catalogueTitle" in window)
            meta["observedWindow"] = window if image or identified else None
            if image:
                meta["observedImage"] = image
        meta["observationBlocks"] = marks(run.get("publishedObservations", {}))
        contexts = []
        for mark in meta["observationBlocks"]:
            context = mark.pop("context", None)
            if context:
                contexts.append({"index": mark["index"], "sha256": mark["sha256"], **context})
        if contexts:
            meta["observationContext"] = contexts
        omitted = run.get("omittedObservations")
        if omitted:
            meta["omittedObservationBlocks"] = marks(omitted)
        completed = self.executor.take_activity_reports()
        if completed:
            result["completedActivity"] = completed
        scope = application_activity_scope.get()
        if scope:
            result["activityRetained"] = self.executor.has_activity_scope(scope)
        self.send({**result, "executionId": run["id"]})
        return result

    def script_builtins(self):
        """Account only for explicit waits on the script thread.

        Imports by SDK modules, the driver and other threads retain the
        interpreter's time module and ordinary stall deadlines.
        """
        def sleep(seconds):
            run = _runs.get()
            on_script_thread = run is not None and run.get("script_thread") == threading.get_ident()
            if not on_script_thread or type(seconds) not in (int, float) or not 0 < seconds <= 60:
                return time.sleep(seconds)
            self.diagnostic({"kind": "script_wait", "seconds": seconds})
            if run["cancellation"].cancelled.wait(seconds):
                raise _ExecutionCancelled("Tool execution cancelled during a wait.")
            return None

        script_time = types.ModuleType("time")
        vars(script_time).update(vars(time), sleep=sleep)

        def import_module(name, *args, **kwargs):
            module = builtins.__import__(name, *args, **kwargs)
            return script_time if module is time else module

        return {**vars(builtins), "__import__": import_module}

    def namespace(self):
        if self.computer_factory is Computer and os.environ.get("COMPUTER_USE_EXPERIENCE_DISABLED") != "1":
            library = ExperienceLibrary(on_bind=self.offer_experience, on_call=self.record_experience)
            computer = Computer(app_provider=library, input_mode=self.input_mode)
        elif self.computer_factory is Computer:
            computer = Computer(input_mode=self.input_mode)
        else:
            computer = self.computer_factory()
        namespace = dict(
            __name__="__computer_use__",
            __builtins__=self.script_builtins(),
            computer=computer,
            print=self.print,
            print_image=self.print_image,
            **_PRELOADED_TYPES,
        )
        return namespace

    def offer_experience(self, card):
        key = card["app"], card["revision"]
        run = _runs.get()
        if not run or not run["active"] or key in self._offered_experiences:
            return
        signatures = ", ".join(row["signature"] for row in card["methods"])
        self.emit({"type": "text", "text": f"Published methods on computer.app({key[0]!r}): {signatures}"})
        self._offered_experiences.add(key)

    def record_experience(self, call):
        if not self.executor.is_owner:
            self.executor.call(self.record_experience, call)
            return
        run = _runs.get()
        if run and run["active"]:
            if "index" not in call:
                call["index"] = run["experienceCount"]
                run["experienceCount"] += 1
            fields = {key: call[key] for key in ("app", "revision", "method", "status")}
            self.diagnostic({"kind": "experience_call", "index": call["index"], "call": fields})

    def evaluate(self, compiled, run):
        """Run ordinary synchronous Python away from the event-loop owner.

        The trace only interrupts model-code frames; SDK/backend finally blocks
        retain their own cancellation and cleanup responsibilities. The parent
        worker supervisor still owns termination of uninterruptible native code.
        """
        cancellation = run["cancellation"]

        def trace(frame, event, argument):
            filename = frame.f_code.co_filename
            if filename != "computer-use-agent.py" and not filename.startswith("<computer-use-experience:"):
                return None
            if cancellation.cancelled.is_set():
                raise _ExecutionCancelled("Tool execution cancelled; no further statements were run.")
            return trace

        previous = sys.gettrace()
        with (
            execution_scope(self.executor, cancellation),
            lookup_continuation_scope(visual_coordinates=visual_coordinates),
            point_preview_output(self.executor, self.present_point_preview),
            display_read_results(self.read_result),
        ):
            sys.settrace(trace)
            try:
                run["script_thread"] = threading.get_ident()
                run["evaluationStarted"] = True
                if "backgroundClick" in run:
                    from .background_click import execute

                    execute(compiled, self.task_namespace, self._initial_computer, run)
                else:
                    exec(compiled, self.task_namespace, self.task_namespace)  # noqa: S102
            except Exception as error:  # noqa: BLE001 - return script errors as data across the thread boundary
                # asyncio.Future cannot carry an escaping StopIteration as its exception.
                return error
            finally:
                sys.settrace(previous)

    async def lookup_catalogue_target(self, run):
        """Resolve only the last live observation once, with a separate bounded read."""
        if run["pending"] or run["cancellation"].cancelled.is_set():
            return
        self.flush_observations(run)
        start = run["readbackStart"]
        for entry in reversed(run["outputEntries"][start:]):
            if entry["kind"] == "observation":
                break
        else:
            return
        observation = entry["observation"]
        if entry["superseded"] or observation["source"] is not self._catalogue_source:
            return
        target = observed_window(observation.get("document"), catalogue=True)
        if not target:
            return
        try:
            with execution_scope(self.executor, run["cancellation"]), operation_budget(_CATALOGUE_TIMEOUT_MS):
                match = await asyncio.to_thread(_catalogue_target, self._list_windows, target)
        except (ComputerUseError, OSError, RuntimeError, ValueError):
            # Catalogue absence must not turn a completed desktop operation into a failure.
            return
        if match is not None:
            run["catalogueObservation"] = observation
            run["catalogueTarget"] = match

    async def cancel_worker(self, worker, cancellation):
        cancellation.cancel()

        async def settle():
            await self.executor.drain(cancellation)
            try:
                await worker
            except BaseException:
                # The original cancellation remains the public outcome. The
                # native operation has already retained its own effect receipt.
                pass

        settling = asyncio.create_task(settle())
        while not settling.done():
            try:
                await asyncio.shield(settling)
            except asyncio.CancelledError:
                # Repeated stop requests cannot abandon cleanup or the worker.
                continue
        await settling

    async def execute(self, message, *, cancellation=None):
        if self.closed:
            result = dict(content=[dict(type="text", text="Execution runtime is closed.")], isError=True)
            self.send({**result, "executionId": message["executionId"]} if "executionId" in message else result)
            return result
        if message.get("code") is None and message.get("activityScope"):
            result = {"content": []}
            try:
                cleanup = await self.executor.end_activity_scope(message["activityScope"])
                result["_meta"] = {"computer-use": {"activityCleanup": cleanup}}
                if any(report.get("cleanup") == "unconfirmed" for report in cleanup):
                    result["isError"] = True
                    result["content"].append({
                        "type": "text", "text": "Application activity cleanup is unconfirmed for one or more drivers.",
                    })
            except Exception as error:  # noqa: BLE001 - report cleanup independently of the last script
                result = {"isError": True, "content": [{"type": "text", "text": f"Activity cleanup: {error}"}]}
            self.send({**result, "executionId": message["executionId"]} if "executionId" in message else result)
            return result
        execution = asyncio.current_task()
        # Bound automatic capture retention across calls. Ordinary user
        # bindings are untouched.
        while len(self._captured_observations) > _CAPTURED_OBSERVATIONS:
            _, name, state = self._captured_observations.popleft()
            if self.task_namespace.get(name) is state:
                self.task_namespace.pop(name)
        code, id_ = message["code"], message["executionId"]
        run = Record(
            id=id_,
            active=True,
            phase="code",
            output=OutputBuffer(),
            experienceCount=0,
            outputEntries=[],
            readbackStart=0,
            observationEntries=[],
            lastWrite=None,
            writeCount=0,
            writeContexts={},
            receiptWrites={},
            publishing=False,
            observations=ObservationOutput(self.presenter),
            images=[],
            imageOutputs={},
            deferredImages=set(),
            pending=set(),
            observationLogs=deque(),
            actions=ActionPresentation(),
            omittedReceipts={},
            dragResults=[],
            readResults={},
            imageContexts=WeakIdentityMap(),
            preparedImages={},
            preparedDeliveries={},
            imageVariants={},
            presentations={},
            deliveredObservations=[],
            cancellation=ExecutionCancellation() if cancellation is None else cancellation,
        )
        run["cancellation"].track_executor(self.executor)
        scope = application_activity_scope.set(message.get("activityScope"))
        token = _runs.set(run)
        self.executions[execution] = run
        try:
            try:
                if run["cancellation"].cancelled.is_set():
                    raise _ExecutionCancelled()
                if message.get("clearBaselines") is True:
                    self.presenter.invalidate()
                if message.get("backgroundClick") is True:
                    run["backgroundClick"] = "deferred"
                    compiled = code
                else:
                    compiled = compile(code + "\n", "computer-use-agent.py", "exec", dont_inherit=True)
                worker = asyncio.create_task(asyncio.to_thread(self.evaluate, compiled, run))
                try:
                    # Cancelling the waiting task cannot abandon the executing
                    # thread. First stop SDK admission, then settle native work
                    # and the script before publishing a result.
                    script_error = await asyncio.shield(worker)
                    if script_error is None and self._list_windows is not None:
                        worker = asyncio.create_task(self.lookup_catalogue_target(run))
                        await asyncio.shield(worker)
                except asyncio.CancelledError:
                    await self.cancel_worker(worker, run["cancellation"])
                    raise
            except BaseException as error:
                return await self.finish(error)
            return await self.finish(script_error)
        finally:
            _runs.reset(token)
            application_activity_scope.reset(scope)
            self.executions.pop(execution)

    async def close(self):
        self.closed = True
        active = [task for task in self.executions if task is not asyncio.current_task()]
        for task in active:
            task.cancel()
        if active:
            await asyncio.gather(*active, return_exceptions=True)
        try:
            await self.executor.aclose()
        finally:
            self.presenter.close()
            for _, name, value, _ in self._captured_images:
                if self.task_namespace.get(name) is value:
                    self.task_namespace.pop(name)
            self._captured_images.clear()
            self._captured_image_bytes = 0
            self.presentation_images.clear()
            set_drag_result_handler(None)


_original_print = builtins.print


class _ExecutionCancelled(BaseException):
    """Stop remaining model statements without being caught as an SDK error."""


class ConsoleWriter(io.TextIOBase):
    "Discard raw process output; only the explicit print hook emits content."

    def __init__(self, runtime):
        self.runtime = runtime

    def write(self, text):
        if not isinstance(text, str):
            raise TypeError("write() argument must be str")
        return len(text)

    def flush(self):
        pass


async def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-global-input", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--input-mode", choices=("default", "foreground"), default="default")
    args = parser.parse_args(argv)
    from .worker_transport import worker_connection

    protocol = consume_protocol()
    ready_requested = os.environ.pop(READY_ENV, None) == "1"
    canonical_pipeline = os.environ.pop(PIPELINE_TAG_ENV, None) == "1"
    reader, writer = await worker_connection()

    messages = WorkerMessageWriter(writer, protocol=protocol, canonical_pipeline=canonical_pipeline)
    guard_client = None
    if os.name == "nt":
        from .windows_input import GUARD_ENV, GuardClient

        if os.environ.pop(GUARD_ENV, None) == "1":
            guard_client = GuardClient(messages.send)
    if not args.allow_global_input:
        disable_global_input_for_process()
    runtime = Runtime(
        messages.send, input_mode=args.input_mode,
        send_observation=messages.send_observation,
        send_pipeline=messages.send_pipeline if canonical_pipeline else None,
    )
    sys.stdout = sys.stderr = ConsoleWriter(runtime)
    builtins.print = runtime.print
    if ready_requested:
        messages.send(dict(ready=True))
        await writer.drain()

    async def stop():
        await runtime.close()
        messages.flush()
        writer.close()

    loop = asyncio.get_running_loop()
    try:
        loop.add_signal_handler(signal.SIGTERM, lambda: asyncio.create_task(stop()))
    except RuntimeError:
        pass
    current = execution_id = cancellation = None
    try:
        while True:
            message = await read_message(reader, protocol=protocol)
            if message is None:
                break
            if guard_client is not None and "inputGuard" in message:
                guard_client.receive(message)
                continue
            if "cancelExecutionId" in message:
                if current is not None and not current.done() and message["cancelExecutionId"] == execution_id:
                    cancellation.cancel()
                continue
            if "previewOutput" in message:
                if runtime.executor.preview_targets is not None:
                    try:
                        runtime.executor.preview_targets.configure(message["previewOutput"])
                    except Exception:  # noqa: BLE001 - the preview producer cannot cancel the active script
                        _LOG.debug("Window preview producer configuration failed.", exc_info=True)
                continue
            if current is not None and not current.done():
                raise RuntimeError("Worker received concurrent executions")
            execution_id = message["executionId"]
            cancellation = ExecutionCancellation()
            if guard_client is None:
                current = asyncio.create_task(runtime.execute(message, cancellation=cancellation))
            else:
                from computer_use.windows_guard import _supervised_drivers

                with _supervised_drivers(guard_client.reserve):
                    current = asyncio.create_task(runtime.execute(message, cancellation=cancellation))
        if current is not None and not current.done():
            current.cancel()
    finally:
        await runtime.close()
        messages.flush()
        writer.close()
        await writer.wait_closed()


if __name__ == "__main__":
    asyncio.run(main())
