# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Host-side reads of controlled Android and iOS observation frames."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from threading import Lock

from computer_use.interaction.read.accessibility._native import require_read_engine
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.numbering.pipeline import number_snapshots
from computer_use.interaction.read.numbering.references import read_references
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.protocol.observation.adapters.mobile import protect_snapshot


@dataclass(frozen=True, slots=True)
class MobileSnapshot:
    """One immutable observation. References can inspect this frame only."""

    platform: str
    surface: str
    observation_id: str
    interval_ns: tuple[int, int]
    refs: tuple[str, ...]
    stop_reasons: tuple[str, ...]
    text: str = field(repr=False)
    _snapshot: NativeSnapshot = field(repr=False, compare=False)

    def detail(self, reference: str) -> str:
        """Return captured native evidence without contacting a device or resolving a live target."""
        if reference not in self._snapshot.refs:
            raise KeyError(reference)
        return self._snapshot.numbered.element_details(reference, [])


class MobileSnapshotReader:
    """Read mobile v1 wire frames in one numbering domain. The host never connects to a device."""

    def __init__(self) -> None:
        self._next = 0
        self._lock = Lock()

    def read(self, raw: dict) -> MobileSnapshot:
        """Protect sensitive fields before serialization, then use the common native engine."""
        body = json.dumps(protect_snapshot(raw), ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
        capture = require_read_engine().open_read_frame("json", body, len(body)).capture("window", [])
        tokens = tuple(capture.source_tokens)
        # Virtual lists can reuse every token, even across reconnects. Reserve
        # a fresh range and discard its map with this snapshot. No old tree is
        # needed to decide whether the new observation is readable.
        with self._lock:
            first = self._next
            self._next += len(tokens)
        aliases = {token: str(n) for n, token in enumerate(tokens, start=first)}
        provisional = NativeSnapshot.number(capture, aliases)
        references = read_references(capture.session, capture.backend, first=first)
        (snapshot,) = number_snapshots((provisional,), references)
        reasons = tuple(capture.stop_reasons)
        header = f"{capture.backend} snapshot (observation only). Actions are provider reports and may be incomplete."
        if not capture.roots:
            content = "No accessible roots were captured."
        else:
            content = DisplayDocument.tree(prepare_snapshot(snapshot)).text
        if reasons:
            header += " Partial observation. " + " | ".join(reasons)
        return MobileSnapshot(
            capture.backend, capture.surface, capture.id, capture.interval_ns,
            tuple(snapshot.refs), reasons, f"{header}\n{content}", snapshot,
        )
