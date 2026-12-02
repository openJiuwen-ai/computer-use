# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Observation-owned name sources, separate from live input and delivery state."""

from collections import OrderedDict
from dataclasses import dataclass, field
from types import MappingProxyType

from computer_use.errors import ComputerUseError
from computer_use.native.contracts import Binding
from computer_use.native.query.observed import LookupFactsUnavailable, resolve_captured_target
from computer_use.session.interfaces import WindowIdentity


def scope_key(target):
    return target.session, target.instance, target.root_window, target.surface, target.node


def captured_element_selector(instance, snapshot):
    """Return identity fields of this numbered snapshot without a live lookup."""
    if snapshot is None:
        return None
    node = snapshot["binding"].node
    for scope in getattr(instance, "lookup_captures", ()):
        if scope.facts is not None and scope.snapshots.get(node) is snapshot:
            fields = ("role", "name", "identifier")
            try:
                facts = scope.facts.capture.node_view(node, fields) or {}
                selector = {
                    key: value
                    for key in fields
                    if isinstance(value := facts.get(key), str) and value.strip() and len(value) <= 256
                }
                if not selector.get("identifier") and selector.get("role") in {"text_area", "text_field", "combo_box"}:
                    parent = _captured_parent_identifier(scope, node)
                    if parent:
                        selector["parent"] = parent
            except (ValueError, RuntimeError):
                # Optional receipt metadata must never prevent dispatch to the already bound element.
                return None
            if selector.get("identifier") or selector.get("name") or selector.get("parent"):
                return selector
    return None


def _captured_parent_identifier(scope, node):
    capture = scope.facts.capture
    view = capture.node_view(node, ("relations",)) or {}
    parents = view.get("relations", {}).get("parent", {}).get("targets", ())
    if len(parents) == 1 and (parent := scope.snapshots.get(parents[0])):
        identity = capture.node_view(parents[0], ("role", "identifier")) or {}
        identifier = identity.get("identifier")
        ref = parent.get("source", {}).get("ref")
        if ref and isinstance(identifier, str) and 0 < len(identifier.strip()) <= 256:
            return {"ref": ref, **identity}
    return None


def _path_key(path):
    # The original matcher evaluates conditions by their meaning, not the
    # caller's dictionary insertion order. Positive and invalidation indexes
    # must describe that same query.
    return tuple(tuple(sorted(step.items())) for step in path)


@dataclass(eq=False)
class ObservedLookupScope:
    target: object
    facts: object
    snapshots: object
    generation: int
    capabilities: tuple
    displayed_refs: tuple[str, ...] = ()
    # Successful results only; absence never suppresses a future live query.
    matches: OrderedDict = field(default_factory=OrderedDict, repr=False)
    invalidated: set = field(default_factory=set, repr=False)
    released: bool = False

    def release(self):
        """End a captured cache lifetime without changing numbered bindings."""
        self.facts = None
        self.snapshots = MappingProxyType({})
        self.displayed_refs = ()
        self.matches.clear()
        self.invalidated.clear()
        self.released = True

    async def resolve(self, path, remaining):
        remaining()
        if self.facts is None:
            raise LookupFactsUnavailable()
        key = _path_key(path)
        if key in self.invalidated:
            raise LookupFactsUnavailable()
        if key in self.matches:
            self.matches.move_to_end(key)
            return self.matches[key]
        target = await resolve_captured_target(self.facts, self.target, path, self.capabilities, remaining)
        snapshot = self.snapshots.get(target.node)
        if snapshot is None or snapshot["binding"] != target:
            raise LookupFactsUnavailable()
        self.matches[key] = snapshot
        if len(self.matches) > 128:
            self.matches.popitem(last=False)
        return snapshot


def captured_lookup_scopes(
    instance, trees, shown, generation, capabilities, window_coverage=(), *,
    live_name_windows: set[WindowIdentity] | frozenset[WindowIdentity] = frozenset(),
    displayed_refs=None,
):
    """Retain original numbered snapshots only from returned semantic trees."""
    scopes = []
    for target, tree in trees:
        if not shown:
            continue
        identity = tree.capture
        if not any(source is identity for source in shown):
            continue
        if (
            live_name_windows
            and WindowIdentity(target.root_window, target.surface, target.instance) in live_name_windows
        ):
            # Separate captures cannot prove that a name is still unique across the window.
            # The newer unavailable scope retires old name matches without changing numbered references.
            scopes.append(ObservedLookupScope(target, None, MappingProxyType({}), generation, tuple(capabilities)))
            continue
        snapshots = {}
        for element_ref, token in tree.refs.items():
            snapshot = instance.refs.get(element_ref)
            if snapshot is not None and scope_key(snapshot["binding"])[:4] == scope_key(target)[:4]:
                snapshots[token] = snapshot
        scopes.append(
            ObservedLookupScope(
                target,
                tree,
                MappingProxyType(snapshots),
                generation,
                tuple(capabilities),
                (displayed_refs or {}).get(id(identity), ()),
            )
        )
    for record in window_coverage:
        if "tree" in record.get("attempted", ()) and "tree" not in record.get("included", ()):
            # A returned failed/omitted tree is a newer knowledge gap, not
            # permission to fill it with an older complete tree. Image-only
            # observations do not replace semantic facts.
            target = Binding(instance.session, record["instance"], record["window"], record["surface"], None)
            if not any(scope_key(source.target)[:4] == scope_key(target)[:4] for source in scopes):
                scopes.append(ObservedLookupScope(target, None, MappingProxyType({}), generation, tuple(capabilities)))
    instance.lookup_captures.update(scopes)
    return tuple(scopes)


