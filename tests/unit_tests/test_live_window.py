# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from computer_use_agent.live.window import Window


@pytest.mark.parametrize(
    "prefix",
    [
        "Window 2, App: 'viewer'.",
        'App: "viewer".\nScope: Window 2 and confirmed descendants\nWindow 2: (main, current); window=2',
    ],
)
def test_control_binding_survives_scope_header(prefix):
    def details(*, element, length):
        extent = (100, 100, 960, 672) if element == 0 else (170, 210, 50, 32)
        fields = dict(zip(("x", "y", "width", "height"), extent, strict=True))
        data = json.dumps({"space": "macos:screen", "valid": True, **fields})
        return SimpleNamespace(text='"geometry.bounds": ' + data)

    app, frames = Mock(), Mock()
    frames.current.return_value = SimpleNamespace(digest="abc", pixels=SimpleNamespace(size=(960, 640)))
    app.read.return_value = SimpleNamespace(
        text=prefix + "\n0 standard window Demo\n    7 [ ] toggle button (collapsed) 日本, Minimum: 0"
        "\nInterface source 1: (parent=0); window=3 (unclassified)\n  9 button Other",
        screenshot=b"png",
        read_details=details,
    )
    window = Window(app, frames)
    window.ref = 2
    window.refresh()
    assert list(window.controls) == ["日本"]
    assert window.controls["日本"].center == (95, 94)
    window.ref = 3
    with pytest.raises(RuntimeError):
        window.refresh()


def test_chinese_accessibility_role_and_checked_state():
    from computer_use_agent.live.window import _CONTROL

    line = "14 [ ] 开关按钮 (collapsed) 美国, Minimum: 0 | 16 [x] 开关按钮 (collapsed) 日本, Minimum: 0"
    assert _CONTROL.findall(line) == [("14", " ", "美国"), ("16", "x", "日本")]


def test_read_only_view_is_observable_and_replaces_stale_buttons():
    app, frames = Mock(), Mock()
    sample = SimpleNamespace(digest="result", pixels=SimpleNamespace(size=(960, 640)))
    frames.current.return_value = sample
    app.read.return_value = SimpleNamespace(
        text="Window 2: (main, current)\n0 standard window Report\n  2 text Result",
        screenshot=b"png",
        read_details=lambda **_: SimpleNamespace(
            text='"geometry.bounds": {"space": "macos:screen", "valid": true, "x":0,"y":1,"width":960,"height":672}'
        ),
    )
    window = Window(app, frames)
    window.controls = {"Previous": Mock()}
    assert window.refresh() == sample
    assert window.controls == {}
    frames.current.side_effect = [sample, SimpleNamespace(digest="different")] * 2
    with pytest.raises(RuntimeError):
        window.refresh()


def test_focused_button_keeps_its_name():
    from computer_use_agent.live.window import _CONTROL

    assert _CONTROL.findall('40 button (collapsed, reports focus) 退出预览, Value: ""') == [("40", "", "退出预览")]


def test_pending_render_during_correction_refreshes_without_second_write():
    app, frames = Mock(), Mock()
    start = SimpleNamespace(digest="initial", pixels=SimpleNamespace(size=(960, 640)))
    fresh = SimpleNamespace(digest="new", pixels=start.pixels)
    frames.current.side_effect = [start, fresh, fresh, fresh]
    app.read.return_value = SimpleNamespace(
        text="Window 2: (main, current)\n0 standard window Report\n  2 text Result",
        screenshot=b"png",
        read_details=lambda **_: SimpleNamespace(
            text='"geometry.bounds": {"space": "macos:screen", "valid": true, "x":0,"y":1,"width":960,"height":672}'
        ),
    )
    win = Window(app, frames)
    assert win.refresh() is fresh
    assert app.read.call_count == 2
    app.click.assert_not_called()
