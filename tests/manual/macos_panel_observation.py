# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the ordinary panel's request hook and realtime sampler on one disposable window.

The fixture supplies the selected window identity to the ordinary Agent hook.
Exercise the panel session and real SDK without starting a model or using a second checkout.
"""

import asyncio
import base64
import json
import sys
import time
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock, patch

import computer_use
from computer_use import Computer
from computer_use.diagnostics import set_diagnostic_handler
from computer_use.session.results import display_read_results
from macos_shared_observation import Metrics, check_target, fixture, read_state, target
from PIL import Image, ImageChops

from computer_use_agent.cli import live, panel_session
from computer_use_agent.live.observation import RequestImages
from computer_use_agent.live.vision import FrameSampler, WindowSource

APP = "BackgroundKeyboardProbe"


def changed(before, after):
    """Inspect the text band separately from the title and the bottom ruler."""
    with Image.open(BytesIO(before)) as first, Image.open(BytesIO(after)) as last:
        assert first.size == last.size
        width, height = first.size
        delta = ImageChops.difference(first.convert("RGB"), last.convert("RGB"))
        crop = delta.crop((0, height // 10, width // 2, height // 2))
        assert max(pair[1] for pair in crop.getextrema()) > 40, "editor pixels did not change"


async def project(vision, engine):
    context = object()
    await vision.prepare(context)
    mutate = engine.register_window_mutator.call_args.args[0]
    window = await mutate(context, SimpleNamespace(context_messages=[]))
    parts = (part for message in window.context_messages for part in message.model_dump()["content"])
    images = [
        base64.b64decode(part["image_url"]["url"].split(",", 1)[1], validate=True)
        for part in parts
        if part["type"] == "image_url"
    ]
    for data in images:
        check_target(data)
    vision.sent()
    return images


async def exercise(ordinary, realtime, app, ref, folder, result):
    async def pair(*, after_tool=False):
        projected, frame = await asyncio.gather(ordinary(after_tool), realtime.sample(final=after_tool))
        if frame is not None:
            check_target(frame.jpeg)
            realtime.cursor.sent(frame.key)
        result["deliveries"].append([len(projected), int(frame is not None)])
        return projected, frame

    (first,), opening = await pair()
    await asyncio.sleep(1.05)
    extra, interim = await pair()
    if interim:
        with Image.open(BytesIO(opening.jpeg)) as left, Image.open(BytesIO(interim.jpeg)) as right:
            result["startup_size"] = [left.size, right.size]
            if left.size == right.size:
                result["startup_diff"] = ImageChops.difference(left.convert("RGB"), right.convert("RGB")).getbbox()
        result["startup_dirty"] = getattr(getattr(getattr(interim, "source", None), "_source", None), "dirty", None)
    if interim or extra:
        # The first frame can precede macOS drawing its sharing controls.
        # Count a title-bar redraw separately, only if the delivered pixels really changed.
        assert interim and len(extra) == 1 and result.get("startup_diff"), "same pixels delivered twice"
        assert result["startup_diff"][3] <= opening.size[1] // 4, "unexpected content change during startup"
        await asyncio.sleep(1.05)
        assert await pair() == ([], None), "settled window was sent again"
    await asyncio.to_thread(app.type_text, "OBSERVE", window=ref)
    started = time.monotonic()
    (last,), final = await pair(after_tool=True)
    result["post_write_ms"] = round(1000 * (time.monotonic() - started), 2)
    changed(first, last)
    changed(opening.jpeg, final.jpeg)
    state = await asyncio.to_thread(read_state, folder, lambda s: "OBSERVE" in s["models"]["target"]["text"])
    assert state["models"]["target"]["text"].count("OBSERVE") == 1
    assert "OBSERVE" not in state["models"]["sibling"]["text"]
    result["write"] = "confirmed"
    # A read-only tool also has a post-tool boundary, but does not change the editor.
    await asyncio.to_thread(app.read, window=ref, view="tree")
    assert await pair(after_tool=True) == ([], None), "confirming unchanged pixels duplicated the image"
    return final


async def verify(computer, folder, title, result, metrics):
    events = []
    engine = Mock()
    vision = RequestImages()
    agent = SimpleNamespace(request_images=vision)
    app, ref, identity = target(computer, title)
    assert identity
    metrics.primary = identity[1]
    source = WindowSource(computer, APP, title, native_identity=identity)
    realtime = FrameSampler(source, fps=1)
    session = panel_session.Session(agent, Mock(), report=events.append)
    errors = []

    async def stream(request):
        async def ordinary(after_tool):
            if after_tool:
                vision.after_tool()
            return await project(vision, engine)

        try:
            assert request["query"] == "probe"
            async with vision.observe(engine, session.revision, (APP, title, identity), events.append):
                final = await exercise(ordinary, realtime, app, ref, folder, result)
                # Compare only the versions. Do not print either shared memory name.
                result["same_version"] = vision._sampler.cursor.delivered[-1] == final.content_version
                assert result["same_version"]
        except Exception as error:  # noqa: BLE001 - the panel sanitizes failures, preserve the test failure here
            errors.append(error)
        yield SimpleNamespace(type="answer", payload={"content": "done"})

    agent.stream = stream
    try:
        await source.pin()
        await live._normal_command(session, {"type": "text", "text": "probe"})
        await session.worker
        if errors:
            raise errors[0]
        redraws = int(bool(result.get("startup_diff")))
        assert sum(e.get("sent") is True for e in events) == 2 + redraws
        assert result["deliveries"] == [[1, 1]] * (1 + redraws) + [[0, 0], [1, 1], [0, 0]]
        # The sole reader must still receive a real edit after its peer has closed.
        (folder / "change").write_text("paint")
        await asyncio.to_thread(read_state, folder, lambda s: s["revision"] == 1)
        await asyncio.sleep(1.05)
        survivor = await realtime.sample(final=True)
        assert survivor is not None
        check_target(survivor.jpeg)
        result["peer_exit_refresh"] = True
    finally:
        await session.close()
        await source.close()


def main():
    metrics = Metrics()
    result = {"panel": live.__file__, "sdk": computer_use.__file__, "deliveries": [], "events": metrics.events}
    save = Image.Image.save

    def count_jpeg(image, fp, format=None, **kwargs):
        if format and format.lower() == "jpeg":
            metrics.events["pil_jpeg"] += 1
        return save(image, fp, format, **kwargs)

    with fixture() as (folder, title), display_read_results(lambda _: None):
        set_diagnostic_handler(metrics.record)
        try:
            with Computer(allow_global_input=False) as computer, patch.object(Image.Image, "save", count_jpeg):
                asyncio.run(verify(computer, folder, title, result, metrics))
        finally:
            set_diagnostic_handler(None)
            result["driver"] = metrics.path
            sys.stdout.write(json.dumps(result) + "\n")


if __name__ == "__main__":
    main()
