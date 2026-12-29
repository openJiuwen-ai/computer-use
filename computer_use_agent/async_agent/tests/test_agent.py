"""Exercise the public entry point and outgoing HTTP bodies without a live desktop or model."""

import asyncio
import gzip
import io
import json
import os
import threading
import time
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
from computer_use import Frame
from fixtures_async import Screen, response, stream

from computer_use_agent.async_agent import AsyncAgent, __main__
from computer_use_agent.async_agent.common import PROVIDERS, digest, pack
from computer_use_agent.async_agent.history import SUMMARY
from computer_use_agent.async_agent.progress import PROOF

MODULE = "computer_use_agent.async_agent.agent"


class Entry(unittest.IsolatedAsyncioTestCase):
    def mock(self, answer, screen=None):
        def connect(provider, key):
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), headers={"Authorization": "Bearer " + key})

        self.enterContext(patch(MODULE + ".client", side_effect=connect))
        if screen:
            self.enterContext(patch(MODULE + ".Runtime", return_value=screen))

    def test_arguments(self):
        for kw in (
            {"scope": "window"},
            {"scope": "desktop", "app": "A"},
            {"scope": "desktop", "provider": "other"},
            {"scope": "desktop", "observation": "ax"},
            {"scope": "desktop", "observation": "image"},
        ):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                AsyncAgent(**kw)

    def test_windows_redirected_answer_preserves_unicode(self):
        with (
            io.TextIOWrapper(io.BytesIO(), encoding="gbk") as output,
            patch("sys.stdout", output),
            patch("sys.platform", "win32"),
            patch("sys.argv", ["async_agent", "--desktop", "--task", "read"]),
            patch.dict(os.environ),
            patch.object(AsyncAgent, "run", AsyncMock(return_value={"answer": "完成 ✅"})),
        ):
            os.environ.pop("PYTHONIOENCODING", None)
            __main__.main()
            self.assertEqual(output.buffer.getvalue().decode().strip(), "完成 ✅")

    async def test_model_wire_history_and_archive(self):
        replies = ["fact choose West\nclick 2", "think：check", "done West", "done confirmed"]
        requests = []

        def answer(req):
            requests.append(req)
            return stream(replies[(len(requests) - 1) % len(replies)], reason="PRIVATE-REASONING")

        screen = Screen()
        self.mock(answer, screen)
        folder = self.enterContext(TemporaryDirectory())
        for provider in PROVIDERS.values():
            with self.subTest(provider=provider.name):
                requests.clear()
                screen.frames.clear()
                screen.sent.clear()
                options = {} if provider.name == "deepseek" else {"provider": provider.name}
                agent = AsyncAgent(scope="desktop", log_dir=folder, api_key="OFFLINE-SECRET", **options)
                self.assertEqual((await agent.run("choose West"))["answer"], "West")
                screen.frames.clear()
                self.assertEqual((await agent.run("check"))["answer"], "confirmed")
                self.assertEqual(screen.sent, ["click 2"])
                logs = [
                    json.loads(gzip.decompress((Path(agent.log_path) / str(i) / "session.json.gz").read_bytes()))
                    for i in (1, 2)
                ]
                self.assertNotIn("OFFLINE-SECRET", pack(logs))
                self.assertNotIn("PRIVATE-REASONING", pack(logs))
                calls = logs[0]["calls"] + logs[1]["calls"]
                self.assertEqual(len(calls), 4)
                previous = None
                for i, (call, req) in enumerate(zip(calls, requests, strict=True)):
                    self.assertEqual(str(req.url), provider.endpoint)
                    self.assertEqual(req.content, call["body"].encode())
                    self.assertEqual(digest(req.content), call["request"])
                    self.assertEqual((call["prompt_cache_hit_tokens"], call["prompt_cache_miss_tokens"]), (24, 76))
                    self.assertIsNotNone(call["ttft_ms"])
                    body = json.loads(req.content)
                    self.assertFalse({"temperature", "tools"} & body.keys())
                    self.assertEqual(body["stop"], ["\nEND"])
                    self.assertEqual(body["model"], provider.model)
                    if provider.name == "bailian":
                        self.assertNotIn("thinking", body)
                        self.assertEqual(body["reasoning_effort"], "none" if i == 1 else "high")
                    else:
                        self.assertEqual(body["thinking"]["type"], "disabled" if i == 1 else "enabled")
                        self.assertEqual(body.get("reasoning_effort"), None if i == 1 else "high")
                    current = pack(body["messages"][-1])
                    self.assertIn("button West", current)
                    self.assertEqual(current.count("data:image/jpeg;base64,"), 1)
                    if previous:
                        self.assertEqual(body["messages"][:-1], previous)
                    previous = [*body["messages"], {"role": "assistant", "content": replies[i]}]
                agent.reset()
                self.assertFalse(agent.history.messages)
                self.assertFalse(agent.journal.cut)

    def windows_clients(self):
        clients = [MagicMock() for _ in range(2)]
        for client in clients:
            client.__enter__.return_value = client
        writer, reader = clients
        reader.list_apps.return_value = [SimpleNamespace(display_name="A", is_running=True, visible_window_count=1)]
        reader.list_windows.return_value.windows = [
            SimpleNamespace(app_is_foreground=True, app_id=2, window_ref=1, title="A")
        ]
        sent = SimpleNamespace(
            status="dispatched", detail="", impact=None, observation_status="available"
        )
        writer.press_key.return_value = writer.click.return_value = reader.click.return_value = sent

        def latest(**_):
            now = time.time()
            return Frame("1", now, now, True, "desktop", 0, 0, 8, 4, (0, 0), (2, 2), (), bytes(128))

        writer.watch.return_value.latest.side_effect = latest
        self.enterContext(patch("sys.platform", "win32"))
        self.enterContext(patch(
            "computer_use.realtime_interface.desktop.Computer", side_effect=[*clients, AssertionError("cold writer")]
        ))
        return clients

    async def test_windows_on_demand_capture_warms_writer_and_keeps_separate_element_bindings(self):
        writer, reader = self.windows_clients()
        capture = reader.app.return_value.read.return_value
        capture.text = "Window 1\nTree: full\n2 button West"
        capture.read_details.return_value = SimpleNamespace(text='Details\nSource: {}\n\t"role": "button"', next=None)
        cmds = iter(["fact choose\nclick 2\nkey enter", "done ok"])
        views = []

        def answer(req):
            content = pack(json.loads(req.content)["messages"][-1])
            views.append(content)
            self.assertIn("data:image/jpeg", content)
            return stream(next(cmds))

        self.mock(answer)
        result = await AsyncAgent(scope="desktop", api_key="offline").run("choose")
        self.assertEqual((result["answer"], result["issued"]), ("ok", 2))
        self.assertIn("button West", views[0])
        self.assertIn("Tree: unchanged", views[1])
        self.assertNotIn("button West", views[1])
        reader.click.assert_called_once()
        self.assertFalse(reader.app.return_value.read.call_args.kwargs["full"])
        self.assertIs(reader.click.call_args.kwargs["target"], reader.app.return_value.element.return_value)
        writer.press_key.assert_called_once_with("enter")
        writer.watch.assert_called_once_with(fps=30)
        writer.watch.return_value.close.assert_called_once()
        for client in (writer, reader):
            client.__exit__.assert_called_once()

    async def test_windows_prompt_and_rejected_command_do_not_count_as_input(self):
        screen = Screen()
        issue = screen.execute
        calls = []

        def rejected(*args, **kwargs):
            receipt = issue(*args, **kwargs)
            return replace(receipt, status="error", effect="none", detail="not delivered")

        def answer(req):
            calls.append(json.loads(req.content))
            return stream("key ctrl+a" if len(calls) == 1 else "done ok")

        screen.execute = rejected
        self.mock(answer, screen)
        with patch("sys.platform", "win32"):
            result = await AsyncAgent(scope="desktop", api_key="offline").run("select")
        self.assertEqual(result["issued"], 0)
        self.assertIn("ctrl+a", calls[0]["messages"][0]["content"])
        self.assertIn("not delivered", pack(calls[1]["messages"][-1]))

    async def test_stop_after_dispatch_retains_receipt_and_does_not_send_tail(self):
        screen = Screen()
        started = threading.Event()
        release = threading.Event()
        execute = screen.execute

        def delayed(request, **kwargs):
            result = execute(request, **kwargs)
            started.set()
            release.wait(2)
            return result

        screen.execute = delayed
        self.mock(lambda _: stream("key a\nkey b"), screen)
        agent = AsyncAgent(scope="desktop", api_key="offline")
        task = asyncio.create_task(agent.run("type"))
        self.assertTrue(await asyncio.to_thread(started.wait, 2))
        agent.stop()
        release.set()
        result = await asyncio.wait_for(task, 3)
        self.assertEqual(result["status"], "stopped")
        self.assertEqual(screen.sent, ["key a"])
        receipts = [e.value for e in agent.journal.events(agent.journal.cut) if e.kind == "receipt"]
        self.assertEqual([e["status"] for e in receipts], ["dispatched"])
        self.assertTrue(screen.closed)
        self.assertFalse(agent.accepting)

    async def test_stop_during_reasoning_and_updates(self):
        started = asyncio.Event()
        requests = []

        async def answer(req):
            requests.append(json.loads(req.content))
            if len(requests) == 1:
                started.set()
                await asyncio.Future()
            return stream("done ok")

        screen = Screen()
        self.mock(answer, screen)
        agent = AsyncAgent(scope="desktop", api_key="offline")
        task = asyncio.create_task(agent.run("first"))
        await asyncio.wait_for(started.wait(), 2)
        with self.assertRaises(RuntimeError):
            await agent.run("concurrent")
        agent.send("another", question=True)
        agent.stop()
        self.assertEqual((await task)["status"], "stopped")
        screen.frames.clear()
        await agent.run("continue")
        self.assertIn("another", pack(requests[1]))
        self.assertIn("上轮已停止", pack(requests[1]))
        self.assertFalse(screen.sent)

    async def test_missing_ax_never_calls_cloud(self):
        screen = Screen()
        screen.tree = ""
        self.mock(lambda _: self.fail("missing AX"), screen)
        agent = AsyncAgent(scope="desktop", api_key="offline")
        with self.assertRaisesRegex(RuntimeError, "Incomplete Hybrid"):
            await agent.run("task")

    async def test_windows_image_fallback_and_recovered_tree_reach_model(self):
        writer, reader = self.windows_clients()
        reader.app.return_value.read.side_effect = (
            SimpleNamespace(text="Window 1\nTree: unavailable"),
            SimpleNamespace(text="Window 1\nTree: full\n7 button Back"),
        )

        views = []

        def answer(request):
            parts = json.loads(request.content)["messages"][-1]["content"]
            self.assertEqual(sum(p["type"] == "image_url" for p in parts), 1)
            views.append(json.loads(parts[-1]["text"])["界面"])
            return stream("click_xy 3 2" if len(views) == 1 else "done ok")

        self.mock(answer)
        result = await AsyncAgent(scope="desktop", api_key="offline").run("choose")
        self.assertEqual((views[0]["accessibility"], views[0]["tree"]), ("unavailable", ""))
        self.assertIn("7 button Back", views[1]["tree"])
        self.assertNotIn("accessibility", views[1])
        self.assertEqual(result["issued"], 1)
        self.assertEqual(writer.click.call_args.kwargs["at"], (1.5, 1))
        reader.click.assert_not_called()

    async def test_invalid_batch_reports_actual_input_and_unsent_tail(self):
        bodies = []

        def answer(req):
            bodies.append(json.loads(req.content))
            return stream("click_xy 1\nkey a" if len(bodies) == 1 else "done ok")

        screen = Screen()
        self.mock(answer, screen)
        await AsyncAgent(scope="desktop", api_key="offline").run("try")
        self.assertFalse(screen.sent)
        current = pack(bodies[-1]["messages"][-1])
        for text in ("click_xy 1", "not sent", "key a", "syntax"):
            self.assertIn(text, current)

    async def test_summary_and_supervisor_outputs_never_dispatch(self):
        calls = []
        summary = asyncio.Event()

        async def answer(req):
            body = json.loads(req.content)
            prompt = body["messages"][0]["content"]
            if prompt == SUMMARY:
                summary.set()
                return stream("key s")
            if prompt == PROOF:
                return stream("key x\nOK")
            calls.append(body)
            if len(calls) == 2:
                await asyncio.wait_for(summary.wait(), 2)
            return stream("wait 1" if len(calls) < 4 else "done ok", tokens=90100 if len(calls) == 1 else 1000)

        screen = Screen()
        self.mock(answer, screen)
        agent = AsyncAgent(scope="desktop", api_key="offline")
        agent.history.limit = 100000
        self.assertEqual((await agent.run("try"))["answer"], "ok")
        self.assertTrue(summary.is_set())
        self.assertIn("earlier_history", pack(calls[-1]))
        self.assertFalse(screen.sent)

    async def test_malformed_or_truncated_stream_never_dispatches(self):
        def chunk(text, end="stop"):
            return {"choices": [{"delta": {"content": text}, "finish_reason": end}]}

        command = chunk("key a")
        for invalid in (
            [{"choices": command["choices"] * 2}],
            [command, chunk("key b")],
            [chunk("key a", "length")],
            [command, {"error": {"code": 1}}],
            [command, None],
            [command, {"choices": [None]}],
            [command, {"choices": [{"delta": "extra"}]}],
            [{"choices": [{"index": False, **command["choices"][0]}]}],
            [chunk(["key a"])],
            [chunk("key a", None)],
        ):
            with self.subTest(chunks=invalid):
                await self.check_invalid_stream(invalid)

    async def check_invalid_stream(self, chunks):
        screen = Screen()
        requests = []

        def answer(req):
            requests.append(json.loads(req.content)["messages"])
            return response(chunks) if len(requests) == 1 else stream("done ok")

        self.mock(answer, screen)
        agent = AsyncAgent(scope="desktop", api_key="offline")
        with self.assertRaises((RuntimeError, ValueError)):
            await agent.run("start")
        screen.frames.clear()
        await agent.run("follow")
        self.assertEqual(requests[1][: len(requests[0])], requests[0])
        self.assertIn("未派发", pack(requests[1][-1]))
        self.assertFalse(screen.sent)
