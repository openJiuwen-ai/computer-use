# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Worker-process entry point: persistent Python execution embedding the computer_use SDK."""

import argparse
import asyncio
import base64
import builtins
import hashlib
import io
import logging
import os
import pprint
import signal
import sys
from collections import deque
from contextvars import ContextVar
from dataclasses import replace

from computer_use import Computer
from computer_use.client.execution import (
    ExecutionCancellation,
    SessionExecutor,
    current_operation_controller,
    execution_scope,
)
from computer_use.client.host import (
    disable_global_input_for_process,
    lookup_continuation_scope,
    set_action_handler,
    set_diagnostic_handler,
    set_execution_guard,
    set_observation_handler,
    set_preview_handler,
    set_text_page_handler,
)
from computer_use.client.images import (
    image_caption,
    image_computer_name,
    image_delivered,
    image_label,
    image_metadata,
    image_output_scope,
    image_point_hints,
    require_image_delivery,
)
from computer_use.client.result_presentation import result_receipt
from computer_use.diagnostics import _register_observation_diagnostic, _register_pipeline_transport
from computer_use.errors import ComputerUseError
from computer_use.identity import Record, WeakIdentityMap
from computer_use.interaction.read.presentation.actions.presentation import ActionPresentation
from computer_use.json import utf8
from computer_use.native.preview import latest_preview_sink
from computer_use.session.detail_pages import CapturedDetailPage
from computer_use.session.events import observation_delivered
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
    computer_name,
    current_operation_budget,
)
from computer_use.session.results import remember_desktop, result_desktop

from .desktop_activity import DesktopPause, build_idle_probe
from .image_delivery import prepare_image, project_document
from .image_presentation import PresentationImages
from .output import ObservationOutput, ObservationPresenter, OutputBuffer
from .preview.targets import PreviewTargets
from .receipts import failure_evidence, failure_text, receipt_evidence
from .receipts import receipt_summary as _receipt_summary
from .window_images import independent_window_images
from .worker_lifecycle import READY_ENV
from .worker_transport import PIPELINE_TAG_ENV, WorkerMessageWriter, consume_protocol, read_message

_runs = ContextVar("computer_use_execution", default=None)
_LOG = logging.getLogger(__name__)


def _desktop_label(desktop):
    return f"[{desktop}] " if desktop is not None else ""


