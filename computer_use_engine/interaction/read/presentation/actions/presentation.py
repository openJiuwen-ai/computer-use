# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING

from computer_use.protocol.primitives import trim_end

if TYPE_CHECKING:
    from collections.abc import Iterator

    from computer_use.protocol.records import Record


def _additional_detail(receipt: Record) -> str:
    detail = receipt["detail"]
    # These native defaults repeat the status already printed in the heading.
    if receipt["status"] == "dispatched":
        if detail == "Native action dispatched." or (
            receipt.get("intent") == "click" and detail == "Click dispatched through the selected native delivery."
        ):
            return ""
    return detail


def _receipt_text(receipt: Record, detail: str, number: int | None = None, *, label: str = "Action") -> str:
    ordinal = "" if number is None else f"#{number} "
    intent = f" / {receipt['intent']}" if receipt.get("intent") else ""
    text = f"{label} [{receipt['status']}]: {ordinal}{receipt['target']}{intent}."
    if detail:
        text += " " + detail
    if receipt.get("scope_cleanup") == "unknown":
        text += "\nScope cleanup: unknown."
    return text


class ActionPresentation:
    """Deduplicate repeated action and desktop details within one tool result."""

    def __init__(self) -> None:
        self._details, self._receipts, self._desktop, self._next = {}, {}, {}, 1

    def number_for(self, receipt: Record | None) -> int | None:
        """Return the displayed number of this exact receipt. Entries retain the original object."""
        entry = self._receipts.get(id(receipt))
        return entry[0] if entry is not None else None

    def for_print(self, receipt: Record, *, standalone: bool) -> str | None:
        number = self.number_for(receipt)
        if number is None:
            label = "Action" if id(receipt) in self._receipts else "Earlier action"
            return _receipt_text(receipt, _additional_detail(receipt), label=label)
        return None if standalone else f"Action #{number}"

    def receipts(self) -> list[Record]:
        """All receipts seen in this tool result, in dispatch order."""
        return [receipt for _, receipt in self._receipts.values()]

    @contextmanager
    def render_for_output(self, receipt: Record, *, desktop: str | None = None) -> Iterator[tuple[int, str]]:
        """Record the action immediately and commit text references when the host accepts the block."""
        number = self._next
        self._next += 1
        self._receipts[id(receipt)] = (None, receipt)
        original = detail = _additional_detail(receipt)
        previous = self._details.get((desktop, original))
        new_desktop = None
        if previous is not None:
            detail = f"Result detail: same as action #{previous}."
        elif detail:
            suffix = []
            for statement in ("Original pointer restored.", "Foreground input used."):
                if detail.endswith(" " + statement):
                    suffix.insert(0, statement)
                    detail = trim_end(detail[: -len(statement)])
            if suffix:
                facts = " ".join(suffix)
                identifier = self._desktop.get((desktop, facts), len(self._desktop) + 1)
                detail += f" Desktop: #{identifier}."
                if (desktop, facts) not in self._desktop:
                    detail += f"\nDesktop #{identifier}: {facts}"
                    new_desktop = (facts, identifier)
        yield number, _receipt_text(receipt, detail, number)
        self._receipts[id(receipt)] = (number, receipt)
        if original and previous is None:
            self._details[desktop, original] = number
        if new_desktop is not None:
            facts, identifier = new_desktop
            self._desktop[desktop, facts] = identifier
