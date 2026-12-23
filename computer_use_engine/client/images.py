# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Image presentation backed by the session's single provenance store."""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil
from typing import TYPE_CHECKING

from computer_use.interaction.read.delivery.image_caption import (
    png_summary,
    render_image_caption,
    window_state_notes,
)
from computer_use.interaction.read.presentation.formatting import json_string
from computer_use.protocol.png import png_size
from computer_use.session.images import (
    _source,
    _source_metadata,
    image_delivered,
    image_delivery_epoch,
    image_delivery_required,
    image_metadata,
    require_image_delivery,
    reset_image_delivery,
)
from computer_use.session.images import (
    register_image as register_session_image,
)

from .host import global_input_allowed

__all__ = [
    "image_delivered",
    "image_delivery_epoch",
    "image_delivery_required",
    "image_label",
    "image_metadata",
    "register_image",
    "require_image_delivery",
    "reset_image_delivery",
]

if TYPE_CHECKING:
    from weakref import ReferenceType

    from computer_use.interaction.read.presentation.content import DisplayText
    from computer_use.interaction.read.presentation.document import DisplayDocument
    from computer_use.interaction.read.presentation.headers import ImageHeader
    from computer_use.session.image_coordinates import ImageCoordinates


def register_image(png, source):
    def summary(image):
        size = png_size(image)
        return png_summary(size["width"], size["height"], len(image))

    return register_session_image(png, source, summary)


def _context_text(value: str | DisplayDocument | DisplayText | None) -> str | None:
    """Render retained image context only when its caption is requested."""
    from computer_use.interaction.read.presentation.content import DisplayText, render_text
    from computer_use.interaction.read.presentation.document import DisplayDocument

    if isinstance(value, DisplayDocument):
        return value.text
    if isinstance(value, DisplayText):
        return render_text(value)
    return value


def window_mapping_unavailable(png):
    """An explicitly historical or non-window image cannot supply App point targets."""
    known = _source(png)
    if known is None:
        return False
    source = known["source"]
    return source.get("mappingAvailable") is False or source.get("kind") in {"desktop", "overview"}


def image_output_scope(png):
    """Return the exact coordinate domain suitable for same-call output reuse.

    Equal pixels alone cannot equate two independent windows. Unregistered
    images have no proved domain and may only reuse the exact source object.
    """
    known = _source(png)
    if known is None or known["source"].get("current", lambda: True)() is False:
        return None
    return known["source"].get("coordinateScope")


@dataclass(frozen=True)
class ImagePointHints:
    """Point syntax and target description derived from current coordinate authority."""

    points: tuple[str, ...] = ()
    actions: tuple[str, ...] = ()
    target: str | None = None
    windows: tuple[int, ...] = ()
    owner: object | None = None
    generation: int = 0

    def keys(self) -> set[str]:
        return set(self.points) if self.target is None else {*self.points, self.target}


@dataclass(frozen=True)
class ImageCaption:
    """Captured presentation facts and the point hints eligible at emission time."""

    size: tuple[int, int]
    facts: dict
    hints: ImagePointHints
    regions: tuple[tuple[int, tuple[int, int, int, int]], ...] = ()
    history: tuple[ReferenceType[ImageHeader], tuple[DisplayText, ...]] | None = None
    # Kept even when the paired observation already rendered these samples.
    window_state: tuple[str, ...] = ()

    def history_in(self, document: DisplayDocument | None) -> bool:
        """Only the paired image header and all its generated notes can replace the inline warning."""
        if not self.history or document is None:
            return False
        from computer_use.interaction.read.presentation.content import DisplayText
        from computer_use.interaction.read.presentation.document import DisplayDocument

        reference, notes = self.history
        header = reference()
        return (
            header is not None
            and isinstance(document, DisplayDocument)
            and any(
                isinstance(part, DisplayText) and part.kind == "image_header" and part.values[0] is header
                for part in document.parts
            )
            and all(note in document.parts for note in notes)
        )

    def render(self, eligible: set[str] | None = None, *, suggest_input: bool = True) -> str:
        """Optionally narrow the action hints without changing the captured facts."""
        points = tuple(point for point in self.hints.points if eligible is None or point in eligible)
        target = self.hints.target if points and (eligible is None or self.hints.target in eligible) else None
        facts = dict(self.facts, coordinateTarget=target, suggestInput=suggest_input)
        caption = render_image_caption(*self.size, facts)
        if not points:
            return caption
        active = {
            ref for ref, point in zip(self.hints.windows, self.hints.points)
            if eligible is None or point in eligible
        }
        regions = tuple(
            f"Window {ref} bounds ({left}, {top}) to ({right}, {bottom})."
            for ref, (left, top, right, bottom) in self.regions if ref in active
        )
        if regions:
            regions += ("Bounds can overlap and include transparent pixels.",)
        if self.facts.get("kind") == "window" and not self.facts.get("omitWindowReminder"):
            caption += "\nKeep this window point for clicks. Never pass window pixels to computer.point."
        commands = (*points, "Preview this point: p.preview()", *self.hints.actions) if suggest_input else ()
        return "\n".join((caption, *regions, *commands))