class Runtime:
    def __init__(
        self, send, computer_factory=Computer, *, send_observation=None, send_pipeline=None, agent_account=None
    ):
        self.send, self.computer_factory = send, computer_factory
        self.agent_account = agent_account
        self.send_observation = send_observation
        self.send_pipeline = send_pipeline
        self.executor = SessionExecutor(loop=asyncio.get_running_loop())
        self._shared_pause = None
        if agent_account:
            self.executor.before_operation = self.before_desktop_operation
            if os.environ.get("COMPUTER_USE_PAUSE_SHARED_DESKTOP") == "1":
                self._shared_pause = DesktopPause(build_idle_probe())
        if os.environ.get("COMPUTER_USE_WINDOW_PREVIEW") == "1":
            self.executor.preview_targets = PreviewTargets(self.publish_preview_target)
        self.presenter = ObservationPresenter()
        self.presentation_images = PresentationImages()
        self.command_runs = {}
        self.executions = set()
        self.closed = False
        self._next_captured_observation = 0
        self._captured_observations = deque()
        self._text_page_labels = WeakIdentityMap()
        self._remote_preview_sink = self._remote_preview_owner = None
        require_image_delivery()
        set_execution_guard(self.guard)
        handler = self.diagnostic
        set_diagnostic_handler(handler)
        if send_observation is not None:
            _register_observation_diagnostic(handler, handler)
        if send_pipeline is not None:
            _register_pipeline_transport(handler, self.pipeline_transport)
        set_action_handler(self.action)
        set_text_page_handler(self.text_page)
        set_observation_handler(self.observation)
        if os.environ.get("COMPUTER_USE_REMOTE_PREVIEW") == "1":

            async def preview(event):
                self.send(dict(preview=event))

            sink = latest_preview_sink(preview)

            def scoped_preview(event):
                # The pipe reader retains the opening controller's context even
                # after the model selects another desktop or stops this session.
                producer = current_operation_controller.get()
                desktop = self.desktop_name(producer)
                if producer is not self._remote_preview_owner:
                    return
                if desktop is not None:
                    sink(dict(event, desktop=desktop, name=_desktop_label(desktop) + event.get("name", "")))

            if self.agent_account is not None:
                self._remote_preview_sink = sink
            set_preview_handler(sink if self.agent_account is None else scoped_preview)
        with execution_scope(self.executor):
            self.task_namespace = self.namespace()

    async def before_desktop_operation(self, controller):
        run = _runs.get()
        if run is None:
            return
        desktop = computer_name(controller)
        run["desktops"].add(desktop)
        if desktop != "computer" or self._shared_pause is None:
            return

        waiting = False
        token = id(asyncio.current_task())

        def notify(kind, data):
            nonlocal waiting
            if kind == "desktop_paused":
                waiting = True
            self.diagnostic(dict(kind=kind, waitId=token, **data))

        try:
            advisory = await self._shared_pause.wait(notify, operation="This shared desktop operation")
        finally:
            if waiting:
                self.diagnostic({"kind": "desktop_wait_end", "waitId": token})
        if advisory is not None:
            raise RuntimeError(advisory)

    def desktop_name(self, controller):
        if self.agent_account is None or controller is None:
            return None
        return computer_name(controller)

    def operation_desktop(self):
        return self.desktop_name(current_operation_controller.get())

    def publish_preview_target(self, target, application):
        message = {"previewTarget": target, "applicationPreview": application}
        desktop = self.desktop_name(self.executor.preview_targets.connection)
        if desktop is not None:
            message["desktop"] = desktop
        self.send(message)

    def select_remote_preview(self, controller):
        if self._remote_preview_owner is not controller:
            if self._remote_preview_owner is not None:
                self._remote_preview_sink({"kind": "reset"})
            self._remote_preview_owner = controller

    def guard(self):
        run = _runs.get()
        if run is None or not run["active"] or run["phase"] != "code":
            raise RuntimeError("Tool execution ended. Command dispatch: not sent.")
        if self._remote_preview_sink is not None and (controller := current_operation_controller.get()) is not None:
            self.select_remote_preview(controller)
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
        desktop = self.operation_desktop()
        trace = event.get("traceId")
        if isinstance(trace, str):
            if event["kind"] == "command_start":
                self.command_runs[trace] = (execution_id, desktop)
                if len(self.command_runs) > 1024:
                    self.command_runs.pop(next(iter(self.command_runs)))
            else:
                execution_id, desktop = self.command_runs.get(trace, (None, None))
        elif event["kind"] == "backend_diagnostic":
            execution_id = desktop = None
        if self._shared_pause is not None and desktop == "computer" and event["kind"] == "backend_diagnostic":
            self._shared_pause.record_macos_packet(event.get("value"))
        if desktop is not None:
            event = dict(event, desktop=desktop)
        message = dict(diagnostic=event, **({"executionId": execution_id} if execution_id is not None else {}))
        if observation_json is None:
            self.send(message)
        else:
            self.send_observation(message, observation_json)

    def emit(self, block, merge_text=False, *, progress=None, receipt=None):
        if not self.executor.is_owner:
            self.executor.call(self.emit, block, merge_text, progress=progress, receipt=receipt)
            return
        run = _runs.get()
        if run is None or not run["active"]:
            return
        # Receipt/stdout progress remains available to the supervisor if the
        # worker is interrupted. The final response is assembled from ordered
        # slots so superseded automatic observations need not reach the model.
        run["output"].append(dict(block), merge_text)
        if not run["publishing"]:
            run["outputEntries"].append({"kind": "block", "block": dict(block), "merge": merge_text})
        output = block if progress is None else progress
        message = {"output": output, "mergeText": merge_text, "executionId": run["id"]}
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
        run["output"] = OutputBuffer()
        failure = None
        entries = run["outputEntries"]
        absent = run["observations"].absent_transients(run["observationEntries"]) if complete else {}

        def text_cost(entry):
            if entry["kind"] == "block" and entry["block"]["type"] == "text":
                return len(utf8(entry["block"]["text"])) + int(entry["merge"])
            return 0

        # These blocks already fit while the script ran. Captures inserted
        # during final publication must leave room for subsequent receipts.
        reserved = sum(map(text_cost, entries))
        for entry in entries:
            try:
                if entry["kind"] == "block":
                    reserved -= text_cost(entry)
                    run["output"].append(dict(entry["block"]), entry["merge"])
                elif entry["kind"] == "image":
                    self.emit_image(entry["delivery"])
                else:
                    absent_ref = absent.get(id(entry))
                    if absent_ref is not None:
                        note = (
                            f"Window {absent_ref} was observed earlier and is absent from the latest "
                            "complete application observation."
                        )
                        note = _desktop_label(self.desktop_name(entry["observation"]["source"])) + note
                        if len(utf8(note)) <= run["output"].remaining_text_bytes - reserved:
                            self.emit({"type": "text", "text": note})
                    elif not entry["superseded"]:
                        self.publish_observation(run, entry["observation"], reserved)
            except Exception as error:  # noqa: BLE001 - retain later receipts, then rethrow the rendering failure
                # Rendering an earlier capture must not erase receipts for
                # later inputs which already completed in the script.
                if failure is None:
                    failure = error
        if failure is not None:
            raise failure

    def defer_observation(self, observation):
        state = observation.get("sourceState", observation["state"])
        message = "Tree: deferred (MCP text budget)."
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
            f"\npage = {name}.read_details()\nprint(page)"
            f"\nContinue with {name}.read_details(cursor=page.next) when page.next is set."
        )

    def publish_observation(self, run, observation, reserved):
        gap = observation.get("presentationGap")
        historical = "capturedSource" in observation and (
            getattr(observation["source"], "_sdk_closed", False) is True
            or observation["capturedSource"] != self.presenter.current_source_id(observation["source"])
        )
        text = gap or self.presenter.text(dict(observation, full=True) if historical else observation)
        prefix = _desktop_label(self.desktop_name(observation["source"]))
        historical_note = "Historical observation. References belong to the retired session.\n" if historical else ""
        delivery = observation.get("imageDelivery")
        available = run["output"].remaining_text_bytes - reserved
        caption_bytes = 0
        if delivery is not None:
            # Reserve the standalone caption because a deferred tree no
            # longer supplies the window and coordinate context.
            index = len(run["imageOutputs"]) + 1
            for offset, member in enumerate(delivery.members or (delivery,)):
                label = image_label(member.source, False, member.coordinates)
                caption_bytes += len(utf8(f"{prefix}Image {run['id']}.{index + offset}\n{label}"))
        remaining = available - caption_bytes
        deferred = len(utf8(prefix + historical_note + text)) > remaining
        if deferred:
            text = self.defer_observation(observation)
        text = prefix + historical_note + text
        fits = not deferred or len(utf8(text)) <= remaining
        if fits:
            self.emit({"type": "text", "text": text})
            if not gap and not deferred and not historical:
                self.presenter.delivered(observation)
                run["deliveredObservations"].append(observation.get("sourceState", observation["state"]))
        if delivery is not None and caption_bytes <= available:
            if fits and not deferred:
                run["imageContexts"].set(delivery.source, True)
            self.emit_image(delivery, captured_after_action=observation.get("capturedAfterAction"))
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
        source = current_operation_controller.get()
        desktop = self.desktop_name(source)
        with run["actions"].render_for_output(receipt, desktop=desktop) as (number, text):
            summary = _receipt_summary(receipt)
            if desktop is not None:
                run["receiptDesktops"][id(receipt)] = desktop
                summary["desktop"] = desktop
            run["observations"].action(source, current_operation_budget(), number, receipt["status"] == "dispatched")
            self.emit(
                {"type": "text", "text": _desktop_label(desktop) + text},
                True,
                receipt={"number": number, **summary},
            )

    def text_page(self, source, page):
        if not self.executor.is_owner:
            self.executor.call(self.text_page, source, page)
            return
        run = _runs.get()
        if run is None or not run["active"]:
            return
        self.flush_observations(run)
        ref = source.get("ref")
        label = "Captured text." if ref is None else f"Captured text from element {ref}."
        self._text_page_labels.set(page, _desktop_label(self.operation_desktop()) + label)

    def observation(self, event):
        if not self.executor.is_owner:
            self.executor.call(self.observation, event)
            return
        run = _runs.get()
        if event["kind"] == "invalidate":
            if self._remote_preview_sink is not None and event["source"] is self._remote_preview_owner:
                self.select_remote_preview(None)
            self.presenter.invalidate(event["source"])
            if run is not None and self.agent_account is None:
                run["observations"].discard_pending(event["source"])
                for entry in run["outputEntries"]:
                    if entry["kind"] == "observation" and entry["observation"]["source"] is event["source"]:
                        entry["superseded"] = True
            return
        if run is None or not run["active"]:
            return
        if event["kind"] == "before-write":
            self.flush_observations(run)
            run["observations"].before_write(event["source"], current_operation_budget())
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
            self.emit(dict(type="text", text=_desktop_label(self.operation_desktop()) + message), True)
            return
        observation = dict(event["observation"])
        self.flush_observations(run)
        budget = current_operation_budget()
        run["observations"].attach_write(observation, budget)
        if desktop := self.desktop_name(observation["source"]):
            observation["capturedSource"] = self.presenter.current_source_id(observation["source"])
            if isinstance(observation["state"], LazyObservation):
                remember_desktop(observation["state"], desktop)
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
        if desktop := self.desktop_name(observation["source"]):
            data["desktop"] = desktop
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
            if desktop := self.desktop_name(observation["source"]):
                data["desktop"] = desktop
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
        presented = self.presentation_images.prepared(png)
        if presented is not None:
            # Reprinting this exact public view retains its original source and
            # inverse. It cannot adopt the last image's dimensions or binding.
            run["preparedDeliveries"][id(presented[1])] = presented
            for member in presented[5]:
                run["preparedDeliveries"][id(member[1])] = member
            return presented[1]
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
            members = independent_window_images(png)
            if members:
                delivery = replace(delivery, members=tuple(self.prepared_image(member) for member in members))
            cached = (
                fingerprint,
                delivery,
                base64.b64encode(delivery.png).decode("ascii"),
                image_metadata(png),
                image_output_scope(png),
                tuple(run["preparedDeliveries"][id(member)] for member in delivery.members),
            )
            run["preparedImages"][id(png)] = cached
            # Slots retain their original encoding even if the caller mutates
            # this source object and prepares another delivery before finish.
            run["preparedDeliveries"][id(delivery)] = cached
            if budget is not None:
                budget.checkpoint()
        return cached[1]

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
        if view is not None:
            presented = dict(observation, state=original, document=view.document, sourceState=original)
        elif document is not None and delivery is not None:
            projected = project_document(document, delivery.coordinates, independent_windows=bool(delivery.members))
            screenshot = self.presentation_images.create(run["preparedDeliveries"][id(delivery)])
            if isinstance(original, LazyObservation):
                bind_observation_presentation(original, projected, screenshot)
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
        ordinary = []

        def emit_ordinary():
            if not ordinary:
                return
            text = (" " if sep is None else sep).join(
                value if isinstance(value, str) else pprint.pformat(value, depth=6, sort_dicts=False)
                for value in ordinary
            )
            if end not in (None, "\n"):
                text += end
            self.emit(dict(type="text", text=text), True)
            ordinary.clear()

        for value in values:
            if isinstance(value, ComputerUseError):
                desktop = getattr(value, "desktop", None) if self.agent_account is not None else None
                ordinary.append(_desktop_label(desktop) + failure_text(value))
                continue
            label = self._text_page_labels.get(value)
            if label is not None or isinstance(value, CapturedDetailPage):
                self.flush_observations(run)
                text = value.text or "Empty text."
                if label is not None:
                    text = f"{label}\n{text}"
                elif self.agent_account is not None:
                    text = _desktop_label(result_desktop(value)) + text
                if value.next is not None:
                    text += f"\nNext cursor: {value.next!r}"
                ordinary.append(text)
                continue
            receipt = result_receipt(value)
            if receipt is not None:
                summary = run["actions"].for_print(receipt, standalone=len(values) == 1)
                if summary is not None:
                    desktop = result_desktop(value) if self.agent_account is not None else None
                    ordinary.append(_desktop_label(desktop) + summary)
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
                desktop = result_desktop(captured) if self.agent_account is not None else None
                text = _desktop_label(desktop) + "Retained observation: previously delivered or superseded."
                self.emit({"type": "text", "text": text}, True)
        if not values:
            self.emit(dict(type="text", text="" if end in (None, "\n") else end), True)
        emit_ordinary()

    def print_image(self, png):
        if not self.executor.is_owner:
            self.executor.call(self.print_image, png)
            return
        if not isinstance(png, (bytes, bytearray, memoryview)):
            raise TypeError("print_image() expects PNG bytes, such as state.screenshot.")
        run = _runs.get()
        delivery = self.prepared_image(png)
        if run is not None and run["active"] and not run["publishing"]:
            # Put the observation/caption before its explicit image, including
            # related popup views captured before this parent-window read.
            self.flush_observations(run, explicit=True)
            run["outputEntries"].append({"kind": "image", "delivery": delivery})
            return
        self.emit_image(delivery)

    def emit_image(self, delivery, *, captured_after_action=None):
        if delivery.members:
            for member in delivery.members:
                self.emit_image(member, captured_after_action=captured_after_action)
            return
        run = _runs.get()
        if run is not None and captured_after_action is None and any(
            previous is delivery for previous in run["images"]
        ):
            # An explicit print of the same delivered capture retains its original action label.
            return
        png = delivery.source
        prepared = run["preparedDeliveries"][id(delivery)] if run is not None else None
        source_matches = prepared is None or prepared[0] == hashlib.sha256(png).digest()
        scope = image_output_scope(png) if source_matches else None
        caption_source = png if source_matches else delivery.png
        desktop = image_computer_name(caption_source) if self.agent_account is not None else None
        source_key = scope if scope is not None else ("source", id(png))
        # Identical pixels captured after different writes are separate evidence.
        output_key = (desktop, source_key, captured_after_action, hashlib.sha256(delivery.png).digest())
        context_shown = run is not None and run["imageContexts"].has(png)
        # Mutated bytes cannot borrow their replacement's provenance or map.
        # The immutable encoded output still depicts the originally printed image.
        prefix = _desktop_label(desktop)
        caption = image_caption(caption_source, context_shown, delivery.coordinates)
        label = caption if context_shown else image_caption(caption_source, True, delivery.coordinates)
        if run is not None and run["active"] and output_key in run["imageOutputs"]:
            # Prefer a later identical bitmap that carries richer OCR evidence so
            # auto's escalate capture is not lost to pixel-only deduplication.
            existing = run["imageOutputs"][output_key]
            if self._caption_has_visual_refs(caption) and not self._caption_has_visual_refs(existing["caption"]):
                existing["caption"] = caption
                existing["label"] = label
                identifier = existing["metadata"]["imageId"]
                existing["text"].update({"type": "text", "text": f"{prefix}Image {identifier}\n{caption.render()}"})
                existing["metadata"]["caption"] = prefix + label.render()
            if self.record_image(run, delivery, coalesced=True):
                existing["deliveries"].append(delivery)
            return
        data = prepared[2] if prepared is not None else base64.b64encode(delivery.png).decode("ascii")
        identifier = f"{run['id']}.{len(run['imageOutputs']) + 1}" if run is not None else "standalone"
        text = {"type": "text", "text": f"{prefix}Image {identifier}\n{caption.render()}"}
        metadata = {"imageId": identifier, "caption": prefix + label.render()}
        if desktop is not None:
            metadata["desktop"] = desktop
        if scope is not None:
            # Only native, coordinate-bound captures can replace earlier images.
            # A desktop capture's coordinate scope holds a weak reference.
            metadata["observationScope"] = (
                "desktop" if scope[0] == "desktop" else hashlib.sha256(utf8(repr(scope))).hexdigest()
            )
            if desktop is not None:
                metadata["observationScope"] = f"{desktop}/{metadata['observationScope']}"
        if captured_after_action is not None:
            metadata["capturedAfterAction"] = captured_after_action
        block = {"type": "image", "mimeType": "image/png", "data": data, "_meta": {"computer-use": metadata}}
        if run is None or not run["active"]:
            return
        # An interrupted worker can return the images already streamed, but
        # only the completed response can say which coordinate maps survived.
        passive_text = dict(text, text=f"{prefix}Image {identifier}\n{caption.render(set())}")
        self.emit(text, progress=passive_text)
        text_block = run["output"].content[-1]
        try:
            passive = dict(metadata, caption=prefix + label.render(set()))
            self.emit(block, progress=dict(block, _meta={"computer-use": passive}))
        except Exception:
            text_block.update(passive_text)
            raise
        run["imageOutputs"][output_key] = {
            "caption": caption,
            "label": label,
            "text": text_block,
            "metadata": metadata,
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

    @staticmethod
    def reconcile_image_hints(run, acknowledged, pending_point=None):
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
            prefix = _desktop_label(metadata.get("desktop"))
            image["text"]["text"] = f"{prefix}Image {metadata['imageId']}\n{caption.render(eligible)}{note}"
            metadata["caption"] = prefix + label.render(eligible) + note
        if pending_image is None:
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
        if run["pending"]:
            if error is None:
                error: BaseException | None = RuntimeError(
                    ("Computer operations outlived their script. Pending operations have finished.")
                )
            await asyncio.gather(*list(run["pending"]), return_exceptions=True)
        try:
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
                image_delivered(delivery.source, delivery.coordinates)
                acknowledged.add(id(delivery))
        for state in run["deliveredObservations"]:
            observation_delivered(state)
        # Host-only failure metadata retains exact pending pixels for delivery feedback.
        # pylint: disable-next=protected-access
        pending_point = error._pending_point_image if isinstance(error, ComputerUseError) else None
        point_hint = self.reconcile_image_hints(run, acknowledged, pending_point)
        run["active"] = False
        run["phase"] = "finished"
        receipts = []
        for item in run["actions"].receipts():
            evidence = receipt_evidence(item)
            if desktop := run["receiptDesktops"].get(id(item)):
                evidence["desktop"] = desktop
            receipts.append(evidence)
        result = dict(content=run["output"].content.copy(), _meta={"computer-use": {"receipts": receipts}})
        if run["desktops"]:
            result["_meta"]["computer-use"]["desktops"] = sorted(run["desktops"])
        message = None
        if isinstance(error, _ExecutionCancelled):
            # The supervising host supplies the user-facing stop notice.
            result["isError"] = True
        elif error is not None:
            desktop = getattr(error, "desktop", None) if self.agent_account is not None else None
            if isinstance(error, ComputerUseError):
                evidence = failure_evidence(error)
                if desktop is not None:
                    evidence["desktop"] = desktop
                result["_meta"]["computer-use"]["failure"] = evidence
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
            if not run.get("evaluationStarted"):
                hints += "\nCode execution: not started."
            prefix = _desktop_label(desktop)
            limit = 4096 - len(hints) - len(prefix)
            if isinstance(error, ComputerUseError):
                message = failure_text(error, limit=limit)
            else:
                reason = str(error)
                if isinstance(error, StopIteration) and not reason:
                    reason = "no next item."
                message = (type(error).__name__ + ": " + reason)[:limit]
            result["content"].append({"type": "text", "text": prefix + message + hints})
            result["isError"] = True
        elif not result["content"]:
            result["content"].append(
                dict(
                    type="text",
                    text=("Completed (no output)."),
                )
            )
        completed = self.executor.take_activity_reports()
        if completed:
            result["completedActivity"] = completed
        scope = application_activity_scope.get()
        if scope:
            result["activityRetained"] = self.executor.has_activity_scope(scope)
        self.send(result)
        return result

    def namespace(self):
        namespace = dict(
            __name__="__computer_use__",
            __builtins__=builtins,
            computer=self.computer_factory(),
            print=self.print,
            print_image=self.print_image,
        )
        if self.agent_account is not None:
            from computer_use import AgentComputer

            namespace["agent_computer"] = AgentComputer(self.agent_account)
        return namespace

    def evaluate(self, compiled, run):
        """Run ordinary synchronous Python away from the event-loop owner.

        The trace only interrupts model-code frames; SDK/backend finally blocks
        retain their own cancellation and cleanup responsibilities. The parent
        worker supervisor still owns termination of uninterruptible native code.
        """
        cancellation = run["cancellation"]

        def trace(frame, event, argument):
            if frame.f_code.co_filename != "computer-use-agent.py":
                return None
            if cancellation.cancelled.is_set():
                raise _ExecutionCancelled("Tool execution cancelled; no further statements were run.")
            return trace

        previous = sys.gettrace()
        with execution_scope(self.executor, cancellation), lookup_continuation_scope():
            sys.settrace(trace)
            try:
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
            outputEntries=[],
            observationEntries=[],
            publishing=False,
            observations=ObservationOutput(self.presenter),
            images=[],
            imageOutputs={},
            pending=set(),
            observationLogs=deque(),
            actions=ActionPresentation(),
            receiptDesktops={},
            desktops=set(),
            imageContexts=WeakIdentityMap(),
            preparedImages={},
            preparedDeliveries={},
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
            self.presentation_images.clear()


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
    parser.add_argument("--agent-account")
    args = parser.parse_args(argv)
    from .worker_transport import worker_connection

    protocol = consume_protocol()
    ready_requested = os.environ.pop(READY_ENV, None) == "1"
    canonical_pipeline = os.environ.pop(PIPELINE_TAG_ENV, None) == "1"
    reader, writer = await worker_connection()

    messages = WorkerMessageWriter(writer, protocol=protocol, canonical_pipeline=canonical_pipeline)
    if not args.allow_global_input:
        disable_global_input_for_process()
    runtime = Runtime(
        messages.send,
        send_observation=messages.send_observation,
        send_pipeline=messages.send_pipeline if canonical_pipeline else None,
        agent_account=args.agent_account,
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
            if "previewOutput" in message:
                if runtime.executor.preview_targets is not None:
                    try:
                        runtime.executor.preview_targets.configure(message["previewOutput"])
                    except Exception:  # noqa: BLE001 - the preview producer cannot cancel the active script
                        _LOG.debug("Window preview producer configuration failed.", exc_info=True)
                continue
            if "cancelExecutionId" in message:
                if current is not None and not current.done() and message["cancelExecutionId"] == execution_id:
                    cancellation.cancel()
                continue
            if current is not None and not current.done():
                raise RuntimeError("Worker received concurrent executions")
            execution_id = message["executionId"]
            cancellation = ExecutionCancellation()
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
