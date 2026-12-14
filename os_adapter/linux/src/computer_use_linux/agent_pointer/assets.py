# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The wheel carries the same artwork as the native backends. Editable builds read it in place."""

import json
from importlib.resources import files
from pathlib import Path

_assets = files("computer_use_linux").joinpath("agent-pointer")
if not _assets.is_dir():
    _assets = Path(__file__).resolve().parents[4] / "assets/agent-pointer"
RULES = json.loads(_assets.joinpath("roles.json").read_text(encoding="utf-8"))


def glyph(role):
    return _assets.joinpath("glyphs", role + ".png").read_bytes()


SVG = _assets.joinpath("cursor.svg").read_text(encoding="utf-8")
MOTION = json.loads(_assets.joinpath("motion.json").read_text(encoding="utf-8"))
