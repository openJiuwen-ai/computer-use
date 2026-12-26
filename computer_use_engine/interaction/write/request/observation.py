# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One bounded read suffix; its outcome never replaces the write receipt."""

from __future__ import annotations

import asyncio
import weakref
from dataclasses import replace
from functools import partial
from typing import TYPE_CHECKING

from computer_use.errors import ComputerUseError
from computer_use.identity import FrozenRecord
from computer_use.interaction.agent.observations import current_observations
from computer_use.interaction.query.instances.scope import require_identity
from computer_use.interaction.read.acquisition.view_facts import captured_metadata
from computer_use.interaction.read.views.changes import InputResponse, PostwriteChanges
from computer_use.interaction.read.views.close_transition import captured_close_document
from computer_use.interaction.read.views.related import RelatedRead, original_lifecycle
from computer_use.interaction.requests import ExecuteAction
from computer_use.interaction.write.request.foreground_return import complete_return, watch_foreground_return
from computer_use.interaction.write.request.local_edit import local_edit
from computer_use.interaction.write.request.menu_observation import observed_menu_window
from computer_use.interaction.write.request.model import ObservedAction
from computer_use.native.contracts import Binding
from computer_use.native.foreground_return import current_return, foreground_return_scope
from computer_use.native.queries import write_result_observation
from computer_use.native.scopes import FixedWindowInvalidated, FixedWindowUnconfirmed, window_binding
from computer_use.pipeline import Contract, Effect
from computer_use.pipeline.core import Node
from computer_use.session.events import action_completed, input_dispatched
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.observation_data import observation_data
from computer_use.session.operations import current_operation_budget, env_milliseconds
from computer_use.session.surface_content import content_host

# Bound the read suffix; a slow host may need longer than the 5s default.
POSTWRITE_OBSERVATION_MS = env_milliseconds("COMPUTER_USE_POSTWRITE_OBSERVATION_MS", 5000)
WRITE_WITH_OBSERVATION_MS = 30000
TARGET_OBSERVATION_ERRORS = frozenset({"stale_target", "observation_incomplete", "blocked_by_modal"})

if TYPE_CHECKING:
    from computer_use.interaction.controller import SessionController
    from computer_use.pipeline.core import Control, Step
    from computer_use.protocol.records import Record


def selection_target(request, before_tree, before_target) -> Binding | None:
    """Choose a proved selectable source to check after a click or copy chord."""
    target, intent = request.target, request.intent
    if before_tree is None or before_target is None or not isinstance(target, Binding):
        return None
    if (
        window_binding(before_target) != window_binding(target)
        or captured_metadata(before_tree).session != target.session
    ):
        return None
    click = intent.kind == "click" and intent.parameters == {"button": "left", "count": 1} and target.node is not None
    copy = intent.kind == "key" and intent.parameters.get("key") == "super+c" and before_tree.scope_kind is None
    node = (
        before_tree.capture.selected_click_target(target.node) if click
        else before_tree.capture.selected_copy_target() if copy else None
    )
    return replace(target, node=node) if node is not None else None


def result_view(platform, intent, *, strict_window=False, target=None):
    if platform == "windows" and intent.kind != "closeWindow":
        # A coordinate click has no element tree to confirm. Every other
        # Windows write can be checked from the accessibility tree, so the
        # post-write read stays on the tree and leaves the screenshot out.
        pointer = intent.kind == "click" and getattr(target, "node", None) is None
        if pointer:
            return "image"
        return "tree"
    return "tree"


