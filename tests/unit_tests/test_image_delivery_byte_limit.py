# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One delivered image is bounded in encoded bytes independently of the call budget."""

import base64
import io
import os
import random
import unittest
from unittest.mock import patch

import pytest
from computer_use.client.host import (
    set_action_handler,
    set_diagnostic_handler,
    set_execution_guard,
    set_observation_handler,
    set_preview_handler,
    set_text_page_handler,
)
from computer_use.protocol.png import PNG, png_size
from computer_use.session import images
from computer_use_mcp.image_delivery import (
    DEFAULT_IMAGE_BYTE_LIMIT,
    IMAGE_BYTE_LIMIT_ENV,
    image_byte_limit,
    prepare_image,
)
from computer_use_mcp.output import OutputBuffer
from computer_use_mcp.runtime import Runtime
from PIL import Image

WIRE_LIMIT = OutputBuffer.BYTE_LIMIT - 2 * OutputBuffer.TEXT_LIMIT
SIZE = 1024, 1024


def noise_png(size=SIZE):
    """Noise in every pixel keeps the PNG large while its dimensions pass the size limits."""
    pixels = random.Random(0).randbytes(size[0] * size[1] * 3)
    buffer = io.BytesIO()
    Image.frombytes("RGB", size, pixels).save(buffer, "PNG")
    return PNG(buffer.getvalue())


def base64_bytes(png):
    return 4 * ((len(png) + 2) // 3)


def mean_channel(png):
    with Image.open(io.BytesIO(png)) as frame:
        return sum(frame.convert("RGB").resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))) / 3


def test_image_byte_limit_defaults_and_reads_the_host_setting():
    with patch.dict(os.environ):
        os.environ.pop(IMAGE_BYTE_LIMIT_ENV, None)
        assert image_byte_limit() == DEFAULT_IMAGE_BYTE_LIMIT == 1024 * 1024
    with patch.dict(os.environ, {IMAGE_BYTE_LIMIT_ENV: "300000"}):
        assert image_byte_limit() == 300000
    for entry in ("", "abc", "0", "-5"):
        with patch.dict(os.environ, {IMAGE_BYTE_LIMIT_ENV: entry}):
            assert image_byte_limit() == DEFAULT_IMAGE_BYTE_LIMIT, entry


def test_noise_image_within_the_cap_is_delivered_unchanged():
    png = noise_png()
    assert base64_bytes(png) < WIRE_LIMIT
    with patch.dict(os.environ, {IMAGE_BYTE_LIMIT_ENV: str(base64_bytes(png))}):
        delivered = prepare_image(png)
    assert delivered.png == png
    assert delivered.coordinates.delivered_size == SIZE


def test_noise_image_over_the_cap_is_reduced_to_fit_it():
    png = noise_png()
    # The frame passes the dimension limits and the call budget; only the per-image cap binds.
    assert base64_bytes(png) < WIRE_LIMIT
    cap = 200_000
    with patch.dict(os.environ, {IMAGE_BYTE_LIMIT_ENV: str(cap)}):
        delivered = prepare_image(png)
    assert delivered.base64_bytes <= cap
    assert delivered.coordinates.source_size == SIZE
    width, height = delivered.coordinates.delivered_size
    assert 0 < max(width, height) < max(SIZE)
    assert (png_size(delivered.png)["width"], png_size(delivered.png)["height"]) == (width, height)
    # The reduced frame still shows the same picture and its pixels map back onto the source.
    assert abs(mean_channel(delivered.png) - mean_channel(png)) < 4
    x, y = delivered.coordinates.source_point((width - 0.5, height - 0.5))
    assert SIZE[0] - SIZE[0] / width < x <= SIZE[0]
    assert SIZE[1] - SIZE[1] / height < y <= SIZE[1]


def test_default_cap_bounds_a_noise_image_that_fits_the_call_budget():
    png = noise_png()
    assert DEFAULT_IMAGE_BYTE_LIMIT < base64_bytes(png) < WIRE_LIMIT
    with patch.dict(os.environ):
        os.environ.pop(IMAGE_BYTE_LIMIT_ENV, None)
        delivered = prepare_image(png)
    assert delivered.base64_bytes <= DEFAULT_IMAGE_BYTE_LIMIT
    assert max(delivered.coordinates.delivered_size) < max(SIZE)


def test_the_call_budget_still_bounds_an_image_below_a_larger_cap():
    buffer = io.BytesIO()
    Image.new("RGB", (1536, 1536), "black").save(buffer, "PNG", compress_level=0)
    png = PNG(buffer.getvalue())
    assert base64_bytes(png) > WIRE_LIMIT
    with patch.dict(os.environ, {IMAGE_BYTE_LIMIT_ENV: str(4 * OutputBuffer.BYTE_LIMIT)}):
        delivered = prepare_image(png)
    assert delivered.base64_bytes <= WIRE_LIMIT


def test_image_that_cannot_fit_the_cap_raises_a_readable_error():
    cap = 64  # Smaller than the smallest encodable PNG, so no reduction can fit.
    limit = rf"Output limit reached \({cap} Base64 bytes for one image\)"
    with patch.dict(os.environ, {IMAGE_BYTE_LIMIT_ENV: str(cap)}), pytest.raises(RuntimeError, match=limit):
        prepare_image(noise_png())


class RuntimeDeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.addCleanup(setattr, images, "_delivery_required", images.image_delivery_required())
        self.events = []
        self.runtime = Runtime(self.events.append, computer_factory=object)

    async def asyncTearDown(self):
        await self.runtime.close()
        for setter in (
            set_action_handler,
            set_diagnostic_handler,
            set_execution_guard,
            set_observation_handler,
            set_preview_handler,
            set_text_page_handler,
        ):
            setter(None)

    async def test_delivered_image_respects_the_configured_cap(self):
        self.runtime.task_namespace["noisy"] = noise_png()
        cap = 200_000
        with patch.dict(os.environ, {IMAGE_BYTE_LIMIT_ENV: str(cap)}):
            result = await self.runtime.execute({"executionId": 1, "code": "print_image(noisy)"})
        self.assertFalse(result.get("isError"), result)
        (frame,) = [block for block in result["content"] if block["type"] == "image"]
        self.assertLessEqual(len(frame["data"]), cap)
        with Image.open(io.BytesIO(base64.b64decode(frame["data"]))) as image:
            self.assertLess(max(image.size), max(SIZE))
