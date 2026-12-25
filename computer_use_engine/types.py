# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Small public values; native identities and wire options stay private."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, NotRequired, Protocol, TypeAlias, TypedDict

from .visual.model import VisualIndex, VisualRef

if TYPE_CHECKING:
    from .frames.metadata import ImageMetadata

Point: TypeAlias = tuple[float, float]
View: TypeAlias = Literal["tree", "image", "both"]
Direction: TypeAlias = Literal["up", "down", "left", "right"]
Button: TypeAlias = Literal["left", "right", "middle"]
ImpactKnowledge: TypeAlias = Literal["yes", "no", "unknown"]


@dataclass(frozen=True, kw_only=True)
class ClickOption:
    button: Button = "left"
    count: Literal[1, 2] = 1


@dataclass(frozen=True, kw_only=True)
class ElementState:
    toggle: Literal["on", "off", "mixed"] | None
    selected: bool | None
    enabled: bool | None
    focused: bool | None
    busy: bool | None
    expansion: Literal["expanded", "collapsed", "partial", "leaf"] | None


class ElementMatch(TypedDict, total=False):
    role: str
    name: str
    identifier: str


ElementPath: TypeAlias = list[str | ElementMatch]
ElementSelector: TypeAlias = int | str | ElementPath | VisualRef


class Observation(Protocol):
    @property
    def preparation(self) -> Mapping[str, object] | None:
        """Explicit foreground preparation evidence; None for an ordinary read."""

    def read_details(
        self, *, element: int | None = None, cursor: str | None = None, length: int = 4096
    ) -> "TextPage":
        ...

    @property
    def text(self) -> str:
        pass

    @property
    def screenshot(self) -> bytearray | None:
        pass

    @property
    def source_screenshot(self) -> bytearray | None:
        """Original capture before display scaling or annotations, when available."""

    @property
    def screenshot_metadata(self) -> "ImageMetadata | None":
        """Capture facts and actual delivered geometry, or None without a screenshot."""

    @property
    def visual(self) -> VisualIndex | None:
        """Frame-scoped visual references attached to this capture, if any."""


class AppInfo(Protocol):
    """Discovered application and its optional visible-window summary."""

    @property
    def visible_window_count(self) -> int | None:
        pass

    @property
    def window_titles(self) -> tuple[str, ...]:
        pass

    @property
    def identifier(self) -> str | None:
        pass

    @property
    def aliases(self) -> tuple[str, ...]:
        pass

    @property
    def id(self) -> int:
        pass

    @property
    def display_name(self) -> str:
        pass

    @property
    def is_running(self) -> bool:
        pass


class WindowChoice(Protocol):
    """A visible window belonging to one exact application instance."""

    app_id: int
    window_ref: int
    title: str | None
    app_is_foreground: bool | None


class WindowCatalogue(Protocol):
    """Visible matches and any limits encountered while collecting metadata."""

    windows: tuple[WindowChoice, ...]
    stop_reasons: tuple[str, ...]


class WindowInfo(Protocol):
    """A specific observed window, selectable with App methods' window=id parameter."""

    id: int
    title: str


class ActionResult(Protocol):
    """Execution receipt and its independent, bounded subsequent observation."""

    target: str
    intent: str | None
    observation: Observation | None
    observation_status: Literal["available", "partial", "unavailable", "not_requested"]
    observation_error: "ObservationError | None"
    window_lifecycle: Literal["observed", "closed", "unknown", "not_applicable"]
    choices: tuple[WindowInfo, ...]
    impact: "ActionImpact | None"

    @property
    def status(self) -> Literal["dispatched", "verified"]:
        pass

    @property
    def detail(self) -> str:
        pass


class ObservationError(Protocol):
    code: str
    detail: str
    session_usable: bool


class DragState(TypedDict):
    """Native lifecycle at sampledAtUptimeMs, not a promise about later input."""

    gestureId: str
    scope: NotRequired[Literal["global", "app"] | None]
    releaseDispatch: NotRequired[Literal["dispatched", "notDispatched"] | None]
    state: Literal["holding", "released", "expired", "unknown"]
    remainingMs: int | None
    timeoutMs: int | None
    endReason: str | None
    position: Mapping[str, float] | None
    sampledAtUptimeMs: float


@dataclass(frozen=True)
class DragFeedback:
    """An executed move, its observation and independently sampled native state.

    A later failure also carries this value as ``error.drag_feedback``. That
    preserves the already executed move without turning the failure into success.
    """

    action: ActionResult | None
    observation: Observation | None
    gesture: DragState | None
    observation_error: BaseException | None = None
    gesture_error: BaseException | None = None


class PreparationImpact(Protocol):
    """Potential recipe effects: yes means may use; absent evidence is unknown."""

    mouse: ImpactKnowledge
    keyboard: ImpactKnowledge
    activation: ImpactKnowledge
    clipboard: ImpactKnowledge


class InputEffect(Protocol):
    """Grouped native invocation evidence, not proof the application consumed it."""

    stage: Literal["preparation", "input", "cleanup"]
    device: Literal["mouse", "keyboard", "focus", "element", "clipboard", "application"]
    transport: Literal["globalHID", "process", "accessibility", "activation", "windowServer", "clipboard", "launch"]
    mechanism: str
    state: Literal["invoked", "possible", "notInvoked"]


class ActualInputImpact(Protocol):
    """SDK invocation evidence in one step, not external or later UI consequences.

    Partial coverage means absence from effects does not prove no impact.
    """

    coverage: Literal["complete", "partial"]
    effects: tuple[InputEffect, ...]
    foreground_changed: ImpactKnowledge
    desktop_changes: Mapping[str, ImpactKnowledge] | None
    clipboard_restoration: Literal["notUsed", "restored", "ownershipLost", "failed", "unknown"]
    # unavailable includes platforms which do not report this mechanism yet.
    foreground_restoration: Literal[
        "notUsed", "notNeeded", "restored", "ownershipLost", "retained", "unavailable", "failed", "unknown"
    ]
    omitted_effects: int
    # Optional on older drivers. Windows dispatch evidence lists only
    # state and timing facts, never text or clipboard contents.
    observations: tuple[Mapping[str, object], ...]
    revocation_reason: str | None
    clipboard_progress: tuple[Mapping[str, object], ...]
    system_input: tuple[Mapping[str, object], ...]


class InputProgress(Protocol):
    """Transport lower bounds. Acknowledgement alone does not verify an edit."""

    unit: Literal["utf16", "keyEvent", "command"]
    planned: int
    accepted_at_least: int
    confirmed_at_least: int
    more_may_have_run: bool
    stop_reason: Literal[
        "userTakeover", "recipientChanged", "cancelled", "deadline",
        "transport", "observation", "unavailable", "cleanup",
    ] | None
    held: tuple[Literal["key"], ...]


class InputAttempt(Protocol):
    route: str
    declared_global_input: ImpactKnowledge
    preparation_potential: PreparationImpact | None
    foreground_requested: bool
    preparation_only: bool
    preparation: tuple[str, ...] | None
    dispatch: Literal["notDispatched", "dispatched", "partial", "unknown"]
    cleanup: Literal["complete", "failed", "unknown"]
    actual: ActualInputImpact | None
    mechanism_family: str | None
    input_progress: InputProgress | None
    transport: Mapping[str, object]


class ActionImpact(Protocol):
    global_input_allowed: bool
    attempts: tuple[InputAttempt, ...]
    decisions: tuple[Mapping[str, object], ...]


class TextPage(Protocol):
    @property
    def text(self) -> str:
        pass

    @property
    def total(self) -> int:
        pass

    @property
    def next(self) -> str | None:
        pass
