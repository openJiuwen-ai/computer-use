"""Next regression tests. No service, desktop or API key required."""

import asyncio
import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from fixtures_async import Screen, view
from test_fast_chat import session, state

from computer_use_agent.async_agent.archive import Archive
from computer_use_agent.async_agent.common import load
from computer_use_agent.async_agent.runtime import rows
from computer_use_agent.async_agent.sdk import Device
from computer_use_agent.async_agent.vision import Display


class Live(unittest.IsolatedAsyncioTestCase):
    async def test_display_jpeg_keeps_sdk_binding(self):
        display = Display(jpeg=True)
        self.addAsyncCleanup(display.close)
        display.computer = Mock()
        frame = SimpleNamespace(
            frame_id=1,
            captured_at=1,
            confirmed_at=2,
            width=3,
            height=2,
            pixels=bytes([0, 0, 255, 255]) * 6,
            screen_point=Mock(return_value=(400, 200)),
        )
        display.computer.watch.return_value.latest.return_value = frame
        pic, _ = display._read()
        self.assertTrue(pic.encoded.startswith(b"\xff\xd8\xff"))
        self.assertIs(pic.binding, frame)
        self.assertEqual(pic.target((2, 1)).point, (400, 200))
        frame.screen_point.assert_called_once_with(2, 1)

    async def test_parallel_pair_replaces_both_sides_after_input(self):
        display = Display()
        self.addAsyncCleanup(display.close)
        port = Screen("blue")
        port.paired_hybrid = True
        entered, image, release = (threading.Event() for _ in range(3))

        def tree():
            entered.set()
            self.assertTrue(release.wait(2))
            return view()

        def sample(floor, frontier):
            return (port.next_image if display.last_input else port.first_image), {"confirmedAt": floor}

        port.reader = SimpleNamespace(read=Mock(side_effect=tree))
        display._watch = Mock(side_effect=lambda _: image.set())
        display._read = Mock(side_effect=sample)
        with ThreadPoolExecutor(max_workers=1) as port.observer:
            task = asyncio.create_task(display.read(port))
            try:
                self.assertTrue(await asyncio.to_thread(entered.wait, 1))
                self.assertTrue(await asyncio.to_thread(image.wait, 1))
                self.assertFalse(task.done())
                display.last_input = 2
            finally:
                release.set()
            pair = await task
            self.assertEqual(pair.picture, port.next_image)
            self.assertEqual(pair.targets, view().targets)
            self.assertEqual(pair.image_timing["crossedInputs"], 1)
            self.assertEqual(port.reader.read.call_count, 2)
            self.assertEqual(display._watch.call_count, 2)
            self.assertEqual(display._read.call_count, 1)
            port.reader.read.side_effect = RuntimeError("AX offline")
            failed = await display.read(port)
            self.assertFalse(failed.targets)
            self.assertIn("AX offline", failed.text)
            self.assertIsNotNone(failed.picture)

    async def test_window_activation_and_unknown_effect_invalidate_pairs(self):
        port = Device("desktop", observation="hybrid")
        self.addAsyncCleanup(port.__aexit__)
        port.display = Display()
        with patch.object(port, "_on", new_callable=AsyncMock) as run:
            await port.show_observed({"window": 1}, None, lambda: True)
            self.assertGreater(port.display.last_input, 0)
            port.display.last_input = 0
            run.side_effect = RuntimeError("effect unknown")
            with self.assertRaisesRegex(RuntimeError, "effect unknown"):
                await port.issue({"op": "click"}, None, lambda: True)
            self.assertGreater(port.display.last_input, 0)
            self.assertEqual(run.await_count, 2)

    async def test_wait_uses_seen_frame_even_when_same_screen_is_newer(self):
        rt = session()
        clock = [100.0]
        rt.t.now = lambda: clock[0]
        first = await rt.observer.refresh()
        decision = rt.view("fast")
        rt.chat.remember(decision, "wait 1200", 0)
        clock[0] = 1500.0
        last = await rt.observer.refresh()
        self.assertEqual(first.seq, last.seq)
        clock[0] = 1650.0
        with patch("computer_use_agent.async_agent.device.asyncio.sleep", new_callable=AsyncMock) as sleep:
            (receipt,) = await rt.actions.execute("fast", 0, first, rows(["wait 1200"]))
            sleep.assert_not_awaited()
            self.assertEqual((receipt["anchor_ms"], receipt["remaining_ms"]), (100, 0))
            self.assertIs(rt.observer.current, last)
            messages = rt.view("fast").messages
            self.assertEqual(state(messages[-3])["current"]["observed_ms"], 100)
            self.assertEqual(state(messages[-1])["current"]["observed_ms"], 1500)
            await rt.actions.execute("fast", 1, last, rows(["wait 500"]))
            sleep.assert_awaited_once_with(0.35)
            await rt.actions.execute("main", 2, first, rows(["wait 500"]))
            sleep.assert_awaited_with(0.5)

    async def test_history_does_not_replay_camera_stream(self):
        rt = session()
        frame = await rt.observer.refresh()
        for i in range(25):
            d = rt.view("fast")
            rt.chat.remember(d, "click 2", i)
            rt.journal.add("fast", "receipt", call=i, status="dispatched")
            for _ in range(18):
                rt.journal.add("observer", "observation", tree="x" * 6000 + str(i))
            rt.actions.port.visible = "blue" if i % 2 else "red"
            await rt.observer.refresh()
        msgs = rt.view("fast").messages
        self.assertEqual(
            [m["content"] for m in msgs if m["role"] == "assistant"],
            ["click 2"] * 25,
        )
        latest = state(msgs[-1])
        self.assertEqual(latest["history"][-1]["data"]["call"], 24)
        self.assertGreater(latest["current"]["event"], frame.seq)
        for actor, maximum in (("main", 6), ("state", 3), ("fast", 0)):
            h = state(rt.view(actor).messages[-1])["history"]
            self.assertLessEqual(sum(e["kind"] == "observation" for e in h), maximum)

    async def test_large_history_keeps_last_pair_and_actual_error(self):
        rt = session()
        await rt.observer.refresh()
        rt.journal.add("fast", "receipt", call=0, status="read", result="z" * 6000)
        rt.chat.remember(rt.view("fast"), "click 2", 1)
        rt.journal.add(
            "fast",
            "receipt",
            call=1,
            status="error",
            effect="unknown",
            request="click 2",
            reason="not confirmed",
        )
        msgs = rt.view("fast").messages
        self.assertEqual(msgs[-2]["content"], "click 2")
        receipts = [e["data"] for m in (msgs[-3], msgs[-1]) for e in state(m)["history"]]
        self.assertEqual(len(receipts), 2)
        self.assertEqual(receipts[-1]["reason"], "not confirmed")
        self.assertEqual(len(receipts[0]["result"]), 6000)

    async def test_reply_waits_for_batch_and_checks_intervening_evidence(self):
        for intervening in ("waited", "dispatched", "user", "observation", "error"):
            with self.subTest(intervening):
                rt = session()
                out = []
                rt.notify = lambda kind, out=out, **kw: out.append((kind, kw))
                await rt.observer.refresh()
                task = asyncio.create_task(rt.final_reply(rt.view("main"), 1, "Ready"))
                await asyncio.sleep(0)
                self.assertTrue(rt.yield_requested)
                self.assertFalse(task.done())
                if intervening == "user":
                    rt.user("A different request")
                elif intervening == "observation":
                    rt.actions.port.visible = "blue"
                    await rt.observer.refresh()
                else:
                    rt.journal.add("fast", "receipt", call=2, status=intervening)
                rt.release("help", 2, "next")
                self.assertEqual(await task, intervening == "waited")
                self.assertEqual(
                    [v["final"] for k, v in out if k == "reply"],
                    [] if intervening == "user" else [intervening == "waited"],
                )

    async def test_streamed_archive_is_complete_and_ordered(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            rt = session()
            t = rt.t
            t.archive = Archive(path, t.log)
            frame = await rt.observer.refresh()
            rt.chat.remember(rt.view("fast"), "click 2", 0)
            rt.actions.port.visible = "blue"
            nxt = await rt.observer.refresh()
            self.assertNotIn("screens", t.log)
            self.assertIn(frame.image, json.dumps(rt.view("fast").messages))
            t.log["calls"].extend([{"id": 0}, {"id": 1}])
            t.archive.seal(1)
            t.log["calls"][0]["end"] = 104
            t.record("text", "first result")
            t.archive.seal(0)
            t.log["calls"].append({"id": 2, "error": "cancelled"})
            self.assertFalse((path / "session.json.gz").exists())
            await t.archive.close({"status": "stopped"})
            data = load(path / "session.json.gz")
            self.assertEqual(set(data.pop("screens").values()), {frame.image, nxt.image})
            self.assertEqual(data, json.loads(json.dumps(dict(t.log, result={"status": "stopped"}))))
