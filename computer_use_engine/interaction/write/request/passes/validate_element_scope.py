# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Validate retained element provenance inside the observed write boundary."""

from __future__ import annotations

from typing import TYPE_CHECKING

from computer_use.interaction.query.instances.membership import native_retained_input, retained_window_node
from computer_use.interaction.query.instances.scope import refresh_element_scope
from computer_use.interaction.requests import ExecuteAction
from computer_use.pipeline import Contract, Effect, Pass

if TYPE_CHECKING:
    from computer_use.interaction.controller import SessionController
    from computer_use.pipeline.core import Control


def create(*, controller: SessionController):
    async def validate(request: ExecuteAction, control: Control) -> ExecuteAction:
        """Keep the original snapshot while refreshing only its scope evidence.

        This runs before native input, under the same failure-observation and
        deadline boundary. A closed Window is never rebound to a new one.
        """
        if request.snapshot is not None:
            snapshot = request.snapshot
            retained = (
                request.on_pre_input_directory is None and not request.intent.global_input
                and native_retained_input(controller.transport)
            )
            if retained and snapshot["binding"] == request.target and retained_window_node(request.owner, snapshot):
                # No receiver to select here. Validate provenance locally. The
                # native input query and dispatch each resolve this exact node,
                # its original window and the current modal boundary.
                controller.interfaces.validate_snapshot(request.owner, snapshot, allow_unknown=True)
                return request
            directory = await refresh_element_scope(
                controller, request.owner, (snapshot,), request.target,
                need_accessibility=request.on_pre_input_directory is not None,
            )
            if directory is not None and request.on_pre_input_directory is not None:
                request.on_pre_input_directory(directory)
        return request

    return validate


stage = Pass.factory(
    name="validate_element_scope",
    factory=create,
    contract=Contract(ExecuteAction, ExecuteAction, {Effect.QUERY, Effect.RESOURCE}),
)
