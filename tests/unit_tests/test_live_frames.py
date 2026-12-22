# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import io
import threading
import time
from queue import Queue

import pytest
from PIL import Image

from computer_use_agent.live.frames import Frames


def test_receives_latest_pixels_reuses_decode_and_fails_closed():
    messages = Queue()
    changes = Queue()

    def receive():
        data = messages.get()
        if not data:
            raise EOFError
        return time.monotonic(), data

    def send(image):
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        messages.put(buf.getvalue())
        return changes.get(timeout=1)

    frames = Frames(receive, lambda frame, change: changes.put((frame, change)))
    frames.thread.start()
    image = Image.new("RGB", (12, 12), "navy")
    first, _ = send(image)
    second, change = send(image)
    assert second.number == 2 and first.pixels is second.pixels and change is None
    image.putpixel((3, 6), (255, 255, 255))
    third, delta = send(image)
    assert frames.current(changed=second.digest) is third
    assert delta == (3, 6, 4, 7)
    assert third.matches(first, (0, 0, 3, 3))
    with pytest.raises(TimeoutError):
        frames.current(changed=third.digest, timeout=0.01)
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(InterruptedError):
        frames.current(cancel=cancel)
    messages.put(None)
    frames.thread.join(timeout=1)
    with pytest.raises(RuntimeError):
        frames.current()
