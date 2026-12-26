# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Leave window acquisition to the foreground read that will first prepare it."""

from computer_use.interaction.read.app_read.model import ApplicationSelection
from computer_use.interaction.read.model import PURE, PreparedWindow
from computer_use.pipeline import Contract, Pass
from computer_use.pipeline.core import Control


def retain(value: ApplicationSelection, control: Control) -> PreparedWindow:
    """Pass the original binding and receipt without exposing the completed read lease."""
    return PreparedWindow(value.directory, value.selection, value.launch)


stage = Pass.define(
    name="retain_prepared_window",
    function=retain,
    contract=Contract(ApplicationSelection, PreparedWindow, PURE),
)
