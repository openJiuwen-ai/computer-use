# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Local observation gaps must not hide lost sessions or uncertain cleanup."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from computer_use.errors import ComputerUseError
from computer_use.protocol.session import NativeCaptureAccessUnavailable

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


def observation_gap(component: str, error: ComputerUseError) -> ObservationGap:
    return ObservationGap(component, error.code, error.detail, isinstance(error, NativeCaptureAccessUnavailable))


def expired_image_trees(error):
    """Completed text sources attached to the original read failure, without live bindings."""
    return getattr(error, "_expired_image_trees", None)


def retain_expired_image_trees(error, trees):
    if isinstance(error, TimeoutError) or (
        isinstance(error, ComputerUseError) and error.effect == "none"
        and error.code in ("execution_failed", "observation_incomplete", "deadline_exceeded", "connection")
    ):
        # Keep the original failure, including any later native cleanup evidence.
        error._expired_image_trees = tuple(trees) + (expired_image_trees(error) or ())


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
        local_failure = (name == "image" and isinstance(error, NativeCaptureAccessUnavailable)) or error.code in (
            "observation_incomplete", "execution_failed", "stale_target", "snapshot_expired", "unsupported_operation",
        )
        if port.connection.session_identity != generation or port.calls.retired:
            if name == "image" and captured_tree is not None:
                retain_expired_image_trees(error, (captured_tree,))
            raise
        if error.effect != "none" or not local_failure:
            raise
        return None, observation_gap(name, error)