class WriteWithObservation(Node[ExecuteAction, ObservedAction]):
    """Compose the existing write and read branches around the same original owner.

    The write completes before this optional read. When its native mechanism
    retains foreground restitution, the same public call settles that cleanup.
    Reading uses ordinary binding and image delivery services with no activation.
    There is no replay branch. Related windows are observed through the owning
    App, while the receipt and lifecycle remain bound to the original target.
    """

    def __init__(self, controller: SessionController, body: Step[ExecuteAction, Record]) -> None:
        self.controller, self.body = controller, body
        self.children = (body,)
        super().__init__(
            "WriteWithObservation",
            Contract(ExecuteAction, ObservedAction, body.contract.effects | {Effect.QUERY, Effect.RESOURCE}),
        )

    async def _arun(self, request: ExecuteAction, control: Control) -> ObservedAction:
        # A new read claim must not grant a new deadline after a failed write.
        # limit() also covers element scope refresh before native admission.
        with self.controller.port.calls.limit(WRITE_WITH_OBSERVATION_MS):
            port = self.controller.port
            # The macOS driver only lends its foreground return to a click.
            # Windows can retain desktop evidence for other addressed writes.
            deferred = (
                getattr(port, "platform", None) == "windows"
                and "nativePostwriteForegroundReturn" in getattr(port, "capabilities", ())
            )
            if request.intent.global_input or (not deferred and request.intent.kind != "click"):
                return await self.run_observed(request, control)
            with foreground_return_scope(port) as owner:
                outcome = None
                primary = None
                try:
                    outcome = await self.run_observed(request, control)
                    return outcome
                except BaseException as error:
                    primary = error
                    raise
                finally:
                    # Retain the original contract even if the read retired the session.
                    await complete_return(owner, outcome, primary)

    async def run_observed(self, request: ExecuteAction, control: Control) -> ObservedAction:
        observations = current_observations(self.controller)
        session_identity = self.controller.transport.session_identity
        instance = getattr(request.owner, "_instance", None)
        prior = getattr(instance, "directory", None)
        fixed = getattr(request.owner, "_window_identity", None)
        context_root = WindowIdentity(fixed.root_window, fixed.surface, fixed.instance) if fixed is not None else None
        window_family_only = request.intent.kind == "closeWindow"
        windows_visual = (
            prior is not None and prior["platform"] == "windows" and not window_family_only
            and request.intent.kind != "action" and not getattr(request.owner, "_strict_window", False)
        )
        identity = WindowIdentity(request.target.root_window, request.target.surface, request.target.instance)
        owned_visual_recovery = windows_visual and context_root == identity
        recover_parent = context_root is None or window_family_only or owned_visual_recovery
        if recover_parent and prior is not None:
            # A closing child can disappear while its confirmed parent remains.
            # Preserve that exact parent, including for a fixed close request.
            identity = WindowIdentity(request.target.root_window, request.target.surface, request.target.instance)
            original = next((item for item in prior["surfaces"] if WindowIdentity.of(item) == identity), None)
            parent = None
            if original is not None:
                parent_key = (
                    content_host(original) or (original["parent"] if original["parentState"] == "known" else None)
                )
                parent = next((item for item in prior["surfaces"] if item["window"] == parent_key), None)
            if parent is not None:
                context_root = WindowIdentity.of(parent)
            elif not owned_visual_recovery:
                context_root = None
        source_owner = getattr(instance, "owners", {}).get(getattr(request.target, "root_window", None))
        source = self.controller.state(source_owner) if source_owner is not None else None
        before_tree = source.query_snapshot if source is not None else None
        before_target = source.query_target if source is not None else None
        visual_target = None
        directed_mac = prior is not None and prior["platform"] == "macos" and not request.intent.global_input
        window_input = directed_mac and isinstance(request.target, Binding) and request.target.node is None
        use_image = window_input and (request.intent.kind == "key" or request.target.capture is not None)
        if use_image and prior["session"] == request.target.session:
            # Remember the delivered scope, never the old pixels. Hidden
            # sampling and a peer's image cannot opt this window into capture.
            image = getattr(instance, "window_images", {}).get(identity)
            if (
                image is not None and not image.expired
                and image.delivered == self.controller.adapters.image_delivery_epoch()
            ):
                visual_target = identity
        related = (
            RelatedRead(
                request.target,
                tuple(WindowIdentity.of(item) for item in prior["surfaces"]),
                weakref.ref(request.owner) if fixed is not None else None,
                context_root,
                changes=(
                    PostwriteChanges(None, before_tree)
                    if before_tree is not None else None
                ),
                window_family_application=prior["application"] if window_family_only else None,
                visual_target=visual_target,
                result_view=result_view(prior["platform"], request.intent, target=request.target),
            )
            if prior is not None
            else None
        )
        if observations is not None:
            related = await observations.prepare_write(request, related)
        menu_origin = None
        target = request.target
        observe_menu = related is not None and request.intent.kind == "openMenu"
        window_menu = isinstance(target, Binding) and target.root_window is not None
        if observe_menu and window_menu and prior["session"] == target.session:
            origin = WindowIdentity(target.root_window, target.surface, target.instance)
            application = prior["application"]

            def remember_pre_input_directory(directory):
                nonlocal related, menu_origin
                if (directory["session"], directory["application"]) != (target.session, application):
                    return
                known = tuple(WindowIdentity.of(item) for item in directory["surfaces"])
                if origin in known:
                    related = replace(related, known_windows=tuple(dict.fromkeys((*related.known_windows, *known))))
                    menu_origin = origin

            request = replace(request, on_pre_input_directory=remember_pre_input_directory)
        try:
            receipt = await self.body.arun(request, control)
        except ComputerUseError as error:
            close_unavailable = request.intent.kind == "closeWindow" and error.code == "input_unavailable"
            refresh_needed = error.code in TARGET_OBSERVATION_ERRORS or close_unavailable
            # Internal failure metadata requests observation without changing the public error.
            # pylint: disable-next=protected-access
            if error.effect not in ("partial", "possible") and not refresh_needed and error._observation_reason is None:
                raise
            # This is still the original exception, not a fabricated successful
            # receipt. Preparation/dispatch evidence and its original cause stay
            # authoritative while the shared read suffix may add current facts.
            # Internal dispatch evidence preserves the invoked menu target for failure observation.
            # pylint: disable-next=protected-access
            if menu_origin is not None and error._invoked_menu_target == request.target:
                related = replace(related, menu_origin=menu_origin)
            outcome = None
            if observations is not None:
                if error.effect in ("partial", "possible"):
                    observations.supersede()
                elif refresh_needed and error.effect == "none":
                    # prepare_write already separated different windows. A
                    # non-dispatch leaves the prior input as the last write.
                    outcome = await observations.publish()
            outcome = outcome or await self.observe(
                request,
                ObservedAction(None),
                f"Action effect remains {error.effect}: {error.detail}",
                session_identity,
                related,
            )
            for field in ("observation", "observation_status", "observation_error", "window_lifecycle", "choices"):
                setattr(error, field, getattr(outcome, field))
            # Internal dispatch evidence preserves the invoked menu target for failure observation.
            # pylint: disable-next=protected-access
            invoked_menu = request.intent.kind == "openMenu" and error._invoked_menu_target == request.target
            has_observation = instance is not None and outcome.observation is not None
            if invoked_menu and has_observation and self.session_usable(request, session_identity):
                error.observed_menu_window = observed_menu_window(
                    request.target, before_target, before_tree, outcome.observation, instance.windows,
                )
            if outcome.observation_error is not None:
                from computer_use.session.events import action_observation_completed

                action_observation_completed(error)
            raise
        if menu_origin is not None and windows_visual and receipt["status"] in ("dispatched", "verified"):
            # Inline menus can appear inside the original UIA tree with
            # no new directory entry. Retain its pixels and collect that
            # exact root, independently of any newly owned popup.
            related = replace(related, menu_origin=menu_origin)
        observation_intent = receipt.pop("observationIntent", None)
        observation_target = receipt.pop("observationTarget", None)
        dispatched_family_action = related is not None and window_family_only and (receipt["status"] == "dispatched")
        closing_window = dispatched_family_action and observation_intent == "closeWindow"
        if closing_window and isinstance(observation_target, Binding) and (
            window_binding(observation_target) == window_binding(request.target)
        ):
            document_observed = (
                before_target is not None and window_binding(before_target) == window_binding(request.target)
                and captured_close_document(before_tree, before_target)
            )
            related = replace(related, close_dispatched=True, close_document_observed=document_observed)
        baseline = receipt.pop("appChangeBaseline", None)
        input_baseline = receipt.pop("appChangeInputBaseline", None)
        observe_layout = receipt.pop("observeWindowLayout", False)
        paste_started = receipt.pop("pasteStarted", None)
        if not request.observe:
            return ObservedAction(receipt, observation_status="not_requested")
        if related is not None and baseline is not None and receipt["status"] == "dispatched":
            related = replace(related, changes=PostwriteChanges(
                input_baseline or baseline, before_tree, recover_window_layout=(
                    prior["platform"] == "macos" and request.intent.kind == "click" and not request.intent.global_input
                    and input_baseline is not None and isinstance(target, Binding) and before_target is not None
                    and window_binding(before_target) == window_binding(target)
                    and observe_layout
                ),
            ))
        if related is not None and prior["platform"] == "macos" and not request.intent.global_input:
            paste_sent = observe_layout and request.intent.kind == "paste" and input_dispatched(receipt)
            if paste_sent and "nativeResponseCatalogueV1" in self.controller.port.capabilities:
                # An editor can consume the temporary text before it opens a sheet.
                # Keep the response with the final read, so intermediate writes
                # neither wait here nor acquire a second observation.
                attempts = (receipt.get("impact") or {}).get("attempts", ())
                actual = attempts[-1].get("actual") if attempts else None
                related = replace(related, changes=PostwriteChanges(
                    input_baseline or baseline, before_tree, response_watched=True,
                    response=InputResponse.after_edit(
                        paste_started, ownership_lost=(actual or {}).get("clipboard_restoration") == "ownershipLost",
                    ),
                ))
            related = replace(
                related,
                selection_target=selection_target(request, before_tree, before_target),
                seek_editor=request.intent.kind == "key" and request.intent.parameters.get("key") == "Return",
            )
        outcome = ObservedAction(receipt)
        progress = f"Action already {receipt['status']}: {receipt['detail']}"
        owner = current_return.get()
        can_defer = observations is not None and current_observations(self.controller) is observations
        directed = can_defer and related is not None and not request.intent.global_input
        defer_window = directed and not related.window_family_only
        if defer_window and isinstance(target, Binding) and target.root_window is not None:
            if owner is not None and owner.operation is not None:
                if owner.separate_cleanup and (owner.receipt is not receipt or not input_dispatched(receipt)):
                    return await self.observe(request, outcome, progress, session_identity, related)
                watched = await watch_foreground_return(self.controller, request.owner, related)
                if watched is None:
                    return await self.observe(request, outcome, progress, session_identity, related)
                related = watched
            edit = local_edit(request, related, receipt) if observations.pending is None else None
            observe = partial(self.observe, request, outcome, progress, session_identity, related, edit=edit)
            pending = observations.defer(request, session_identity, receipt, related, observe, edit=edit)
            has_owner = owner is not None and owner.operation is not None
            has_changes = has_owner and related.changes is not None
            if has_changes and related.changes.response is not None and owner.receipt is receipt:
                # Only a fully released input reaches this handoff. Transfer
                # restitution once, retaining the original record for impact.
                owner.deadline = self.controller.port.calls.retained_deadline()
                observations.protect(pending, partial(complete_return, replace(owner), published=True))
                owner.operation = None
                action_completed(receipt)
            return replace(outcome, observation_status="not_requested", pending=pending)
        return await self.observe(request, outcome, progress, session_identity, related)

    async def observe(
        self,
        request: ExecuteAction,
        outcome: ObservedAction,
        progress: str,
        session_identity: tuple[int, str] | None,
        related: RelatedRead | None = None,
        *, observed=None, edit=None,
    ) -> ObservedAction:
        """Publish a bounded related read for a completed or uncertain write.

        This suffix reports the captured post-input facts. Unchanged content
        does not authorize a fixed wait, another full read or input replay.
        """
        owner = request.owner
        # Internal non-UI owners and unobserved launch results have no acquired
        # application scope. The suffix never launches an application.
        instance = getattr(owner, "_instance", None)
        if instance is None or (
            getattr(instance, "directory", None) is None and getattr(instance, "anchor", None) is None
        ):
            return replace(outcome, observation_status="not_requested")
        strict_window = getattr(owner, "_strict_window", False)
        related_owner = owner if strict_window else getattr(owner, "_app", owner)
        view = result_view(
            getattr(self.controller.port, "platform", None),
            request.intent,
            strict_window=strict_window,
            target=request.target,
        )
        if not self.session_usable(request, session_identity):
            return replace(
                outcome,
                observation_error=FrozenRecord(
                    dict(
                        code="session_unavailable",
                        detail="The original native session is retired or changed; no follow-up read was started.",
                        session_usable=False,
                    )
                ),
            )
        try:
            if isinstance(observed, Exception):
                raise observed
            if observed is None:
                with (
                    self.controller.transport.retain_session(session_identity),
                    self.controller.port.calls.limit(POSTWRITE_OBSERVATION_MS),
                    write_result_observation(),
                ):
                    options = {"related": related} if related is not None and not strict_window else {}
                    try:
                        if edit is not None:
                            observed = await edit.observe(self.controller, request, session_identity)
                        if observed is None:
                            observed = await self.controller.interfaces.read(
                                related_owner, view, False, None, **options
                            )
                    except ComputerUseError as error:
                        if not self.close_confirmation_pending(request, outcome, error, session_identity):
                            raise
                        budget = current_operation_budget()
                        if budget is not None:
                            budget.checkpoint()
                        # A Windows close can remove the window from discovery
                        # before its retained native lifetime is proved ended.
                        # Recheck the exact binding in the same budget.
                        observed = await self.controller.interfaces.read(owner, view, False, None)
            metadata = observation_data(observed) or {}
            is_partial = metadata.get("partial", False)
            directory = metadata.get("directory")
            lifecycle = original_lifecycle(
                request.target, directory, related.original_window if related is not None else None
            )
            choices = self.window_choices(related_owner, directory)
            refresh_gap = next((gap for gap in metadata.get("gaps", ()) if gap.component == "refresh"), None)
            gaps = metadata.get("gaps", ())
            directory_only = (
                related is not None and related.window_family_only and directory is not None
                and directory["application"] == related.window_family_application
                and directory["session"] == request.target.session
                and not related.content_members(directory)
            )
            if not metadata.get("content_available", True) and not directory_only:
                return replace(
                    outcome,
                    observation=observed,
                    window_lifecycle=lifecycle,
                    choices=choices,
                    observation_error=FrozenRecord(
                        {
                            "code": gaps[0].code if gaps else "observation_incomplete",
                            "detail": "; ".join(gap.detail for gap in gaps)
                            or "The requested observation content is unavailable; only scope metadata was captured.",
                            "session_usable": self.session_usable(request, session_identity),
                        }
                    ),
                )
            return replace(
                outcome,
                observation=observed,
                observation_status="partial" if is_partial else "available",
                observation_error=(
                    FrozenRecord(
                        {
                            "code": refresh_gap.code,
                            "detail": refresh_gap.detail,
                            "session_usable": self.session_usable(request, session_identity),
                        }
                    )
                    if refresh_gap is not None
                    else None
                ),
                window_lifecycle=lifecycle,
                choices=choices,
            )
        except asyncio.CancelledError as error:
            error.add_note(progress)
            raise
        except Exception as error:  # noqa: BLE001 - preserve the already-published input on every read failure
            closed = isinstance(error, FixedWindowInvalidated)
            code = (
                "window_closed"
                if closed
                else error.code
                if isinstance(error, ComputerUseError)
                else "observation_timeout"
                if isinstance(error, TimeoutError)
                else "observation_failed"
            )
            detail = error.detail if isinstance(error, ComputerUseError) else str(error) or type(error).__name__
            choices = ()
            directory = getattr(error, "directory", None)
            if isinstance(error, (FixedWindowInvalidated, FixedWindowUnconfirmed)) and directory is not None:
                # Publish choices from the exact failed read's current catalogue;
                # no extra query, stale catalogue substitution, or rebind.
                try:
                    choices = self.window_choices(related_owner, directory)
                except Exception as choice_error:  # noqa: BLE001 - publishing choices is also an optional read result
                    # A presentation failure cannot erase native lifecycle evidence.
                    detail += f" Current choices could not be published: {choice_error}"
            return replace(
                outcome,
                observation_error=FrozenRecord(
                    dict(
                        code=code,
                        detail=detail,
                        session_usable=self.session_usable(request, session_identity),
                    )
                ),
                window_lifecycle=(
                    "closed"
                    if closed and window_binding(error.binding) == window_binding(request.target)
                    else original_lifecycle(
                        request.target, directory, related.original_window if related is not None else None
                    )
                ),
                choices=choices,
            )

    def close_confirmation_pending(self, request, outcome, error, session_identity):
        owner = request.owner
        fixed = getattr(owner, "_window_identity", None)
        if request.intent.kind != "closeWindow" or getattr(self.controller.port, "platform", None) != "windows":
            return False
        if outcome.receipt is None or outcome.receipt["status"] != "dispatched":
            return False
        if fixed is None or window_binding(fixed) != window_binding(request.target):
            return False
        if not self.session_usable(request, session_identity):
            return False
        if isinstance(error, FixedWindowUnconfirmed):
            if window_binding(error.binding) != window_binding(fixed):
                return False
        elif (error.code, error.effect, error.target) != ("stale_target", "none", "request"):
            # The Windows directory can report request-scoped staleness
            # before it has positive lifetime evidence for any window.
            return False
        try:
            require_identity(owner, WindowIdentity(fixed.root_window, fixed.surface, fixed.instance))
        except ComputerUseError:
            return False
        return True

    def window_choices(self, owner, directory):
        if directory is None or owner is None or getattr(owner, "_strict_window", False):
            return ()
        # UIHandle exposes the separate instance catalogue to internal pipelines.
        # pylint: disable-next=protected-access
        name = self.controller.state(owner).name or str(owner._instance.selector)
        return tuple(self.controller.interfaces.windows.choices(directory, name))

    def session_usable(self, request: ExecuteAction, session_identity: tuple[int, str] | None) -> bool:
        return (
            not self.controller.port.calls.retired
            and session_identity is not None
            and session_identity == self.controller.transport.session_identity
            and request.target.session == self.controller.transport.session
        )

    def _run(self, request: ExecuteAction, control: Control) -> ObservedAction:
        raise TypeError("Writes and related observations require arun()")
