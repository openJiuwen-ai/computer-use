# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Start one native frame stream and open its local ring."""

import logging

from computer_use.diagnostics import local_failure
from computer_use.frames.ring import FrameRing, new_ring_name
from computer_use.frames.stream import FrameStream

_active = {}


async def watch(controller, *, kind, selector=None, title=None, region=None, fps=60):
    if type(fps) is not int or not 1 <= fps <= 60:
        raise local_failure("fps must be an integer from 1 to 60")
    if region is not None:
        if (
            not isinstance(region, tuple)
            or len(region) != 4
            or any(type(value) is not int for value in region)
            or region[2] < 1
            or region[3] < 1
        ):
            raise local_failure("region must be (x, y, width, height) in pixels")
        kind = "region"
    transport = controller.transport
    if "nativeFrameStreamV1" not in transport.capabilities:
        await transport.connect()
    if "nativeFrameStreamV1" not in transport.capabilities:
        raise local_failure("this desktop cannot publish a live frame stream", "unsupported_operation")
    previous = _active.pop(id(controller), None)
    if previous is not None:
        previous.close()
    name = new_ring_name()
    params = {"action": "start", "kind": kind, "name": name, "fps": fps}
    if selector:
        params["selector"] = selector
    if title:
        params["title"] = title
    if region is not None:
        params["region"] = {"x": region[0], "y": region[1], "width": region[2], "height": region[3]}
    try:
        await transport.request("frameStream", params, {"timeoutMs": 15000})
        ring = FrameRing.open(name)
    except Exception:
        try:
            await transport.request("frameStream", {"action": "stop"}, {"timeoutMs": 5000})
        except Exception:
            logging.getLogger(__name__).debug("frame stream stop after a failed start did not complete", exc_info=True)
        raise

    def stop():
        _active.pop(id(controller), None)
        try:
            controller._executor.run(
                lambda: transport.request("frameStream", {"action": "stop"}, {"timeoutMs": 5000})
            )
        except Exception:
            logging.getLogger(__name__).debug("frame stream stop did not complete", exc_info=True)

    stream = FrameStream(ring, stop)
    _active[id(controller)] = stream
    return stream


def stop_watch(controller):
    stream = _active.pop(id(controller), None)
    if stream is not None:
        stream.close()
