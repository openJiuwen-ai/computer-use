# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Local observation gaps must not hide lost sessions or uncertain cleanup."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.protocol.session import NativeCaptureAccessUnavailable
from computer_use.session.capture_options import window_visual_text

if TYPE_CHECKING:
    from typing import Awaitable, Callable

    from computer_use.interaction.read.accessibility.snapshot import ReadSnapshot
    from computer_use.native.port import NativePort
    from computer_use.pipeline.core import T


@dataclass(frozen=True)
class ObservationGap:
    """A component collection failure.

    Attributes:
        component: Observation component that could not be fully collected.
        code: Structured collection error code.
        detail: Description of the collection failure or incomplete evidence.
    """

    component: str
    code: str
    detail: str
    capture_access_unavailable: bool = False


def require_observation_session(port: NativePort, session: str | None, generation: tuple[int, str] | None) -> None:
    """A successful finish reply can be followed by EOF before its reader resumes."""
    current = port.connection.session_identity
    stale_generation = generation is not None and current != generation
    stale_session = session is not None and (current is None or current[1] != session)
    if stale_generation or stale_session:
        raise local_failure(
            "The native session changed or ended before this observation could be delivered.",
            "stale_target",
            "observation",
        )


def catalogue_options(port: NativePort, combined: bool) -> dict[str, bool]:
    """Overlap metadata only when this same native operation will collect both tree and pixels."""
    supports_catalogue = (
        combined and "nativeWindowCaptureCatalogueV1" in port.capabilities and "nativeCapture" in port.capabilities
    )
    if supports_catalogue and port.platform == "macos" and "nativeReadIsolation" not in port.capabilities:
        return {"window_capture_catalogue": True}
    return {}


def observation_gap(component: str, error: ComputerUseError) -> ObservationGap:
    return ObservationGap(component, error.code, error.detail, isinstance(error, NativeCaptureAccessUnavailable))


_trees_by_failure = ContextVar("expired_image_trees_by_failure", default=None)


@contextmanager
def expired_image_tree_scope(*, enabled: bool):
    """Keep previously collected AX trees within the explicit read that acquired them."""
    captures = {} if enabled else None
    token = _trees_by_failure.set(captures)
    try:
        yield
    finally:
        _trees_by_failure.reset(token)
        if captures:
            captures.clear()


def expired_image_trees(error):
    captures = _trees_by_failure.get()
    return captures.get(error) if captures is not None else None


def retain_expired_image_trees(error, trees):
    captures = _trees_by_failure.get()
    if captures is None:
        return
    if isinstance(error, ComputerUseError):
        if error.effect != "none" or error.code not in (
            "execution_failed", "observation_incomplete", "deadline_exceeded", "connection",
        ):
            return
    elif not isinstance(error, TimeoutError):
        return
    captures[error] = tuple(trees) + captures.get(error, ())


async def collect_component(
    port: NativePort, name: str, collect: Callable[[], Awaitable[T]], *, captured_tree: ReadSnapshot | None = None
) -> tuple[T | None, ObservationGap | None]:
    """Collect one component and convert supported failures into observation gaps.

    Args:
        port: Native I/O port; the stage declares when queries or dispatch may occur.
        collect: Bound dependency for collect; invoked only at its existing stage.
    """
    generation = port.connection.session_identity
    try:
        if name == "image":
            with window_visual_text(captured_tree):
                return await collect(), None
        return await collect(), None
    except TimeoutError as error:
        # A missed observation component is local when its native generation
        # and cleanup remain confirmed. Keep the other components; do not turn
        # a suffix deadline into failure of already captured evidence.
        if port.connection.session_identity != generation or port.calls.retired:
            if name == "image" and captured_tree is not None:
                retain_expired_image_trees(error, (captured_tree,))
            raise
        return None, ObservationGap(
            name,
            "observation_incomplete",
            f"Observation budget exhausted: {error}",
        )
    except ComputerUseError as error:
        component_failure = (name == "image" and isinstance(error, NativeCaptureAccessUnavailable)) or error.code in (
            "observation_incomplete", "execution_failed", "stale_target", "snapshot_expired", "unsupported_operation",
        )
        if port.connection.session_identity != generation or port.calls.retired:
            if name == "image" and captured_tree is not None:
                retain_expired_image_trees(error, (captured_tree,))
            raise
        if error.effect != "none" or not component_failure:
            raise
        return None, observation_gap(name, error)
