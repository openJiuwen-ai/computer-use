# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Select an original-address inspection after an optional resolver failed."""

from computer_use.interaction.write.model import ResolutionFrame
from computer_use.pipeline import Contract, Pass


def mode(frame: ResolutionFrame, _: object) -> str:
    return "address" if frame.request.minimum else "normal"


stage = Pass.define(name="resolution_mode", function=mode, contract=Contract(ResolutionFrame, str))