def _delivered_regions(source, coordinates, size):
    """Inclusive integer pixel bounds using the same inverse as point mapping."""
    delivered_width, delivered_height = (
        coordinates.content_extent if coordinates is not None else (size["width"], size["height"])
    )
    source_width, source_height = (
        coordinates.source_size if coordinates is not None else (delivered_width, delivered_height)
    )
    regions = []
    for ref, (x, y, width, height) in source.get("coordinateRegions", ()):
        left = max(0, ceil(x * delivered_width / source_width))
        top = max(0, ceil(y * delivered_height / source_height))
        right = min(ceil(delivered_width), ceil((x + width) * delivered_width / source_width)) - 1
        bottom = min(ceil(delivered_height), ceil((y + height) * delivered_height / source_height)) - 1
        if left <= right and top <= bottom:
            regions.append((ref, (left, top, right, bottom)))
    return tuple(regions)


def _point_hints(source, stale=False) -> ImagePointHints:
    if source is None or stale or not source.get("mappingAvailable", True):
        return ImagePointHints()
    if source["kind"] == "desktop":
        actions = ("Global click: computer.click(target=p)",) if global_input_allowed() else ()
        return ImagePointHints(("Image point: p = computer.point((x, y))",), actions)
    if source["kind"] != "window":
        return ImagePointHints()
    coordinate_windows = source.get("coordinate_windows")
    refs = coordinate_windows() if callable(coordinate_windows) else ()
    if callable(coordinate_windows) and not refs:
        return ImagePointHints()
    application = f"computer.app({source['selector']!r})"
    points = (
        tuple(f"Image point for window={ref}: p = {application}.point((x, y), window={ref})" for ref in refs)
        if refs
        else (f"Image point: p = {application}.point((x, y))",)
    )
    target = source.get("coordinateTarget")
    owner = source.get("coordinateOwner")
    return ImagePointHints(
        points,
        (f"App click: {application}.click(at=p)",)
        + (("Global click: computer.click(target=p)",) if global_input_allowed() else ()),
        target() if callable(target) else target,
        windows=refs,
        owner=owner() if owner is not None else None,
        generation=source.get("coordinateGeneration", 0),
    )


def image_point_hints(png) -> ImagePointHints:
    """Return the point hints this capture can still supply after actual delivery."""
    known = _source(png)
    if known is None:
        return ImagePointHints()
    source = known["source"]
    return _point_hints(source, source.get("current", lambda: True)() is False)


def image_caption(png, context_already_shown=False, coordinates: ImageCoordinates | None = None) -> ImageCaption:
    size = png_size(png)
    if coordinates is not None:
        size = {"width": coordinates.delivered_size[0], "height": coordinates.delivered_size[1]}
    known = _source(png)
    source = known["source"] if known is not None else None
    history = source.get("historical") if source is not None else None
    state = source.get("windowStateNotes") if source is not None else None
    if source is None:
        facts = dict(kind="unknown")
    elif source["kind"] == "desktop":
        facts = dict(kind="desktop", stale=source.get("current", lambda: True)() is False)
    elif source["kind"] == "overview":
        facts = dict(kind="overview", context=_context_text(source.get("context")))
    elif source["kind"] == "point_preview":
        facts = {"kind": "point_preview", "point": source["point"], "screenshotSize": source["screenshotSize"]}
    else:
        context = _context_text(source.get("context"))
        if context is None:
            context = "App selector: " + json_string(source["selector"])
        stale = source.get("current", lambda: True)() is False
        windows = source.get("windows", ())
        identity = (
            ("Window reference: " if len(windows) == 1 else "Window references: ") + ", ".join(map(str, windows))
            if windows
            else "Window reference: unknown"
        )
        facts = dict(
            kind="window",
            mappingAvailable=source.get("mappingAvailable", True),
            context=context,
            identity=identity,
            stale=stale,
            omitContext=context_already_shown and not history,
        )
    metadata = _source_metadata(known)
    if source is not None and metadata is not None:
        facts["stopReasons"] = metadata.get("stopReasons", ())
        # The observation body already carries these sampled window facts.
        if not context_already_shown:
            if state is not None:
                facts["captureState"] = state
            else:
                facts["stopReasons"] += window_state_notes(metadata)
        facts["visualText"] = metadata.get("visualText")
        if coordinates is not None and facts["visualText"] is not None:
            visual = facts["visualText"]
            facts["visualText"] = dict(
                visual,
                lines=[dict(line, rect=coordinates.delivered_rect(line["rect"])) for line in visual["lines"]],
            )
    hints = _point_hints(source, facts.get("stale", False))
    regions = _delivered_regions(source, coordinates, size) if hints.windows else ()
    return ImageCaption((size["width"], size["height"]), facts, hints, regions, history, state or ())


def image_label(png, context_already_shown=False, coordinates: ImageCoordinates | None = None):
    return image_caption(png, context_already_shown, coordinates).render()
