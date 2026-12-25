# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""SDK rendering belongs to a particular immutable observation."""

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import pytest
from computer_use.frames import output
from computer_use.frames.stream import Frame
from PIL import Image


def _frame():
    return Frame("ring:1", 1, 1, True, "window", 9, 6, 60, 40, (0, 0), (1, 1), (), b"\0\0\xff\xff" * 2400)


def test_one_conversion_per_content_and_spec(monkeypatch):
    frame = _frame()
    attempts = []
    save = Image.Image.save

    def record(self, *args, **kwargs):
        attempts.append(self.size)
        return save(self, *args, **kwargs)

    monkeypatch.setattr(Image.Image, "save", record)
    spec = output.ImageSpec(format="jpeg", max_size=(30, 30))
    with ThreadPoolExecutor(max_workers=4) as pool:
        renders = list(pool.map(lambda _: output.render_frame(frame, spec), range(8)))
    assert attempts == [(30, 20)]
    assert all(r.data == renders[0].data for r in renders)
    assert renders[0].mapping.source_point((15, 10)) == (30, 20)
    large = output.render_frame(frame, output.ImageSpec())
    assert large.size == (60, 40)
    assert large.content_version == renders[0].content_version
    assert attempts == [(30, 20), (60, 40)]
    with Image.open(BytesIO(large.data)) as image:
        assert image.convert("RGB").getpixel((10, 10)) == (255, 0, 0)


def test_detail_uses_original_pixels_and_output_rect():
    from dataclasses import replace

    frame = _frame()
    small = replace(output.render_frame(frame, output.ImageSpec(max_size=(6, 4))), window_size=(30, 20))
    detail = output.render_image(small, output.ImageSpec(), crop=(500, 0, 1000, 500))
    assert detail.size == (30, 20)
    assert detail.source_rect == (30, 0, 60, 20)
    assert detail.source_size == (60, 40)
    assert detail.source_point((1, 2)) == (31, 2)
    assert detail.window_size == small.window_size
    assert detail.metadata.source == "stream"
    assert detail.metadata.frame_id == small.metadata.frame_id == frame.frame_id
    assert detail.metadata.source_point((1, 2)) == detail.source_point((1, 2))
    assert detail.metadata.output_size == detail.size
    assert detail.metadata.source_rect == detail.source_rect


def test_packed_budget_and_integrity():
    raw = BytesIO()
    Image.effect_noise((680, 991), 40).save(raw, format="PNG")
    spec = output.ImageSpec(format="jpeg", max_size=(600, 300), max_bytes=7000, orient=True)
    result = output.render_image(raw.getvalue(), spec)
    assert len(result.data) <= 7000
    assert result.size[0] <= 300 and result.size[1] <= 600
    assert output.verify_image(result.data, output.image_version(result.data))
    assert not output.verify_image(b"different", output.image_version(result.data))
    with pytest.raises(ValueError):
        output.render_image(raw.getvalue(), output.ImageSpec(format="jpeg", max_bytes=1))


def test_held_frame_never_contacts_another_session(monkeypatch):
    import asyncio
    from dataclasses import replace
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from computer_use.client import computer

    request = AsyncMock(return_value={})
    transport = SimpleNamespace(session_identity="old", request=request)
    executor = SimpleNamespace(run=lambda operation: asyncio.run(operation()))
    monkeypatch.setattr(computer, "executor_for_controller", lambda _: executor)
    renderer = output.native_renderer(SimpleNamespace(transport=transport), "retired")
    frame = replace(_frame(), _renderer=renderer)
    transport.session_identity = "new"
    result = frame.render(output.ImageSpec())
    request.assert_not_awaited()
    with Image.open(BytesIO(result.data)) as image:
        assert image.convert("RGB").getpixel((10, 10)) == (255, 0, 0)


def test_retained_pixels_and_rendering_reused_for_same_version_after_move():
    from dataclasses import replace
    from unittest.mock import Mock

    from computer_use.frames.ring import _Content

    renderer = Mock(return_value=None)
    first = replace(_frame(), _renderer=renderer, _content_key=_Content())
    moved = replace(first, origin=(47, 15))
    spec = output.ImageSpec(format="jpeg")
    assert moved.render(spec).data is first.render(spec).data
    assert moved.screen_point(2, 3) == (49, 18)
    assert renderer.call_count == 1
    other = replace(moved, frame_id="new:1", _content_key=_Content())
    assert other.render(spec).content_version != moved.render(spec).content_version
    assert renderer.call_count == 2
