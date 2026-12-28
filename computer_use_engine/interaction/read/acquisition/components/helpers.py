# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import replace
from typing import TYPE_CHECKING, cast

from computer_use.interaction.read.acquisition.components.model import ComponentLease
from computer_use.interaction.read.acquisition.components.support import ObservationGap, catalogue_options
from computer_use.interaction.read.acquisition.facts.refresh import prepare_application
from computer_use.protocol.captures import capture_metadata

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable
    from contextlib import AbstractAsyncContextManager

    from computer_use.interaction.read.acquisition.components.model import ComponentRequest
    from computer_use.interaction.read.acquisition.images.capture import WindowImage
    from computer_use.interaction.read.app import NativeAppReader
    from computer_use.pipeline.core import Control


def image_notes(image: WindowImage | None) -> tuple[ObservationGap, ...]:
    """Convert screenshot stop reasons into image observation gaps.

    Args:
        image: Captured pixels and their original coordinate/identity metadata, when available.
    """
    if image is None:
        return ()
    return tuple(
        ObservationGap(
            "image",
            "observation_incomplete",
            reason,
        )
        for reason in capture_metadata(image.image).get("stopReasons", ())
    )


def native_lease(
    services: NativeAppReader,
) -> Callable[[ComponentRequest, Control], AbstractAsyncContextManager[ComponentLease]]:
    """Open the component request's native operation under the original call budget.

    Args:
        services: Existing read services and their narrow native/reference dependencies.
    """

    @asynccontextmanager
    async def factory(request: ComponentRequest, control: Control) -> AsyncIterator[ComponentLease]:
        target = replace(request.target, node=None, capture=None)
        await prepare_application(services.port, request, control.remaining)
        async with services.port.calls.operation(
            target, cast("Callable[[], int]", control.remaining),
            **catalogue_options(
                services.port, request.include_image and request.include_tree and target.root_window is not None,
            ),
        ) as read:
            yield ComponentLease(request, read)

    return factory
