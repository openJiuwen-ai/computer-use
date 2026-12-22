# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import io

from PIL import Image

_MAX_JPEG_BYTES = 256 * 1024 // 4 * 3


def _encode(image: Image.Image) -> bytes:
    bounds = (1920, 1080) if image.width >= image.height else (1080, 1920)
    image.thumbnail(bounds, Image.Resampling.LANCZOS)
    if image.has_transparency_data:
        rgba = image.convert("RGBA")
        image = Image.new("RGB", rgba.size, "white")
        image.paste(rgba, mask=rgba.getchannel("A"))
    else:
        image = image.convert("RGB")
    image.info.clear()
    # Keep text sharp at normal resolutions. On noisy captures trade some resolution
    # for quality instead of sending an oversized frame or truncating the JPEG.
    while True:
        for quality in (88, 68):
            output = io.BytesIO()
            image.save(output, format="JPEG", quality=quality)
            if output.tell() <= _MAX_JPEG_BYTES:
                return output.getvalue()
        image.thumbnail(tuple(max(1, edge * 3 // 4) for edge in image.size), Image.Resampling.LANCZOS)


def encode_jpeg(data: bytes) -> bytes:
    """Encode an unannotated image, omitting its source metadata and never upscaling."""
    with Image.open(io.BytesIO(data)) as image:
        return _encode(image)
