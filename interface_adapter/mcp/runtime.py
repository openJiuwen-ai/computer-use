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
from itertools import pairwise

from computer_use import Computer
from computer_use.client.computer import computer_for_controller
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
    ImagePointHints,
    image_caption,
    image_delivered,
    image_label,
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
from computer_use.session.events import observation_delivered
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
)
from computer_use.session.results import display_read_results, is_text_page, read_value_text
from computer_use.types import DragFeedback

from .drag_presentation import drag_result_record
from .image_delivery import ImageBudget, fit_image, prepare_image, project_document
from .image_presentation import PresentationImages
from .output import ObservationOutput, ObservationPresenter, OutputBuffer, OutputReservation
from .preview.targets import PreviewTargets
from .receipts import failure_evidence, failure_text, receipt_evidence
from .receipts import receipt_summary as _receipt_summary
from .window_images import independent_window_images
from .worker_lifecycle import READY_ENV
from .worker_transport import PIPELINE_TAG_ENV, WorkerMessageWriter, consume_protocol, read_message

_runs = ContextVar("computer_use_execution", default=None)
_LOG = logging.getLogger(__name__)
_CAPTURED_IMAGE_BYTES = 32 * 1024 * 1024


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
    def __init__(self, send, computer_factory=Computer, *, send_observation=None, send_pipeline=None):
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
        self.executions = set()
        self.closed = False
        self._next_captured_observation = 0
        self._captured_observations = deque()
        self._image_clients = {}
        self._next_image_client = 0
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

    def emit(self, block, merge_text=False, *, progress=None, receipt=None, stdout=False):
        if not self.executor.is_owner:
            self.executor.call(self.emit, block, merge_text, progress=progress, receipt=receipt, stdout=stdout)
            return
        run = _runs.get()
        if run is None or not run["active"]:
            return
        # Receipt/stdout progress remains available to the supervisor if the
        # worker is interrupted. The final response is assembled from ordered
        # slots so superseded automatic observations need not reach the model.
        output = block if progress is None else progress
        if run["publishing"]:
            # The supervisor already has all script output, including later
            # receipts. Its merge boundaries differ from the final response.
            run["stream"].append(dict(output), merge_text)
        run["output"].append(dict(block), merge_text)
        if not run["publishing"]:
            run["outputEntries"].append({"kind": "block", "block": dict(block), "merge": merge_text, "stdout": stdout})
        message = {"output": output, "mergeText": merge_text, "executionId": run["id"]}
        if stdout:
            message["stdout"] = True
        if receipt is not None:
            message["receipt"] = receipt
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
        run["stream"] = run["output"]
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
        for entry in entries:
            try:
                if entry["kind"] == "block":
                    cost = costs[id(entry)]
                    reserved.bytes -= cost.bytes
                    reserved.text -= cost.text
                    reserved.blocks -= cost.blocks
                    run["output"].append(dict(entry["block"]), entry["merge"], stdout=entry["stdout"])
                elif entry["kind"] == "read":
                    run["output"].append_read(entry["block"]["text"])
                elif entry["kind"] == "image":
                    self.emit_image(entry["delivery"], reserved=reserved)
                else:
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
                        self.publish_observation(run, entry["observation"], reserved)
            except Exception as error:  # noqa: BLE001 - retain later receipts, then rethrow the rendering failure
                # Rendering an earlier capture must not erase receipts for
                # later inputs which already completed in the script.
                if failure is None:
                    failure = error
        if failure is not None:
            raise failure

    def defer_observation(self, observation, budget="MCP text budget"):
        state = observation.get("sourceState", observation["state"])
        message = f"Tree: deferred ({budget})."
        if not isinstance(state, LazyObservation):
            return message + " Captured detail pages are unavailable."
        namespace = self.task_namespace
        while True:
            self._next_captured_observation += 1
            name = f"captured_observation_{self._next_captured_observation}"
            if name not in namespace:
                break
        namespace[name] = state
        self._captured_observations.append((name, state))
        return message + (
            f"\npage = {name}.read_details()  # Automatically prints the captured page."
            f"\nContinue with {name}.read_details(cursor=page.next) when page.next is set."
        )

    def publish_observation(self, run, observation, reserved):
        gap = observation.get("presentationGap")
        text = gap or self.presenter.text(observation)
        delivery = observation.get("imageDelivery")
        available = run["output"].remaining_text_bytes - reserved.text
        caption_bytes = 0
        if delivery is not None:
            # Reserve the standalone caption because a deferred tree no
            # longer supplies the window and coordinate context.
            index = len(run["imageOutputs"]) + 1
            for offset, member in enumerate(delivery.members or (delivery,)):
                label = image_label(member.source, False, member.coordinates)
                caption_bytes += len(utf8(f"Image {run['id']}.{index + offset}\n{label}"))
        remaining = available - caption_bytes
        text_limit = len(utf8(text)) > remaining
        block = {"type": "text", "text": text}
        deferred = text_limit or not run["output"].admits(block, reserved=reserved)
        if deferred:
            text = self.defer_observation(observation, "MCP text budget" if text_limit else "MCP output budget")
            block = {"type": "text", "text": text}
        fits = len(utf8(text)) <= remaining and run["output"].admits(block, reserved=reserved)
        if fits:
            self.emit(block)
            if not gap and not deferred:
                self.presenter.delivered(observation)
                run["deliveredObservations"].append(observation.get("sourceState", observation["state"]))
        if delivery is not None and caption_bytes <= available:
            if fits and not deferred:
                run["imageContexts"].set(delivery.source, True)
            self.emit_image(
                delivery, captured_after_action=observation.get("capturedAfterAction"), reserved=reserved,
            )
        if not fits:
            if delivery is not None and caption_bytes > available:
                text += " Image caption exceeds the remaining text budget."
            raise RuntimeError(text)

    def action(self, receipt):
        if not self.executor.is_owner:
            self.executor.call(self.action, receipt)
            return
        run = _runs.get()
        if run is None or not run["active"]:
            return
        self.flush_observations(run)
        with run["actions"].render_for_output(receipt) as (number, text):
            write = run["lastWrite"]
            if write is not None:
                write["dispatched"] = receipt["status"] == "dispatched"
                write["action"] = (current_operation_budget(), number) if write["dispatched"] else None
            self.emit(
                {"type": "text", "text": text},
                True,
                receipt={"number": number, **_receipt_summary(receipt)},
            )

    def text_page(self, source, page):
        if not self.executor.is_owner:
            self.executor.call(self.text_page, source, page)
            return
        run = _runs.get()
        if run is None or not run["active"]:
            return
        self.flush_observations(run)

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
        entry = {"kind": "read", "block": {"type": "text", "text": shown}}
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
            entry.update(kind="block", merge=True, stdout=True)
            self.send({"pinRead": index, "executionId": run["id"]})
        return True

    def observation(self, event):
        if not self.executor.is_owner:
            self.executor.call(self.observation, event)
            return
        run = _runs.get()
        if event["kind"] == "invalidate":
            self.presenter.invalidate(event["source"])
            if run is not None:
                run["observations"].invalidate(event["source"])
                for entry in run["outputEntries"]:
                    if entry["kind"] == "observation" and entry["observation"]["source"] is event["source"]:
                        entry["superseded"] = True
            return
        if run is None or not run["active"]:
            return
        if event["kind"] == "before-write":
            self.flush_observations(run)
            run["lastWrite"] = {"source": event["source"], "dispatched": False}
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
            self.emit(dict(type="text", text=message), True)
            return
        write = run["lastWrite"]
        observation = dict(event["observation"], write=write)
        self.flush_observations(run)
        budget = current_operation_budget()
        action = write.get("action") if write is not None and write["source"] is observation["source"] else None
        if action is not None and budget is not None and action[0] is budget:
            # An explicit read after the write has a different operation budget.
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
            cached = run["preparedImages"].get(id(png)) if png is not None else None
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

    def prepared_image(self, png):
        """Use one actual encoded delivery for both geometry and image output."""
        run = _runs.get()
        if run is None:
            return prepare_image(png)
        prepared = self._source_delivery(run, png)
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
                intact = fingerprint == hashlib.sha256(delivery.source).digest()
                result = fit_image(delivery, available, source_intact=intact)
                data = base64.b64encode(result.png).decode("ascii")
                prepared = (fingerprint, result, data, metadata, scope, ())
            budget.reserve(prepared[1])
        run["imageVariants"][key] = prepared
        run["preparedImages"][id(delivery.source)] = prepared
        run["preparedDeliveries"][id(prepared[1])] = prepared
        return prepared

    def _source_delivery(self, run, png):
        presented = self.presentation_images.prepared(png)
        if presented is not None:
            return presented
        png = presented_capture(png)
        fingerprint = hashlib.sha256(png).digest()
        cached = run["preparedImages"].get(id(png))
        if cached is None or cached[0] != fingerprint or cached[1].source is not png:
            if run["phase"] == "draining":
                raise RuntimeError(
                    "Image was not prepared within its originating operation; no late image encoding started"
                )
            budget = current_operation_budget()
            if budget is not None:
                budget.checkpoint()
            delivery = prepare_image(png)
            members = tuple(self._source_delivery(run, member) for member in independent_window_images(png))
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
        marked = observation_marked(original)
        if view is not None:
            png = view.screenshot
        elif marked is not None:
            png = marked
        else:
            png = observation_screenshot(original)
        delivery = self.prepared_image(png) if png is not None else None
        coordinates = delivery.coordinates if delivery is not None else None
        previous = view.coordinates if view is not None else None
        marked_frame = previous if marked is png else None
        if (
            marked_frame is not None and coordinates is not None
            and coordinates.source_size == marked_frame.delivered_size
        ):
            # OCR drew on the existing presentation. The marked copy's own
            # resize therefore starts in that frame, not the native desktop.
            coordinates = marked_frame.followed_by(coordinates)
        resized = previous is not None and coordinates is not None and previous != coordinates
        if view is not None and not resized:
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

        def emit_ordinary():
            if not ordinary:
                return
            text = (" " if sep is None else sep).join(read_value_text(value) for value in ordinary)
            if end not in (None, "\n"):
                text += end
            self.emit(dict(type="text", text=text), True, stdout=True)
            ordinary.clear()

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

    def defer_image(self, run, prepared, reserved):
        """Keep the prepared frame available for explicit delivery in a later call."""
        delivery = prepared[1]
        identity = id(delivery)
        if identity in run["deferredImages"]:
            return
        size = len(delivery.source) + 2 * len(delivery.png) + len(prepared[2])
        namespace = self.task_namespace
        while True:
            self._next_captured_image += 1
            name = f"captured_image_{self._next_captured_image}"
            if name not in namespace:
                break
        note = {"type": "text", "text": f"Image: deferred (MCP output budget). Retrieve it with print_image({name})."}
        if not run["output"].admits(note, reserved=reserved):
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

    def _trim_image_clients(self, limit):
        while len(self._image_clients) > limit:
            name, client = self._image_clients.pop(next(iter(self._image_clients)))
            if self.task_namespace.get(name) is client:
                self.task_namespace.pop(name)

    def bind_image_client(self, caption, label):
        """Keep the window's owning session addressable even if the script reassigns its client."""
        if not caption.hints.windows or caption.controller_ref is None:
            return caption, label
        controller = caption.controller_ref()
        if getattr(controller, "_executor", None) is not self.executor or getattr(controller, "_sdk_closed", False):
            return replace(caption, hints=ImagePointHints()), replace(label, hints=ImagePointHints())
        namespace = self.task_namespace
        default = namespace.get("computer")
        if isinstance(default, Computer) and getattr(default, "_controller", None) is controller:
            return caption, label
        entry = self._image_clients.pop(controller, None)
        if entry is None or namespace.get(entry[0]) is not entry[1]:
            while True:
                self._next_image_client += 1
                name = f"captured_computer_{self._next_image_client}"
                if name not in namespace:
                    break
            client = computer_for_controller(controller)
            namespace[name] = client
            entry = name, client
        self._image_clients[controller] = entry
        return replace(caption, computer_name=entry[0]), replace(label, computer_name=entry[0])

    def emit_image(self, delivery, *, captured_after_action=None, reserved=None):
        if delivery.members:
            for member in delivery.members:
                self.emit_image(member, captured_after_action=captured_after_action, reserved=reserved)
            return
        run = _runs.get()
        png = delivery.source
        prepared = run["preparedDeliveries"][id(delivery)] if run is not None else None
        source_matches = prepared is None or prepared[0] == hashlib.sha256(png).digest()
        scope = image_output_scope(png) if source_matches else None
        output_key = delivery.output_key(scope)
        context_shown = run is not None and run["imageContexts"].has(png)
        # Mutated bytes cannot borrow their replacement's provenance or map.
        # The immutable encoded output still depicts the originally printed image.
        caption_source = png if source_matches else delivery.png
        caption = image_caption(caption_source, context_shown, delivery.coordinates)
        label = caption if context_shown else image_caption(caption_source, True, delivery.coordinates)
        caption, label = self.bind_image_client(caption, label)
        if run is not None and run["active"] and output_key in run["imageOutputs"]:
            # Prefer a later identical bitmap that carries richer OCR evidence so
            # auto's escalate capture is not lost to pixel-only deduplication.
            existing = run["imageOutputs"][output_key]
            richer = self._caption_has_visual_refs(caption) and not self._caption_has_visual_refs(existing["caption"])
            if richer and self.replace_image_caption(
                run, existing, caption.render(), label.render(), reserved=reserved,
            ):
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
        # An interrupted worker can return the images already streamed, but
        # only the completed response can say which coordinate maps survived.
        passive_text = dict(text, text=f"Image {identifier}\n{caption.render(set())}")
        passive_image = dict(block, _meta={"computer-use": dict(metadata, caption=label.render(set()))})
        if not run["output"].admits(text, block, reserved=reserved) or (
            run["publishing"] and not run["stream"].admits(passive_text, passive_image)
        ):
            if not OutputBuffer().admits(text, block):
                raise RuntimeError(f"{OutputBuffer.LIMIT_ERROR} This image does not fit in a single MCP response.")
            self.defer_image(run, prepared, reserved)
            return
        self.emit(text, progress=passive_text)
        text_block = run["output"].content[-1]
        try:
            self.emit(block, progress=passive_image)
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
        return isinstance(visual, dict) and bool(visual.get("lines"))

    @classmethod
    def reconcile_image_hints(cls, run, acknowledged, pending_point=None):
        """Describe usable maps and identify an exact newly delivered point mapping."""
        images = []
        current_windows = {}
        pending_source, pending_window = pending_point or (None, None)
        pending_image = None
        client_hint = ""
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
                            if caption.computer_name != "computer":
                                client_hint = f" Reuse {caption.computer_name}. A new Computer() has no map."
            images.append((image, eligible))

        for image, eligible in images:
            caption, label, metadata = image["caption"], image["label"], image["metadata"]
            if (caption.hints.keys() | label.hints.keys()) <= eligible:
                continue
            hints = caption.hints
            notes = []
            for window_ref, point in zip(hints.windows, hints.points):
                replacement = current_windows.get((id(hints.owner), window_ref))
                if point in eligible or replacement is None or replacement[0] <= hints.generation:
                    continue
                note = f"Window {window_ref} coordinates superseded. Use Image {replacement[1]} pixels."
                if len(note) <= len(point):
                    # The final caption must fit the budget reserved for its original hints.
                    notes.append("\n" + note)
            note = "".join(notes)
            current_caption = caption.render(eligible)
            current_label = label.render(eligible)
            replaced = cls.replace_image_caption(run, image, current_caption + note, current_label + note)
            if note and not replaced:
                replaced = cls.replace_image_caption(run, image, current_caption, current_label)
            if not replaced:
                cls.replace_image_caption(run, image, "", "")
                if pending_image == metadata["imageId"]:
                    pending_image = None
        if pending_image is None:
            return ""
        return (
            f"\nUse the attached image (Image {pending_image}, Window {pending_window}) in the next computer_use call."
            + client_hint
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
        result = {
            "_meta": {"computer-use": {"receipts": [receipt_evidence(item) for item in run["actions"].receipts()]}},
        }
        if run["dragResults"]:
            result["_meta"]["computer-use"]["dragResults"] = [record for _original, record in run["dragResults"]]
        message = None
        if isinstance(error, _ExecutionCancelled):
            # The supervising host supplies the user-facing stop notice.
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
            verification = getattr(error, "experience_verification", None)
            if isinstance(verification, dict):
                result["_meta"]["computer-use"]["verification"] = verification
                if verification.get("hint"):
                    hints += "\n" + verification["hint"]
            if not run.get("evaluationStarted"):
                hints += "\nCode execution: not started."
            limit = 4096 - len(hints)
            if isinstance(error, ComputerUseError):
                message = failure_text(error, limit=limit) + hints
            else:
                reason = str(error)
                if isinstance(error, StopIteration) and not reason:
                    reason = "no next item."
                message = (type(error).__name__ + ": " + reason)[:limit] + hints
            result["isError"] = True
        result["content"] = output.final_content(message, metadata=result["_meta"]["computer-use"])
        if error is None and not result["content"]:
            result["content"].append({"type": "text", "text": "Completed (no output)."})
        completed = self.executor.take_activity_reports()
        if completed:
            result["completedActivity"] = completed
        scope = application_activity_scope.get()
        if scope:
            result["activityRetained"] = self.executor.has_activity_scope(scope)
        self.send(result)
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
            computer = Computer(app_provider=library)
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
            lookup_continuation_scope(),
            point_preview_output(self.executor, self.present_point_preview),
            display_read_results(self.read_result),
        ):
            sys.settrace(trace)
            try:
                run["script_thread"] = threading.get_ident()
                run["evaluationStarted"] = True
                exec(compiled, self.task_namespace, self.task_namespace)  # noqa: S102
            except Exception as error:  # noqa: BLE001 - return script errors as data across the thread boundary
                # asyncio.Future cannot carry an escaping StopIteration as its exception.
                return error
            finally:
                sys.settrace(previous)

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
            self.send(result)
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
            self.send(result)
            return result
        execution = asyncio.current_task()
        self.executions.add(execution)
        # Bound automatic capture retention across calls. Ordinary user
        # bindings are untouched.
        self._trim_image_clients(128)
        while len(self._captured_observations) > 128:
            name, state = self._captured_observations.popleft()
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
            observationEntries=[],
            lastWrite=None,
            publishing=False,
            observations=ObservationOutput(self.presenter),
            images=[],
            imageOutputs={},
            deferredImages=set(),
            pending=set(),
            observationLogs=deque(),
            actions=ActionPresentation(),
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
        try:
            try:
                if run["cancellation"].cancelled.is_set():
                    raise _ExecutionCancelled()
                compiled = compile(
                    code + "\n",
                    "computer-use-agent.py",
                    "exec",
                    dont_inherit=True,
                )
                worker = asyncio.create_task(asyncio.to_thread(self.evaluate, compiled, run))
                try:
                    # Cancelling the waiting task cannot abandon the executing
                    # thread. First stop SDK admission, then settle native work
                    # and the script before publishing a result.
                    script_error = await asyncio.shield(worker)
                except asyncio.CancelledError:
                    await self.cancel_worker(worker, run["cancellation"])
                    raise
            except BaseException as error:
                return await self.finish(error)
            return await self.finish(script_error)
        finally:
            _runs.reset(token)
            application_activity_scope.reset(scope)
            self.executions.discard(execution)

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
            self._trim_image_clients(0)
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
        messages.send,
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
    current = None
    try:
        while True:
            message = await read_message(reader, protocol=protocol)
            if message is None:
                break
            if guard_client is not None and "inputGuard" in message:
                guard_client.receive(message)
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
            if guard_client is None:
                current = asyncio.create_task(runtime.execute(message))
            else:
                from computer_use.windows_guard import _supervised_drivers

                with _supervised_drivers(guard_client.reserve):
                    current = asyncio.create_task(runtime.execute(message))
        if current is not None and not current.done():
            current.cancel()
    finally:
        await runtime.close()
        messages.flush()
        writer.close()
        await writer.wait_closed()


if __name__ == "__main__":
    asyncio.run(main())
