# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Synchronous desktop short commands and their incremental parser."""

from .executor import CommandExecutor
from .protocol import Command, DataRef, Parser, Target
from .session import CommandSession, steps

__all__ = ["Command", "CommandExecutor", "CommandSession", "DataRef", "Parser", "Target", "steps"]
