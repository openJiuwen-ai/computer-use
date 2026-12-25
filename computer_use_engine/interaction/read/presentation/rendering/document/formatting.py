# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Generate full or incremental text at the final presentation boundary."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING

from computer_use.interaction.read.presentation.content import DisplayText, render_text, render_tree_heading
from computer_use.interaction.read.presentation.delta import RustDeltaPlan
from computer_use.interaction.read.presentation.document import DisplayDocument, DisplayTree
from computer_use.interaction.read.presentation.rendering.document.details import detail_footer, separate_details
from computer_use.interaction.read.presentation.rendering.document.headers import full_header_text
from computer_use.interaction.read.presentation.rendering.document.model import RustRenderedTree

if TYPE_CHECKING:
    from computer_use.interaction.read.presentation.delta import DeltaPlan


def format_document(
    document: DisplayDocument,
    snapshots: Mapping[int, RustRenderedTree],
    plan: DeltaPlan | RustDeltaPlan | None = None,
    *,
    public_api: bool = False,
) -> str:
    """Render captured fields once using the selected complete or incremental view.

    Args:
        document: Immutable observation with prepared projections and captured text fields.
        snapshots: Final snapshot renders produced by the explicit parent pipeline.
        plan: Structural comparison produced before any final text formatting.
        public_api: Whether continuation hints use Python API call syntax.

    Returns:
        Full text or a contextual diff with bounded compact notes and continuation hints.
    """
    parts: list[str] = []
    heading = None
    detail_roots: list[str] = []
    incremental = plan is not None and plan.mode != "full"
    refreshed = False
    directories, payloads = [], []
    catalogue_sources = set()
    for part in document.parts:
        if isinstance(part, DisplayTree) and part.details and id(part.prepared) not in catalogue_sources:
            catalogue_sources.add(id(part.prepared))
            rendered = snapshots[id(part.prepared)]
            directory = rendered.get("capturedContentDirectory")
            if directory:
                directories.append(directory)
                payloads.append(rendered["capturedContentPayload"])
    tree_index = 0
    used_note_lines = 0
    for position, part in enumerate(document.parts):
        if not isinstance(part, DisplayTree):
            first_heading = incremental and not tree_index and heading is None
            if first_heading and part.kind == "tree_heading":
                # A later scope refresh may promote unchanged to diff.
                heading = (position, part)
                parts.append("")
                continue
            retained, roots = separate_details(part, snapshots)
            detail_roots.extend(roots)
            value = render_text(retained, snapshots=snapshots)
            if not incremental:
                shortened = full_header_text(document, position, snapshots)
                if shortened is not None:
                    value = shortened
            parts.append(value)
            continue
        rendered = snapshots[id(part.prepared)]
        if incremental and not isinstance(plan, RustDeltaPlan):
            raise ValueError("Accessibility tree requires its structured delivery plan")
        handle = plan.handle if isinstance(plan, RustDeltaPlan) else None
        output, part_refreshed, used_note_lines = rendered.handle.part(
            part.indent, part.details, handle, tree_index, used_note_lines
        )
        parts.append(output)
        refreshed |= part_refreshed
        tree_index += 1
    footer = detail_footer(detail_roots)
    if not incremental:
        prefix = "\n\n".join((*directories, *payloads)) + "\n\n" if directories else ""
        return prefix + "".join(parts) + footer
    mode = "diff" if refreshed else plan.mode
    if heading is not None:
        position, field = heading
        parts[position] = render_tree_heading(field, mode)
    elif parts and isinstance(document.parts[0], DisplayText) and document.parts[0].kind == "interface_header":
        # A menu can supply a multi-line App directory without a mode field.
        parts[0] += f"\nTree: {mode}"
    else:
        # Never split a bare row, record, or application note to add a title.
        body = "".join(parts) + footer
        return f"Tree: {mode}\n{body}" if body else f"Tree: {mode}"
    return "".join(parts) + footer
