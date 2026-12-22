# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import base64
import io

import pytest
from PIL import Image

from computer_use_agent.live.vision import encode_jpeg


def png(size=(120, 80), color="red"):
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "PNG", icc_profile=b"private profile")
    return out.getvalue()


@pytest.mark.parametrize("size", [(3000, 1800), (1350, 2400), (1600, 1600), (120, 80)])
def test_jpeg_respects_both_edges_without_upscaling_or_private_metadata(size):
    encoded = encode_jpeg(png(size))
    with Image.open(io.BytesIO(encoded)) as image:
        assert image.format == "JPEG"
        assert "icc_profile" not in image.info
        width, height = image.size
        assert max(image.size) <= 1920 and min(image.size) <= 1080
        assert width <= size[0] and height <= size[1]
        assert width / height == pytest.approx(size[0] / size[1], abs=0.002)
        if size == (120, 80):
            assert image.size == size


def test_transparent_pixels_do_not_expose_hidden_colors():
    out = io.BytesIO()
    Image.new("RGBA", (32, 32), (255, 0, 0, 0)).save(out, "PNG")
    with Image.open(io.BytesIO(encode_jpeg(out.getvalue()))) as image:
        assert image.getpixel((16, 16)) == (255, 255, 255)


def test_noisy_image_fits_the_base64_wire_budget():
    out = io.BytesIO()
    Image.effect_noise((1920, 1080), 120).save(out, "PNG")
    encoded = encode_jpeg(out.getvalue())
    assert len(base64.b64encode(encoded)) <= 256 * 1024
    with Image.open(io.BytesIO(encoded)) as image:
        image.load()
        assert image.width / image.height == pytest.approx(16 / 9, abs=0.005)
