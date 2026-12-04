# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Bounded model choices over native choice and text generation protocols."""

from .backend import DecisionsConfig
from .client import connect
from .model import DecisionBackend, DecisionQuestion, DecisionRefusal, InvalidChoice

__all__ = ["DecisionBackend", "DecisionQuestion", "DecisionRefusal", "DecisionsConfig", "InvalidChoice", "connect"]
