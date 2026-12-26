# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Explicit v6 subtree reads, with fixed targets and opaque relation cursors."""

from __future__ import annotations

import re
from time import monotonic
from typing import TYPE_CHECKING

from computer_use.diagnostics import local_failure
from computer_use.interaction.agent.observations import current_observations
from computer_use.interaction.read.accessibility.preparation import PrepareSnapshotPipeline, SnapshotRenderRequest
from computer_use.interaction.read.acquisition.change_events import element_baseline
from computer_use.interaction.read.acquisition.components.support import require_observation_session
from computer_use.interaction.read.presentation.content import template, tree_heading
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.views import freshness
from computer_use.interaction.read.views.publication import publish, tree_document
from computer_use.session.events import explicit_observation_completed
from computer_use.session.interfaces import LookupContext, SurfaceOwner
from computer_use.session.operations import current_operation_budget
from computer_use.session.state import AppState

if TYPE_CHECKING:
    from collections.abc import Callable

    from computer_use.interaction.controller import SessionController
    from computer_use.interaction.read.accessibility.snapshot import ReadSnapshot
    from computer_use.interaction.records import ElementSnapshot, UIHandle
    from computer_use.types import Observation


SUBTREE_MAX_DEPTH = 12


class AgentElementReadPipeline:
    """Collect and publish explicit subtrees for public element reads.

    Validate the retained binding and resolve its requested page, then read, number, and retain
    the native snapshot. Expose that fresh snapshot to internal callers or publish its complete
    subtree presentation for the public read.

    Attributes:
        controller: Session services for handle validation, native facts, numbering, and publication.
    """

    def __init__(self, controller: SessionController) -> None:
        self.controller = controller
        self.preparation = PrepareSnapshotPipeline()

    async def collect(
        self, ui: UIHandle, snapshot: ElementSnapshot, cursor: str | None = None, *,
        max_nodes: int = 1000, text_page: bool = False,
    ) -> tuple[ReadSnapshot, ElementSnapshot]:
        """Collect one requested capture and retain its bindings and continuation."""
        self.controller.interfaces.validate_snapshot(ui, snapshot)
        snapshot = snapshot.copy()
        tree, selected = await self._sample(ui, snapshot, cursor, max_nodes=max_nodes, text_page=text_page)
        return tree, self._retain(ui, snapshot, tree, selected)

    async def _sample(
        self,
        ui: UIHandle,
        snapshot: ElementSnapshot,
        cursor: str | None = None,
        *,
        max_nodes: int = 1000,
        text_page: bool = False,
        timeout_ms: int | None = None,
    ) -> tuple[ReadSnapshot, str]:
        """Read and number this exact object without publishing intermediate samples.

        Args:
            ui: App or request scope whose instance and observation bounds constrain the
                operation.
            snapshot: Facts captured for this observation; display edits do not mutate native
                evidence.
            cursor: Opaque continuation token from the same source observation, or None
                initially.
            max_nodes: Maximum number of native objects this collection may read.
            text_page: Retain the binding and its captured text without publishing a subtree.
            timeout_ms: Remaining time for this one sample.
        """
        controller = self.controller
        target = snapshot["binding"]
        if cursor is not None:
            if not re.fullmatch(r"p[1-9][0-9]*", cursor):
                raise local_failure("this cursor is not a tree continuation")
            page = controller.pages.resolve(cursor, target)
            if "nativeRelationPages" in controller.transport.capabilities:
                options: Record = {"relation_page": page}
            else:
                if page["property"] not in ("AXChildren", "Children", "children"):
                    raise local_failure(
                        "this provider cannot page that native relation",
                        "unsupported_operation",
                    )
                options: Record = {"children_page": {key: page[key] for key in ("cursor", "limit")}}
        else:
            options: Record = (
                {"children_page": {"cursor": None, "limit": min(128, max_nodes - 1)}}
                if max_nodes > 1 and "nativeNodePages" in controller.transport.capabilities
                else {}
            )
        if text_page:
            options["text_page"] = True
        if getattr(ui, "_strict_window", False):
            options["strict_window"] = True
        # A covered renderer can commit a change while continuing to report its
        # old accessibility tree. Prepare only a fresh explicit window-element
        # read. Paging follows the already selected source and cursor.
        window_read = cursor is None and snapshot.get("scope_kind") == "window"
        bound_window = (
            window_read and target.instance is not None
            and target.root_window is not None and target.surface is not None
        )
        if bound_window and "nativeElementReadVisibility" in controller.transport.capabilities:
            options["window_visibility"] = True
        if timeout_ms is not None:
            options["timeout_ms"] = timeout_ms
        read = controller.reader.reader.read
        generation = controller.transport.session_identity
        # Only a relation page needs depth for both the root and its targets.
        # Text-only and other single-node reads keep the reader's depth budget.
        paged = "children_page" in options or "relation_page" in options
        tree = await read(
            target,
            scope_kind=snapshot.get("scope_kind"),
            max_nodes=max_nodes,
            max_depth=SUBTREE_MAX_DEPTH if paged else None,
            **options,
        )
        require_observation_session(controller.port, target.session, generation)
        (tree,) = controller.reader.number_snapshots((tree,))
        selected = next((ref for ref, node in tree.refs.items() if node == target.node), None)
        if selected is None or target.node is None or not tree.capture.contains_observed(target.node):
            raise local_failure("the retained element was unconfirmed in this observation", "observation_incomplete")
        return tree, selected

    def _retain(
        self, ui: UIHandle, snapshot: ElementSnapshot, tree: ReadSnapshot, selected: str
    ) -> ElementSnapshot:
        controller = self.controller
        target = snapshot["binding"]
        state = controller.state(ui)
        # A stop can arrive during the final response or its text match.
        # Check cancellation before committing aliases, while still allowing
        # a completed sample at the local polling deadline.
        budget = current_operation_budget()
        if budget is not None:
            budget.available_ms()
        # The pipeline shares retained bindings with their owning service.
        # pylint: disable-next=protected-access
        controller.remember_observation(state, target, tree)
        for field in ("window_identity", "menu_window_identity"):
            if field in snapshot:
                for ref in tree.refs:
                    state.refs[ref][field] = snapshot[field]
        return state.refs[selected]

    def _share_edit(self, ui, binding, tree, stamp, until_text):
        if until_text is None:
            return
        queue = current_observations(self.controller)
        pending = queue.pending if queue is not None else None
        if pending is None or pending.app is not ui or pending.edit is None:
            return
        if binding == pending.edit.target and pending.session == self.controller.transport.session_identity:
            if tree.change_token and not stamp:
                stamp = {"target": binding, "token": tree.change_token}
            pending.edit.sample = (tree, stamp)

    async def _subscribe(self, ui, binding, available, generation, budget):
        stamp = await element_baseline(self.controller, ui, binding, budget)
        if stamp:
            require_observation_session(self.controller.port, binding.session, generation)
            budget = available()
            if not budget:
                raise local_failure("element event subscription expired", "deadline_exceeded")
        return stamp, budget

    async def _wait_for_sample(self, binding, tree, stamp, budget, reserve):
        delay = min(100, budget - reserve)
        if freshness.valid_baseline(stamp):
            await freshness.await_changes(self.controller, stamp, delay_ms=delay)
            return
        with self.controller.port.calls.claim(budget) as remaining:
            await self.controller.reader.reader.wait_for_change(binding, tree, remaining, delay_ms=delay)

    async def run(
        self, ui: UIHandle, snapshot: ElementSnapshot, cursor: str | None, *,
        until_text: str | None = None, available: Callable[[], int] | None = None,
        retained: ElementSnapshot | None = None,
    ) -> Observation:
        budget = available() if available is not None else None
        if budget == 0:
            raise local_failure("element read expired during scope refresh", "deadline_exceeded")
        generation = self.controller.transport.session_identity
        while True:
            self.controller.interfaces.validate_snapshot(ui, snapshot)
            started = monotonic()
            stamp, budget = await self._subscribe(ui, snapshot["binding"], available, generation, budget)
            tree, selected = await self._sample(ui, snapshot, cursor, timeout_ms=budget)
            prepared = self.preparation.run(
                SnapshotRenderRequest(
                    tree, compact=True, public_api=True, share_descriptions=False, until_text=until_text
                )
            )
            if prepared.matches_until_text() or available is None:
                break
            # Do not trade a usable last sample for an already overdue query.
            # Native notifications wake the next check, they do not prove a match.
            reserve = max(25, int((monotonic() - started) * 1500))
            budget = available()
            if budget <= reserve:
                break
            await self._wait_for_sample(snapshot["binding"], tree, stamp, budget, reserve)
            require_observation_session(self.controller.port, snapshot["binding"].session, generation)
            budget = available()
            if budget <= reserve:
                break
        # Even the final poll may have uncovered retirement of this object.
        self.controller.interfaces.validate_snapshot(ui, snapshot, allow_unknown=True)
        fresh = self._retain(ui, snapshot, tree, selected)
        self._share_edit(ui, snapshot["binding"], tree, stamp, until_text)
        document = DisplayDocument.join(
            (
                template("Element {0}:", fresh["source"]["ref"]),
                tree_heading(),
                tree_document(self.controller, snapshot["binding"], tree, prepared=prepared),
            )
        )
        # An explicit subtree belongs to its snapshot, even when the App
        # wrapper last staged an unrelated window/menu observation.
        menus = ()
        content_owner = None
        menu_only = fresh.get("scope_kind") == "applicationMenu"
        identity = fresh.get("menu_window_identity") if menu_only else fresh.get("window_identity")
        content = fresh.get("scope_kind") == "applicationContent"
        if menu_only or content:
            state = self.controller.state(ui)
            source = AppState(
                state.selector,
                running=state.running,
                # UIHandle exposes the separate instance catalogue to internal pipelines.
                # pylint: disable-next=protected-access
                refs=ui._instance.refs,
                query_target=fresh["binding"],
                query_scope_kind=fresh["scope_kind"],
                menu_window_identity=identity,
            )
            source_owner = SurfaceOwner(self.controller, source)
            if menu_only:
                menus = (source_owner,)
            else:
                content_owner = source_owner
        lookup_context = LookupContext(identity, menu_only, menus, content_owner)
        result = publish(
            self.controller,
            ui,
            document,
            trees=((snapshot["binding"], tree),),
            full=True,
            scope="element:" + repr(snapshot["binding"]),
            view="element",
            lookup_context=lookup_context,
            on_observation=explicit_observation_completed if cursor is None else None,
        )
        # Poll the original binding even if the handle changes mid-wait. Only
        # the handle that still owns this published root may adopt its keys.
        handle = snapshot if retained is None else retained
        if fresh["binding"] == snapshot["binding"] == handle["binding"]:
            if "action_aliases" in fresh:
                handle["action_aliases"] = fresh["action_aliases"]
            else:
                handle.pop("action_aliases", None)
        return result


if TYPE_CHECKING:
    from computer_use.protocol.records import Record
