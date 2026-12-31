"""Exercise the actual Serial loop against a scripted model and desktop."""

import asyncio
import json
import threading
import unittest
from unittest.mock import patch

import httpx
from fixtures_async import Screen, stream

from computer_use_agent.async_agent import AsyncAgent


class WebTurns(unittest.IsolatedAsyncioTestCase):
    async def test_desktop_web_records_desktop_one_conversation(self):
        screen = Screen()
        pages = []
        inputs = []
        observations = []
        events = []

        class Session:
            def __init__(self, **kwargs):
                pages.append(kwargs["backend"])

            @staticmethod
            def perform(action, **kwargs):
                inputs.append(action)
                return {"status": "ok", "attempts": [], "value": {"records": ["private page content"]}}

            @staticmethod
            def close():
                pages.append("closed")

        replies = iter([
            'browser_action {"kind":"navigate","url":"https://example.org"}',
            'browser_action {"kind":"snapshot","domWatch":"records"}',
            "desktop", "click 2", "done ok",
        ])

        def model(request):
            body = json.loads(request.content)
            if "HELP" in body["messages"][0]["content"]:
                return stream("OK")
            observations.append(body["messages"][-1]["content"])
            return stream(next(replies))

        def connect(*args):
            return httpx.AsyncClient(transport=httpx.MockTransport(model))

        with (
            patch("computer_use_agent.async_agent.agent.client", connect),
            patch("computer_use.browser.BrowserSession", Session),
        ):
            agent = AsyncAgent(
                scope="desktop", api_key="test", runtime_factory=lambda *a, **kw: screen,
                provider="custom", model="offline", base_url="http://localhost/v1",
                on_event=lambda kind, **data: events.append((kind, data)),
            )
            try:
                result = await agent.run("Read a page then operate the desktop")
                self.assertEqual(result["answer"], "ok")
            finally:
                await agent.aclose()
        self.assertEqual(pages, ["cdp", "closed"])
        self.assertEqual([item["kind"] for item in inputs], ["navigate", "snapshot"])
        self.assertEqual(inputs[1]["domWatch"], "records")
        self.assertEqual(len(screen.frames), 3)
        self.assertEqual(screen.sent, ["click 2"])
        for obs in observations[1:3]:
            self.assertNotIn("image_url", str(obs))
            self.assertIn("private page content", str(obs))
        self.assertNotIn("private page content", str(events))
        self.assertIn("image_url", str(observations[3]))

    async def test_cancel_waits_for_browser_without_replaying(self):
        from computer_use_agent.async_agent.web import WebSession

        started = threading.Event()
        calls = []

        class Session:
            def __init__(self, **options):
                pass

            @staticmethod
            def perform(action, *, cancel, **kwargs):
                calls.append(action["kind"])
                started.set()
                if cancel.wait(3):
                    calls.append("cancelled")
                return {"status": "unknown", "attempts": []}

            @staticmethod
            def close():
                calls.append("closed")

        web = WebSession()
        with patch("computer_use.browser.BrowserSession", Session):
            try:
                task = asyncio.create_task(web.call('{"kind":"snapshot"}'))
                self.assertTrue(await asyncio.to_thread(started.wait, 3))
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertEqual(calls, ["snapshot", "cancelled"])
            finally:
                await web.close()
        self.assertEqual(calls[-1], "closed")

    async def test_window_scope_cannot_open_browser(self):
        agent = AsyncAgent(scope="window", app="A", title="B", api_key="test")
        self.assertIsNone(agent.web)
        await agent.aclose()

    async def test_sdk_receipts_without_mcp(self):
        from computer_use_agent.async_agent.web import WebSession

        actions = []

        class Session:
            def __init__(self, **kwargs):
                pass

            @staticmethod
            def perform(action, **kwargs):
                actions.append(action)
                return {"status": "ok", "attempts": [], "coordinateSpace": "image_only", "imageBase64": "AA=="}

            @staticmethod
            def close():
                pass

        web = WebSession()
        with (
            patch.dict("sys.modules", {"computer_use_mcp.browser": None, "mcp": None}),
            patch("computer_use.browser.BrowserSession", Session),
        ):
            try:
                invalid, _ = await web.call('{"kind":"tabs","endpoint":"private"}')
                self.assertEqual(invalid["reason"], "invalid_action")
                receipt, image = await web.call('{"kind":"snapshot","recordQuery":{"limit":1}}')
                self.assertEqual(actions, [{"kind": "snapshot", "domWatch": "records", "recordQuery": {"limit": 1}}])
                self.assertNotIn("imageBase64", receipt)
                self.assertIn("guidance", receipt)
                self.assertEqual(image, "AA==")
            finally:
                await web.close()
