# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Route browser actions on the same host operation boundary as native input."""

from computer_use.interaction.requests import BrowserAction
from computer_use.pipeline import Contract, Effect
from computer_use.pipeline.core import Node


class BrowserPipeline(Node):
    def __init__(self):
        self.children = ()
        super().__init__(
            "BrowserAction", Contract(BrowserAction, dict, {Effect.QUERY, Effect.DISPATCH, Effect.RESOURCE})
        )

    async def _arun(self, request, control):
        return await request.session.execute(request.action, request.receipt)

    def _run(self, value, control):
        raise TypeError("Browser input requires arun()")
