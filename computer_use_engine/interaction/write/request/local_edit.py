# SPDX-License-Identifier: Apache-2.0
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Bounded feedback for a directed edit or a confirmed control transition."""

import os
from dataclasses import dataclass, field, replace

from computer_use.diagnostics import diagnostic, local_failure
from computer_use.errors import ComputerUseError
from computer_use.interaction.query.instances.scope import sample_directory
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.acquisition.facts import tree_cache
from computer_use.interaction.read.acquisition.view_facts import captured_node
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.views import freshness
from computer_use.interaction.read.views.publication import publish, tree_document
from computer_use.interaction.records import instance_state
from computer_use.native.contracts import Binding
from computer_use.native.query.directory import complete_surface_directory
from computer_use.session.interfaces import LookupContext, WindowIdentity
from computer_use.session.operations import current_operation_budget


@dataclass(frozen=True)
class Toggle:
    role: str
    detail: str | None
    checked: str

    @classmethod
    def read(cls, tree, target):
        if tree is None or tree.session != target.session or tree.surface != target.surface:
            return None
        facts = captured_node(tree, target.node, "role", "role_detail", "states") or {}
        role, detail = facts.get("role"), facts.get("role_detail")
        if role not in ("checkbox", "switch") and (role, detail) != ("button", "switch"):
            return None
        states = tree.capture.control_states(target.node) or {}
        if states.get("enabled") is not True or states.get("busy") or states.get("checked") not in ("on", "off"):
            return None
        return cls(role, detail, states["checked"])

    def confirms(self, tree, target):
        after = self.read(tree, target)
        return (
            after is not None and after.role == self.role and after.detail == self.detail
            and after.checked != self.checked
        )


def local_edit(request, related, receipt):
    """Use the bound control only when its expected state is independently testable."""
    if os.getenv("COMPUTER_USE_LOCAL_POSTWRITE", "1") != "1":
        return None
    if request.intent.kind == "replace" and receipt.get("status") == "verified":
        return _candidate(request, related)
    if request.intent.kind != "click" or receipt.get("status") not in ("verified", "dispatched"):
        return None
    if request.intent.parameters != {"button": "left", "count": 1}:
        return None
    candidate = _candidate(request, related)
    if candidate is None or related.changes is None:
        return None
    response = related.changes.response
    if response is not None and (candidate.prior.get("platform") != "windows" or response.wait):
        return None
    before = Toggle.read(related.changes.before_tree, request.target)
    if before is None:
        candidate.button = ButtonProbe.arm(related.changes, request.target, candidate.prior)
        return candidate if candidate.button else None
    if related.checked == before.checked:
        return None
    candidate.toggle = before
    return candidate


def _candidate(request, related):
    target = request.target
    if request.intent.global_input or not isinstance(target, Binding):
        return None
    if not target.node or target.capture:
        return None
    if related.original != target or related.context_root:
        return None
    if related.result_view != "tree" or related.visual_target or getattr(request.owner, "_strict_window", False):
        return None
    snapshot = request.snapshot
    if not snapshot or snapshot["binding"] != target or snapshot.get("scope_kind") != "window":
        return None
    prior = instance_state(request.owner).directory
    if not stable_window(prior, target, prior):
        return None
    return LocalEdit(target, prior)


def stable_window(directory, target, prior):
    if not directory or not complete_surface_directory(directory) or len(directory["surfaces"]) != 1:
        return False
    item = directory["surfaces"][0]
    previous = prior["surfaces"][0]
    return (
        directory["session"] == target.session and directory["application"] == prior["application"]
        and directory.get("focusedWindow") == target.root_window and item.get("modal") is False
        and WindowIdentity.of(item) == WindowIdentity(target.root_window, target.surface, target.instance)
        and all(item.get(key) == previous.get(key) for key in ("title", "document", "parent"))
    )


def confirms(tree, target, expected, *, toggle=None):
    if tree.session != target.session or tree.surface != target.surface or tree.roots != (target.node,):
        return False
    if tree.capture.collection_issues():
        return False
    if toggle is not None:
        return toggle.confirms(tree, target)
    if not tree.capture.focused_editor(target.node):
        return False
    facts = captured_node(tree, target.node, "role", "role_detail", "states", "control_value") or {}
    states = facts.get("states") or {}
    return (
        facts.get("role") == "text_field" and facts.get("role_detail") != "password"
        and not states.get("protected") and not states.get("busy") and states.get("focused") is True
        and isinstance(expected, str) and (facts.get("control_value") or {}).get("value") == expected
    )


def _field_value(tree, node):
    facts = captured_node(tree, node, "role", "role_detail", "states", "control_value", "name") or {}
    states = facts.get("states") or {}
    if facts.get("role") not in ("text_field", "static_text") or facts.get("role_detail") == "password":
        return None
    value = (facts.get("control_value") or {}).get("value")
    if states.get("protected") or states.get("busy") or not isinstance(value, str):
        return None
    return facts.get("role"), facts.get("name"), facts.get("role_detail"), value


@dataclass(frozen=True)
class ButtonProbe:
    tree: object = field(repr=False)
    baseline: dict = field(repr=False)

    @classmethod
    def arm(cls, changes, target, prior):
        tree, stamp = changes.before_tree, getattr(changes, "baseline", None)
        if tree is None or tree.session != target.session or tree.surface != target.surface:
            return None
        if prior.get("platform") == "windows":
            stamp = {"target": target, "token": tree.change_token}
        elif not stamp or stamp.get("session") != target.session or stamp.get("application") != prior["application"]:
            return None
        if not freshness.valid_baseline(stamp) or tree.capture.collection_issues():
            return None
        facts = captured_node(tree, target.node, "role", "role_detail", "states") or {}
        if facts.get("role") != "button" or facts.get("role_detail") or (facts.get("states") or {}).get("busy"):
            return None
        return cls(tree, stamp)

    def source(self, hint, clicked):
        if hint.reason != "event":
            return None
        if "target" in self.baseline:
            return self._window_source(hint, clicked)
        if hint.epoch is None:
            return None
        if hint.epoch <= freshness.app_change_epoch(self.baseline, self.baseline["token"]):
            return None
        events = set(hint.events)
        if "AXValueChanged" not in events or events - {"AXValueChanged", "AXFocusedUIElementChanged"}:
            return None
        if "AXFocusedUIElementChanged" in events and hint.focus_source != clicked:
            return None
        return hint.value_source or hint.source_node

    def _window_source(self, hint, clicked):
        if not hint.token or hint.token == self.baseline["token"]:
            return None
        events = set(hint.events)
        if not events.intersection({"property", "text"}) or events - {"property", "text", "focus"}:
            return None
        if "focus" in events and hint.focus_source != clicked:
            return None
        return hint.value_source

    async def locate(self, controller, request):
        if "target" in self.baseline and "nativeReadEvents" not in controller.port.capabilities:
            return None
        hint = await freshness.await_changes(controller, self.baseline, delay_ms=1)
        node = self.source(hint, request.target.node)
        if not node or node == request.target.node:
            return None
        ref = self.tree.aliases.get(node)
        snapshot = instance_state(request.owner).refs.get(str(ref)) if ref is not None else None
        target = replace(request.target, node=node)
        if not snapshot or snapshot.get("binding") != target or snapshot.get("scope_kind") != "window":
            return None
        value = _field_value(self.tree, node)
        if value is None:
            return None
        change = ValueChange(value, {**self.baseline, "token": hint.token})
        return replace(request, target=target, snapshot=snapshot), change


@dataclass(frozen=True)
class ValueChange:
    before: tuple = field(repr=False)
    stamp: dict = field(repr=False)

    def confirms(self, tree, target):
        after = _field_value(tree, target.node)
        return after is not None and after[:-1] == self.before[:-1] and after[-1] != self.before[-1]


@dataclass
class LocalEdit:
    target: Binding
    prior: dict = field(repr=False)
    toggle: Toggle | ValueChange | None = None
    button: ButtonProbe | None = field(default=None, repr=False)
    sample: tuple | None = field(default=None, repr=False)

    async def collect(self, controller, request):
        if self.sample is not None:
            tree, stamp = self.sample
            if freshness.valid_baseline(stamp):
                verdict = await freshness.await_changes(controller, stamp, delay_ms=1)
                if not verdict.changed and verdict.reason == "timeout":
                    return tree
        controller.interfaces.validate_snapshot(request.owner, request.snapshot)
        with tree_cache.forced():
            return await controller.reader.reader.read(self.target, scope_kind="window", max_nodes=32, timeout_ms=500)

    async def observe(self, controller, request, session):
        try:
            if self.button:
                located = await self.button.locate(controller, request)
                if located is None:
                    return None
                probe, change = located
                edit = LocalEdit(probe.target, self.prior, toggle=change)
                return await edit.confirm_result(controller, probe, session)
            return await self.confirm_result(controller, request, session)
        except ComputerUseError as error:
            recoverable = {"stale_target", "observation_incomplete", "blocked_by_modal", "unsupported_operation"}
            if error.code not in recoverable:
                raise
            if controller.transport.session_identity != session or error.scope_cleanup is not None:
                raise
            return None

    async def confirm_result(self, controller, request, session):
        tree = await self.collect(controller, request)
        if not confirms(tree, self.target, request.intent.parameters.get("text"), toggle=self.toggle):
            return None
        directory = await sample_directory(controller, request.owner)
        if isinstance(self.toggle, ValueChange):
            verdict = await freshness.await_changes(controller, self.toggle.stamp, delay_ms=1)
            if verdict.changed or verdict.reason != "timeout":
                return None
        if controller.transport.session_identity != session:
            raise local_failure("The editing session ended during observation", "stale_target")
        if not stable_window(directory, self.target, self.prior):
            return None
        controller.interfaces.validate_snapshot(request.owner, request.snapshot)
        budget = current_operation_budget()
        if budget:
            budget.checkpoint()
        reused = self.sample is not None and self.sample[0] is tree
        if not reused:
            (tree,) = controller.reader.number_snapshots((tree,))
            controller.remember_observation(controller.state(request.owner), self.target, tree)
        diagnostic({"kind": "local_postwrite", "reused": reused})
        body = tree_document(controller, self.target, tree, prepared=prepare_snapshot(tree))
        document = DisplayDocument.join(("Updated control only. Other content was not checked.", body))
        return publish(
            controller, request.owner, document,
            trees=((self.target, tree),), partial=True, directory=directory, full=True, view="element",
            scope="element:" + repr(self.target),
            lookup_context=LookupContext(WindowIdentity.of(directory["surfaces"][0])),
        )
