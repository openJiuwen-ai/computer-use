# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Read a detail from a shared observation without acquiring or targeting another image."""

from computer_use.frames.output import render_image

from ..live.vision import MODEL_IMAGE, Frame
from .session import ToolSpec

INSPECT = ToolSpec(
    "inspect_region",
    "Zoom small text in the last full shared frame. Call alone. Box [left,top,right,bottom] in 0..1000.",
    {
        "type": "object",
        "properties": {"box": {"type": "array", "items": {"type": "integer"}}},
        "required": ["box"],
        "additionalProperties": False,
    },
)


def detail_image(frame: Frame, arguments: dict) -> bytes | None:
    box = arguments.get("box")
    if set(arguments) != {"box"} or not isinstance(box, list) or len(box) != 4:
        return None
    if not all(isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 1000 for v in box):
        return None
    left, top, right, bottom = box
    if left >= right or top >= bottom:
        return None
    return render_image(frame.source or frame.jpeg, MODEL_IMAGE, crop=tuple(box)).data
