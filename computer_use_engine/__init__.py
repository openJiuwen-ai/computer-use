# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Computer Use SDK: public Python API and cross-platform desktop semantics."""

from .client.computer import App, Computer, DragGesture, Element
from .client.targets import Target
from .client.touch import TouchGesture
from .client.visual import VisualElement
from .errors import ComputerUseError
from .frames import Frame, FrameStream, ImageMetadata, ImageSpec, RenderedImage
from .visual.model import VisualElementInfo, VisualIndex, VisualRef
from .types import (
    ActionResult,
    ActionImpact,
    ActualInputImpact,
    InputAttempt,
    InputProgress,
    InputEffect,
    PreparationImpact,
    AppInfo,
    Button,
    ClickOption,
    Direction,
    DragFeedback,
    DragState,
    ElementMatch,
    ElementPath,
    ElementSelector,
    ElementState,
    Observation,
    ObservationError,
    Point,
    TextPage,
    View,
    WindowCatalogue,
    WindowChoice,
    WindowInfo,
)

__all__ = [
    "ActionResult",
    "ActionImpact",
    "ActualInputImpact",
    "InputAttempt",
    "InputProgress",
    "InputEffect",
    "PreparationImpact",
    "App",
    "AppInfo",
    "Button",
    "ClickOption",
    "Computer",
    "ComputerUseError",
    "Direction",
    "DragGesture",
    "TouchGesture",
    "DragFeedback",
    "DragState",
    "Element",
    "Frame",
    "FrameStream",
    "ImageMetadata",
    "ImageSpec",
    "RenderedImage",
    "ElementMatch",
    "ElementPath",
    "ElementSelector",
    "ElementState",
    "Observation",
    "ObservationError",
    "Point",
    "Target",
    "TextPage",
    "View",
    "VisualElement",
    "VisualElementInfo",
    "VisualIndex",
    "VisualRef",
    "WindowCatalogue",
    "WindowChoice",
    "WindowInfo",
    "__version__",
]

__version__ = "0.0.1"