def merge_lookup_scopes(previous, sources):
    """Replace only the captured scope, without merging old gaps into new facts."""
    result = OrderedDict(previous)
    for lookup_scope in sources:
        if lookup_scope.released:
            continue
        key = scope_key(lookup_scope.target)
        related = tuple((prior_key, value) for prior_key, value in result.items() if prior_key[:4] == key[:4])
        if any(value.generation > lookup_scope.generation for _, value in related):
            continue
        for prior_key, value in related:
            if value.generation < lookup_scope.generation:
                result.pop(prior_key)
        existing = result.get(key)
        if existing is None or lookup_scope.generation >= existing.generation:
            result[key] = lookup_scope
            result.move_to_end(key)
    while len(result) > 128:
        result.popitem(last=False)
    return result


def discard_lookup_results(instance, groups, path=None):
    """Discard affected proofs, including earlier smaller/larger scope sets."""
    for key in tuple(instance.lookup_results):
        if path is not None and key[1] != path:
            continue
        if any(scope_key(root)[:4] in groups for root, _generation in key[0]):
            instance.lookup_results.pop(key, None)


def publish_lookup_scopes(instance, sources):
    """Publish facts and retire superseded/evicted proofs in the same boundary."""
    previous = instance.lookup_observations
    merged = merge_lookup_scopes(previous, sources)
    changed = {key[:4] for key in previous.keys() | merged.keys() if previous.get(key) is not merged.get(key)}
    discard_lookup_results(instance, changed)
    instance.lookup_observations = merged


def _sources(instance, continuation):
    if continuation is None:
        return instance.lookup_observations
    return merge_lookup_scopes(instance.lookup_observations, continuation.sources.values())


def describe_published_name_candidates(instance, error):
    """Report only explicitly numbered objects from the same delivered window tree."""
    root = error.query_root
    source = instance.lookup_observations.get(scope_key(root))
    if not error.named_nodes or not root.root_window:
        return
    if source is None or source.facts is None:
        return
    matched = set(error.named_nodes).intersection(source.snapshots)
    if not matched:
        return
    references = []
    for ref in source.displayed_refs:
        node = source.facts.refs.get(ref)
        if node not in matched:
            continue
        snapshot = instance.refs.get(ref)
        binding = source.snapshots[node]["binding"]
        if snapshot and snapshot["binding"] == binding and not snapshot.get("native_window_outside"):
            references.append(int(ref))
    if references:
        references.sort()
        shown = ", ".join(map(str, references[:8]))
        if len(references) > 8:
            shown += f" (+{len(references) - 8} more)"
        window = next((ref for ref, key in instance.windows.items() if key == root.root_window), None)
        location = f"Window {window}" if window is not None else "This window"
        error.detail += (
            f" {location}'s delivered observation has matching numbered elements: {shown}. "
            "If the intended element is among them, use its number in the same window."
        )


def _result_key(controller, owners, path, sources):
    roots = []
    for owner in dict.fromkeys(owners):
        target = controller.state(owner).query_target
        if target is None:
            return None
        source = sources.get(scope_key(target))
        roots.append((target, source.generation if source is not None else None))
    return tuple(roots), _path_key(path)


def remember_lookup_result(controller, instance, owners, path, snapshot, continuation=None):
    """Retain only the exact positive fact proven by the complete live lookup."""
    key = _result_key(controller, owners, path, _sources(instance, continuation))
    if key is not None:
        instance.lookup_results[key] = snapshot
        instance.lookup_results.move_to_end(key)
        while len(instance.lookup_results) > 128:
            instance.lookup_results.popitem(last=False)


def invalidate_lookup_result(controller, instance, owners, path, continuation=None):
    """A new live attempt supersedes its old proof, never caches absence.

    Even a failed fresh lookup must not resurrect an older positive result.
    Invalidated paths always perform the original live query again. Exhausting
    the optional index budget discards that source, not its numbered bindings.
    """
    path_key = _path_key(path)
    groups = set()
    for owner in dict.fromkeys(owners):
        target = controller.state(owner).query_target
        if target is not None:
            groups.add(scope_key(target)[:4])
    discard_lookup_results(instance, groups, path_key)
    # Include pending delivery sources as well as visible/continuation facts.
    # The weak registry grants no query access and owns no captured payload;
    # it only prevents later delivery from reviving already-disproved facts.
    for capture in tuple(instance.lookup_captures):
        if scope_key(capture.target)[:4] in groups:
            capture.matches.pop(path_key, None)
            capture.invalidated.add(path_key)
            if len(capture.invalidated) > 128:
                capture.facts = None
                capture.matches.clear()
                capture.invalidated.clear()


async def resolve_observed(controller, instance, owners, path, remaining, continuation=None):
    """Resolve every original scope or fall back as a whole to the live query.

    Old ambiguity/incompleteness is not a current failure. Only a fully
    supported unique positive match may avoid the existing lookup pipeline.
    Cancellation and unexpected implementation failures still propagate.
    """
    sources = _sources(instance, continuation)
    key = _result_key(controller, owners, path, sources)
    if key is not None and key in instance.lookup_results:
        remaining()
        instance.lookup_results.move_to_end(key)
        return instance.lookup_results[key]
    matches = {}
    for owner in dict.fromkeys(owners):
        remaining()
        target = controller.state(owner).query_target
        source = sources.get(scope_key(target)) if target is not None else None
        if source is None or source.target != target:
            return None
        try:
            snapshot = await source.resolve(path, remaining)
        except LookupFactsUnavailable:
            return None
        except ComputerUseError as error:
            if error.code == "element_not_found":
                continue
            if error.code in ("observation_incomplete", "ambiguous_target"):
                return None
            raise
        binding = snapshot["binding"]
        matches[(binding.session, binding.surface, binding.node)] = snapshot
    return next(iter(matches.values())) if len(matches) == 1 else None
