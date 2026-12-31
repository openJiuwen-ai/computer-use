# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Scene delivery through the real Serial loop with a synthetic desktop."""

import asyncio
import json
import unittest
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call, patch

import httpx
from fixtures_async import Screen, stream
from PIL import Image, ImageDraw

from computer_use.realtime_interface import Screenshot
from computer_use_agent.async_agent import AsyncAgent
from computer_use_agent.async_agent.device import Device
from computer_use_agent.async_agent.web import WebSession
from computer_use_agent.turn_updates import turn_updates


class LiveScreen(Screen):
    def latest_image(self):
        return self.image


class SceneTests(unittest.IsolatedAsyncioTestCase):
    def test_answer_scope_never_relaxes_actions_or_conditional_facts(self):
        from computer_use_agent.async_agent.web import answer_scope

        self.assertEqual(answer_scope(["fact TITLE", "done Welcome"]), "@title")
        self.assertEqual(answer_scope(["fact MAIN", "done First", "Second"]), "@main")
        self.assertIsNone(answer_scope(["fact MAIN", "browser_action {}"]))
        self.assertIsNone(answer_scope(["fact TITLE if total is positive", "done Welcome"]))
        self.assertIsNone(answer_scope(["fact MAIN", "fact TITLE", "done Welcome"]))
        self.assertIsNone(answer_scope(["done Welcome"]))
        receipt = {"scene": {"value": {"title": "Welcome"}}}
        self.assertEqual(answer_scope(["done Welcome"], receipt), "@main")
        self.assertIsNone(answer_scope(["done Welcome!", "extra"], receipt))
        self.assertEqual(answer_scope(["fact TITLE Welcome", "done Welcome"], receipt), "@title")
        self.assertIsNone(answer_scope(["fact TITLE Welcome", "done Other"], receipt))
        self.assertIsNone(answer_scope(["fact TITLE Other", "done Other"], receipt))

    async def run_turn(self, screen, model):
        agent = AsyncAgent(
            scope="desktop", provider="custom", model="offline", base_url="http://localhost/v1",
            runtime_factory=lambda *a, **kw: screen,
        )
        try:
            with patch("computer_use_agent.async_agent.agent.client", lambda *args: httpx.AsyncClient(
                transport=httpx.MockTransport(model)
            )):
                return await asyncio.wait_for(agent.run("Check the status"), 5)
        finally:
            await agent.aclose()

    async def test_desktop_change_discards_even_a_late_click(self):
        screen = LiveScreen()
        observations = []

        async def model(request):
            messages = json.loads(request.content)["messages"]
            observations.append(json.loads(messages[-1]["content"][-1]["text"])["界面"])
            if len(observations) == 1:
                image = Image.new("RGB", (64, 32), "grey")
                ImageDraw.Draw(image).rectangle((4, 6, 18, 13), fill="white")
                data = BytesIO()
                image.save(data, "JPEG")
                screen.image = Screenshot(data.getvalue(), 64, 32, None)
                screen.tree = "0 window Test\n3 button East"
                try:
                    await asyncio.sleep(3)
                except asyncio.CancelledError:
                    # A provider can finish while its transport is being closed.
                    return stream("click 2")
                self.fail("No proactive update")
            self.assertNotIn("click 2", str(messages))
            return stream("done updated")

        result = await self.run_turn(screen, model)
        self.assertEqual(result["answer"], "updated")
        self.assertEqual(screen.sent, [])
        self.assertEqual(len(screen.frames), 2)
        self.assertIn("East", observations[-1]["tree"])

    async def test_static_pixels_never_request_an_extra_tree(self):
        screen = Screen()
        samples = []

        def latest():
            samples.append(1)
            return screen.image

        screen.latest_image = latest

        async def model(request):
            await asyncio.sleep(0.35)
            return stream("done stable")

        result = await self.run_turn(screen, model)
        self.assertEqual(result["answer"], "stable")
        self.assertGreater(len(samples), 1)
        self.assertEqual(len(screen.frames), 1)

    async def test_missing_image_requires_refresh_only_before_dispatch(self):
        device = Device(LiveScreen(), Mock(), asyncio.Event())
        frame = SimpleNamespace(seq=1, web=None, view=SimpleNamespace(image=None))
        self.assertFalse(await device.wait_scene(frame))
        self.assertTrue(await device.wait_scene(frame, final=True))

    async def test_final_ref_check_keeps_scope_across_pending(self):
        web = WebSession()
        web.query = {"kind": "snapshot"}
        web.worker = AsyncMock()
        web.worker.wait_scene.side_effect = ["pending", False]
        device = Device(Screen(), Mock(), asyncio.Event(), web=web)
        frame = SimpleNamespace(seq=1, web={"status": "ok", "value": {"snapshotId": "s"}})
        raw = '{"kind":"click","target":{"by":"ref","snapshotId":"s","ref":"e1"}}'
        self.assertFalse(await device.wait_scene(frame, final=True, raw=raw))
        expected = call("s", records=False, final=True, ref="e1")
        self.assertEqual(web.worker.wait_scene.await_args_list, [expected, expected])
        web.worker.wait_scene.side_effect = ["pending", "pending"]
        self.assertIs(await device.wait_scene(frame, final=True, raw=raw), True)

    async def test_followup_error_keeps_dispatch_without_retry(self):
        web = WebSession()
        web.worker = AsyncMock(borrowed=False)
        receipt = {"status": "ok", "targetId": "tab", "attempts": [{"dispatch": "dispatched"}]}
        web.worker.call.side_effect = [receipt, RuntimeError("private page data")]
        journal = Mock()
        device = Device(Screen(), journal, asyncio.Event(), web=web)
        frame = SimpleNamespace(seq=1, web=None, view=None)
        await device.execute("think", 1, frame, ['browser_action {"kind":"navigate","url":"https://example.org"}'])
        self.assertEqual(device.current.web, receipt)
        self.assertEqual(device.issued, 1)
        actions = [item.args[0]["kind"] for item in web.worker.call.await_args_list]
        self.assertEqual(actions, ["navigate", "snapshot"])
        journal.trace.event.assert_called_once_with("followup_unavailable", frame=1, error="RuntimeError")

    async def test_stop_during_followup_keeps_dispatch_receipt(self):
        screen, started, actions = Screen(), asyncio.Event(), []

        class Worker:
            borrowed = False

            async def call(self, action):
                actions.append(action["kind"])
                if action["kind"] == "snapshot":
                    started.set()
                    await asyncio.Future()
                return {"status": "ok", "targetId": "tab", "attempts": [{"dispatch": "dispatched"}]}

            async def drain(self):
                pass

            async def close(self):
                pass

        def model(request):
            return stream('browser_action {"kind":"navigate","url":"https://example.org"}')

        agent = AsyncAgent(
            scope="desktop", provider="custom", model="offline", base_url="http://localhost/v1",
            runtime_factory=lambda *a, **kw: screen,
        )
        agent.web.worker = Worker()
        with patch("computer_use_agent.async_agent.agent.client", lambda *args: httpx.AsyncClient(
            transport=httpx.MockTransport(model)
        )):
            turn = asyncio.create_task(agent.run("Open example"))
            try:
                await asyncio.wait_for(started.wait(), timeout=3)
            finally:
                agent.stop()
                result = await turn
                await agent.aclose()
        self.assertEqual(result["status"], "stopped")
        self.assertEqual(result["issued"], 1)
        self.assertEqual(actions, ["navigate", "snapshot"])

    async def test_small_edit_waits_for_completion_but_rejects_old_click(self):
        screen = LiveScreen()
        finished = []

        async def model(request):
            if len(screen.frames) == 1:
                image = Image.new("RGB", (64, 32), "grey")
                ImageDraw.Draw(image).rectangle((5, 5, 8, 8), fill="white")
                data = BytesIO()
                image.save(data, "JPEG")
                screen.image = Screenshot(data.getvalue(), 64, 32, None)
                await asyncio.sleep(0.55)
                finished.append(True)
                return stream("click 2")
            return stream("done fresh")

        result = await self.run_turn(screen, model)
        self.assertEqual(result["answer"], "fresh")
        self.assertEqual(finished, [True])
        self.assertEqual(screen.sent, [])

    async def test_late_desktop_handoff_blocks_entire_batch(self):
        screen = LiveScreen()
        data = BytesIO()
        Image.new("RGB", (64, 32), "white").save(data, "JPEG")

        def handoff(cancel):
            screen.image = Screenshot(data.getvalue(), 64, 32, None)

        screen.wait_for_input = handoff

        async def model(request):
            return stream("click 2\nkey enter" if len(screen.frames) == 1 else "done refreshed")

        result = await self.run_turn(screen, model)
        self.assertEqual(result["answer"], "refreshed")
        self.assertEqual(screen.sent, [])

    async def test_voice_correction_during_final_web_check_blocks_click(self):
        updates = SimpleNamespace(held=False, changed=False)

        async def verify(*args, **kwargs):
            updates.changed = True
            return False

        web = SimpleNamespace(wait_scene=verify, call=AsyncMock())
        journal = Mock()
        device = Device(Screen(), journal, asyncio.Event(), web=web)
        frame = SimpleNamespace(seq=1, web={"snapshotId": "1"})
        token = turn_updates.set(updates)
        try:
            await device.execute("think", 1, frame, ['browser_action {"kind":"click"}'])
        finally:
            turn_updates.reset(token)
        web.call.assert_not_awaited()
        self.assertEqual(journal.add.call_args.kwargs["status"], "not sent")

    async def test_web_change_during_input_handoff_skips_worker_write(self):
        screen, calls = Screen(), []
        changed = False

        def handoff(cancel):
            nonlocal changed
            changed = True

        class Worker:
            borrowed = False

            async def call(self, action):
                calls.append(action["kind"])
                if action["kind"] != "snapshot":
                    raise AssertionError("stale click")
                return {"status": "ok", "attempts": [], "value": {
                    "snapshotId": str(len(calls)), "targetId": "tab", "text": "new" if changed else "old",
                }}

            async def wait_scene(self, snapshot, *, records=False, final, ref=None):
                if not final:
                    await asyncio.Future()
                return snapshot == "1" and changed

            async def close(self):
                pass

        async def model(request):
            if not calls:
                return stream('browser_action {"kind":"snapshot"}')
            if len(calls) == 1:
                screen.wait_for_input = handoff
                return stream('browser_action {"kind":"click","target":{"by":"ref","ref":"e1","snapshotId":"1"}}')
            return stream("done refreshed")

        with patch("computer_use.browser.worker.BrowserWorker", return_value=Worker()):
            result = await self.run_turn(screen, model)
        self.assertEqual(result["answer"], "refreshed")
        self.assertEqual(calls, ["snapshot", "snapshot"])
        self.assertEqual(result["issued"], 0)

    async def test_cross_region_fact_requires_whole_page_even_for_ref_click(self):
        calls = []
        refs = []

        class Worker:
            borrowed = False

            async def call(self, action):
                calls.append(action["kind"])
                return {"status": "ok", "attempts": [], "value": {
                    "snapshotId": str(len(calls)), "targetId": "tab", "text": "screen",
                }}

            async def wait_scene(self, snapshot, *, records=False, final, ref=None):
                if not final:
                    await asyncio.Future()
                refs.append(ref)
                return snapshot == "1" and ref is None

            async def close(self):
                pass

        async def model(request):
            if not calls:
                return stream('browser_action {"kind":"snapshot"}')
            if len(calls) == 1:
                return stream('fact depends on total\n'
                              'browser_action {"kind":"click","target":{"by":"ref","ref":"e1","snapshotId":"1"}}')
            self.assertNotIn("depends on total", request.content.decode())
            return stream("done updated")

        with patch("computer_use.browser.worker.BrowserWorker", return_value=Worker()):
            result = await self.run_turn(Screen(), model)
        self.assertEqual(result["answer"], "updated")
        self.assertEqual(calls, ["snapshot", "snapshot"])
        self.assertEqual(refs, [None, None])
