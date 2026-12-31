"""Share pixel sampling across waits and decisions without recording intermediate observations."""

import asyncio
import re
import time
from io import BytesIO

from PIL import Image

from .stability import AREA, LIMIT, SIZE, Stability, changes


def thumbnail(image):
    if getattr(image, "thumbnail_rgb", None):
        return Image.frombytes("RGB", SIZE, image.thumbnail_rgb)
    if getattr(image, "pixels", None):
        raw = Image.frombytes("RGB", (image.width, image.height), image.pixels, "raw", "BGRX")
        return raw.resize(SIZE, Image.Resampling.BOX)
    with Image.open(BytesIO(image.jpeg)) as original:
        return original.convert("RGB").resize(SIZE, Image.Resampling.BOX)


def sample(port, last):
    image = port.latest_image()
    stamp = getattr(image, "confirmed_at", None)
    if stamp is not None and stamp == last:
        return stamp, None
    return stamp, thumbnail(image)


async def monitor(port, state, clock, *, continuous=False):
    stamp = None
    while not state.result(clock(), continuous=continuous):
        start = clock()
        stamp, rgb = await asyncio.to_thread(sample, port, stamp)
        now = clock()
        if rgb is not None:
            confirmed = now if stamp is None else now - (time.time() - stamp) * 1000
            state.image(rgb, confirmed, now)
            if state.result(now, continuous=continuous):
                return
        period = 60 if stamp is None else 30
        if continuous:
            period = 100
        await asyncio.sleep(max(0.005, (period - clock() + start) / 1000))


async def changed(port, frame, clock, *, final=False):
    if not callable(getattr(port, "latest_image", None)):
        return False
    if frame.view.image is None:
        # Skip passive sampling, but require a fresh frame before sending input.
        return final
    base = thumbnail(frame.view.image)
    if final:
        _, current = await asyncio.to_thread(sample, port, None)
        diff = changes(base.convert("L"), current.convert("L"))
        return sum(diff.tobytes()) >= 0.001 * AREA
    start = clock()
    state = Stability(start)
    state.image(base, start - 1, start - 1)
    await monitor(port, state, clock, continuous=True)
    diff = changes(state.base, state.previous)
    return True if sum(diff.tobytes()) >= 0.02 * AREA else "pending"


_WEB = re.compile(r"(?im)(?:\b(?:root|ax)?web\s*area\b|(?:^|\|)\s*(?:region:\s*)?\d+ (?:document|link)\b)")


def loading_guard(ui, batch):
    """Keep the loading grace for web content, unknown views and changes of application."""
    tree = ui.get("tree") or ""
    return (
        not batch
        or not tree.strip()
        or ui.get("accessibility") == "unavailable"
        or any(c["op"] == "open" for c in batch)
        or bool(_WEB.search(tree))
    )


def local_input(cmd):
    op = cmd["op"]
    if op == "type":
        return not any(c in cmd["text"] for c in "\r\n")
    return (
        op in {"scroll", "select"}
        or op == "key"
        and cmd["key"].lower()
        in {
            "page_up",
            "page_down",
            "pageup",
            "pagedown",
            "pgup",
            "pgdn",
            "pgdown",
            "cmd+a",
            "ctrl+a",
            "super+a",
            "meta+a",
        }
    )


async def settle(actions, call, frame):
    trace = actions.journal.trace
    began = trace.now()
    # A standalone wait includes time since the observation. A new input in
    # this batch invalidates that older clock, even when the image is unchanged.
    anchor = frame.observed_ms if frame.observed_ms is not None else began
    last = next((e for e in reversed(trace.log["events"]) if e["kind"] == "dispatch"), None)
    if last is not None:
        anchor = max(anchor, last["end"])
    batch = [e["command"] for e in trace.log["events"] if e["kind"] == "dispatch" and e["call"] == call]
    local = bool(batch) and all(map(local_input, batch))
    ui = {} if local else frame.view.state()
    guard = not local and loading_guard(ui, batch)
    state = Stability(anchor, local=local, guard=guard)
    if frame.view.image is not None:
        state.image(thumbnail(frame.view.image), anchor - 1, anchor - 1)
    timeout = max(0.0, (anchor + LIMIT - trace.now()) / 1000)
    if timeout:
        try:
            await asyncio.wait_for(monitor(actions.port, state, trace.now), timeout)
        except TimeoutError:
            if trace.now() < anchor + LIMIT:
                raise
    end = trace.now()
    reason = state.result(end) or "unknown"
    trace.event(
        "stability",
        call=call,
        frame=frame.seq,
        anchor_ms=anchor,
        began_ms=began,
        elapsed_ms=end - began,
        result=reason,
        local=local,
        displaced=state.displaced,
        frames=state.frames,
        reads=0,
        loading_guard=state.guard,
        changed_ms=state.changed,
        motion_ms=state.motion,
        confirmed_ms=state.confirmed,
    )
    return {"result": reason, "elapsed_ms": round(end - began), "anchor_ms": anchor}
