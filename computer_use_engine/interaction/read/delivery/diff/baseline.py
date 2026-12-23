# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Comparison baselines detached from captured accessibility trees."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from typing import TYPE_CHECKING

from computer_use.identity import WeakIdentityMap
from computer_use.interaction.read.accessibility._native import require_read_engine
from computer_use.interaction.read.presentation.document import DisplayTree
from computer_use.interaction.read.presentation.sizing import DocumentSize

if TYPE_CHECKING:
    from collections.abc import Hashable

    from computer_use.interaction.read.presentation.document import DisplayDocument


_comparison_trees = WeakIdentityMap()
_current_trees = WeakIdentityMap()


@dataclass(frozen=True)
class ComparisonTree:
    scope: tuple[Hashable, ...]
    handle: object

    @classmethod
    def capture(cls, tree: DisplayTree, *, checkpoint=None, used_note_lines=0):
        cached = _comparison_trees.get(tree) or {}
        baseline = cached.get(used_note_lines)
        if baseline is None:
            current = native_current_tree(tree, checkpoint=checkpoint, used_note_lines=used_note_lines)
            baseline = cls(tree.scope, current.baseline())
            cached[used_note_lines] = baseline
            _comparison_trees.set(tree, cached)
        elif checkpoint is not None:
            checkpoint()
        return baseline

    def to_data(self):
        return self.handle.to_data()


def native_current_tree(tree: DisplayTree, *, checkpoint=None, used_note_lines=0):
    if checkpoint is not None:
        checkpoint()
    cached = _current_trees.get(tree) or {}
    current = cached.get(used_note_lines)
    if current is None:
        options = {"used_note_lines": used_note_lines} if used_note_lines else {}
        current = tree.prepared.handle.comparison(
            tree.scope, tree.indent, tree.details, checkpoint=checkpoint, **options
        )
        if checkpoint is not None:
            checkpoint()
        cached[used_note_lines] = current
        _current_trees.set(tree, cached)
    return current


def scoped_note_offsets(trees, *, used_note_lines=0, checkpoint=None):
    """Each tree inherits the note slots consumed by the preceding full trees."""
    for tree in trees:
        yield tree, used_note_lines
        current = native_current_tree(tree, checkpoint=checkpoint, used_note_lines=used_note_lines)
        used_note_lines += current.note_lines()


@dataclass(frozen=True)
class ComparisonDocument:
    trees: tuple[ComparisonTree, ...]

    @classmethod
    def capture(cls, document: DisplayDocument, *, checkpoint=None, used_note_lines=0):
        parts = (part for part in document.parts if isinstance(part, DisplayTree))
        return cls(tuple(
            ComparisonTree.capture(tree, checkpoint=checkpoint, used_note_lines=offset)
            for tree, offset in scoped_note_offsets(parts, used_note_lines=used_note_lines, checkpoint=checkpoint)
        ))

    def measure(self, measurement: DocumentSize) -> int:
        size = len('{"trees":[]}') + max(0, len(self.trees) - 1)
        for tree in self.trees:
            if measurement.checkpoint is not None:
                measurement.checkpoint()
            size += tree.handle.estimated_bytes()
            if measurement.checkpoint is not None:
                measurement.checkpoint()
        return size

    @cached_property
    def estimated_bytes(self):
        return self.measure(DocumentSize())

    def to_data(self):
        return {"trees": tuple(tree.to_data() for tree in self.trees)}

    def spill_data(self):
        return {"trees": tuple(tree.handle.to_spill() for tree in self.trees)}

    @classmethod
    def from_spill_data(cls, data):
        return cls(tuple(
            ComparisonTree(tuple(handle.scope()), handle)
            for serialized in data["trees"]
            for handle in (require_read_engine().restore_read_baseline(serialized),)
        ))
