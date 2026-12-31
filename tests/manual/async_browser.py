# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Local integration check. Real headless CDP, synthetic desktop and scripted model."""

import asyncio
import json
import logging
import sys
from functools import partial
from pathlib import Path
from unittest.mock import patch

import httpx

from computer_use.browser.worker import BrowserWorker
from computer_use_agent.async_agent import AsyncAgent
from computer_use_browser.backends.cdp.transport import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "computer_use_agent/async_agent/tests"))
from fixtures_async import Screen, stream

_LOG = logging.getLogger(__name__)


async def serve(reader, writer, *, events=None, independent=False):
    try:
        request = await reader.readuntil(b"\r\n\r\n")
    except asyncio.IncompleteReadError:  # Chrome can abandon a speculative connection.
        writer.close()
        return
    page = b"""<!doctype html><title>Items</title><button onclick="document.querySelector('td').textContent='Done'">
        Confirm</button><table><tr><th>Status</th></tr><tr><td>Pending</td></tr></table>"""
    if events:
        if independent:
            page = page.replace(b"<button", b"<article><button").replace(b"</button>", b"</button></article>")
        page += b"""<script>
            (async () => {
                for (const name of ['Ready', 'Verified']) {
                    await fetch('/' + name);
                    document.querySelector('table').dataset.noise = name;
                    await new Promise(resolve => setTimeout(resolve, 250));
                    const cell = document.querySelector('td');
                    cell.textContent = 'Loading';
                    await new Promise(resolve => setTimeout(resolve, 15));
                    cell.textContent = name;
                }
            })()
        </script>"""
        for name, event in events.items():
            if request.startswith(f"GET /{name} ".encode()):
                await event.wait()
                page = b"ok"
    writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n\r\n" + page)
    await writer.drain()
    writer.close()


async def main(independent=False):
    screen = Screen()
    events = {name: asyncio.Event() for name in ("Ready", "Verified")}
    server = await asyncio.start_server(partial(serve, events=events, independent=independent), "127.0.0.1", 0)
    url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}/"
    step = 0
    calls = []
    decisions = []
    send = Session.send

    async def count(self, method, params=None):
        if method.startswith("Accessibility."):
            calls.append((step, method))
        return await send(self, method, params)

    async def model(request):
        nonlocal step
        messages = json.loads(request.content)["messages"]
        if "HELP" in messages[0]["content"]:
            return stream("OK")
        current = json.loads(messages[-1]["content"][-1]["text"])["界面"]
        decisions.append(current)
        step += 1
        if independent and step == 3:
            # No repeat inference was needed. The original click already produced a receipt.
            assert "Done" in current["browser_action"]["scene"]["value"]["text"]
            step = 4
        if step == 1:
            action = {"kind": "navigate", "url": url}
        elif step == 7:
            assert "button West" in current["tree"]
            return stream("click 2")
        elif step == 8:
            return stream("done Done")
        else:
            result = current["browser_action"]
            assert result["status"] == "ok", result
            if step in (2, 5):
                if step == 2:
                    assert "Pending" in result["scene"]["value"]["text"]
                    events["Ready"].set()
                else:
                    assert "Done" in str(result["value"]["records"])
                    events["Verified"].set()
                # Content-only updates should finish inference but suppress stale actions and answers.
                await asyncio.sleep(0.65)
                if step == 5:
                    return stream("done obsolete")
                old = result["scene"]["value"]["snapshotId"]
                action = {"kind": "click", "target": {"by": "ref", "snapshotId": old, "ref": "e1"}}
            elif step == 3:
                view = result["value"]
                assert "Ready" in view["text"], view
                assert "[e1] button Confirm" in view["text"]
                action = {"kind": "click", "target": {"by": "ref", "snapshotId": view["snapshotId"], "ref": "e1"}}
            elif step == 4:
                assert "Done" in result["scene"]["value"]["text"]
                action = {"kind": "snapshot", "domWatch": "records"}
            else:
                assert "Verified" in str(result["value"]["records"])
                assert result["value"]["patch"]
                return stream("desktop")
        return stream("browser_action " + json.dumps(action))

    agent = AsyncAgent(
        scope="desktop", provider="custom", model="offline", base_url="http://localhost/v1",
        runtime_factory=lambda *a, **kw: screen,
    )
    agent.web.worker = BrowserWorker(backend="cdp", headless=True)
    async with server:
        try:
            with (
                patch.object(Session, "send", count),
                patch("computer_use_agent.async_agent.agent.client", lambda *args: httpx.AsyncClient(
                    transport=httpx.MockTransport(model)
                )),
            ):
                result = await agent.run("Confirm the page status, then click West on the desktop")
            assert result["answer"] == "Done" and screen.sent == ["click 2"]
            assert result["issued"] == 3  # navigate, one current click, desktop click
            assert len(decisions) == (7 if independent else 8)
            assert len(screen.frames) == 3 and not calls, calls
            _LOG.info("independent=%s decisions=%d", independent, len(decisions))
            _LOG.info("Desktop -> Chrome -> records -> desktop %s %s desktop observations", calls, len(screen.frames))
        finally:
            await agent.aclose()


if __name__ == "__main__":
    logging.basicConfig()
    _LOG.setLevel(logging.INFO)
    asyncio.run(main())
    asyncio.run(main(independent=True))
