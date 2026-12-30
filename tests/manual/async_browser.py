# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Local integration check. Real headless CDP, synthetic desktop and scripted model."""

import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import patch

import httpx
from computer_use.browser.worker import BrowserWorker

from computer_use_agent.async_agent import AsyncAgent

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "computer_use_agent/async_agent/tests"))
from fixtures_async import Screen, stream  # noqa: E402


async def serve(reader, writer):
    try:
        await reader.readuntil(b"\r\n\r\n")
    except asyncio.IncompleteReadError:  # Chrome can abandon a speculative connection.
        writer.close()
        return
    page = b"""<!doctype html><title>Items</title><button onclick="document.querySelector('td').textContent='Done'">
        Confirm</button><table><tr><th>Status</th></tr><tr><td>Pending</td></tr></table>"""
    writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n\r\n" + page)
    await writer.drain()
    writer.close()


async def main():
    screen = Screen()
    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}/"
    step = 0

    def model(request):
        nonlocal step
        messages = json.loads(request.content)["messages"]
        if "HELP" in messages[0]["content"]:
            return stream("OK")
        current = json.loads(messages[-1]["content"][-1]["text"])["界面"]
        step += 1
        if step == 1:
            action = {"kind": "navigate", "url": url}
        elif step == 6:
            assert "button West" in current["tree"]
            return stream("click 2")
        elif step == 7:
            return stream("done Done")
        else:
            result = current["browser_action"]
            assert result["status"] == "ok", result
            if step == 2:
                action = {"kind": "snapshot"}
            elif step == 3:
                view = result["value"]
                assert "[e1] button Confirm" in view["text"]
                action = {"kind": "click", "target": {"by": "ref", "snapshotId": view["snapshotId"], "ref": "e1"}}
            elif step == 4:
                action = {"kind": "snapshot"}
            else:
                assert "Done" in result["value"]["text"]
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
                patch("computer_use_agent.async_agent.agent.client", lambda *args: httpx.AsyncClient(
                    transport=httpx.MockTransport(model)
                )),
            ):
                result = await agent.run("Confirm the page status, then click West on the desktop")
            assert result["answer"] == "Done" and screen.sent == ["click 2"]
            assert len(screen.frames) == 3
            print("Desktop -> Chrome -> snapshot -> desktop", len(screen.frames), "desktop observations")
        finally:
            await agent.aclose()


if __name__ == "__main__":
    asyncio.run(main())
