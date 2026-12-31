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
from computer_use_agent.async_agent.common import PROVIDERS, digest, pack, resolve_provider
from computer_use_agent.async_agent.common import client as model_client
from computer_use_agent.async_agent.history import SUMMARY
from computer_use_agent.async_agent.progress import PROOF

MODULE = "computer_use_agent.async_agent.agent"


class Entry(unittest.IsolatedAsyncioTestCase):
    def mock(self, answer, screen=None, *, inline=True):
        # Chat-only fixtures. File projection is tested with a separate transport.
        self.enterContext(patch.dict(os.environ))
        if inline:
            os.environ["CUA_SCREEN_IMAGES"] = "inline"
        else:
            os.environ.pop("CUA_SCREEN_IMAGES", None)

        def connect(provider, key):
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), headers={"Authorization": "Bearer " + key})

        self.enterContext(patch(MODULE + ".client", side_effect=connect))
        self.enterContext(patch("computer_use_agent.async_agent.pictures.client", side_effect=connect))
        if screen:
            self.enterContext(patch(MODULE + ".Runtime", return_value=screen))

    def test_arguments(self):
        for kw in (
            {"scope": "window"},
            {"scope": "desktop", "app": "A"},
            {"scope": "desktop", "provider": "other"},
            {"scope": "desktop", "provider": "custom"},
            {"scope": "desktop", "base_url": "https://example.org/v1"},
            {"scope": "desktop", "model": "vision"},
            {"scope": "desktop", "base_url": "file:///local", "model": "vision"},
            {"scope": "desktop", "base_url": "https://key@example.org", "model": "vision"},
            {"scope": "desktop", "base_url": "https://example.org?token=key", "model": "vision"},
            {"scope": "desktop", "provider": "deepseek", "base_url": "https://example.org", "model": "vision"},
            {"scope": "desktop", "observation": "ax"},
            {"scope": "desktop", "observation": "image"},
        ):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                AsyncAgent(**kw)

    async def test_pointer_lifetime_matches_desktop_turn_only(self):
        self.mock(lambda req: stream("done ok"))
        for platform in ("darwin", "win32"):
            for scope in ("desktop", "window"):
                options = {} if scope == "desktop" else {"app": "editor", "title": "draft"}
                factory = MagicMock(return_value=Screen())
                with self.subTest(platform=platform, scope=scope), patch(MODULE + ".sys.platform", platform):
                    agent = AsyncAgent(scope=scope, api_key="test", runtime_factory=factory, **options)
                    await agent.run("check")
                    await agent.aclose()
                    factory.assert_called_once()
                    self.assertEqual(factory.call_args.kwargs.get("task_pointer", False), scope == "desktop")

    async def test_custom_chat_completions_both_decisions_use_inline_hybrid(self):
        requests = []

        def answer(req):
            requests.append(req)
            return stream("fact choose West\nclick 2" if len(requests) == 1 else "done West")

        screen = Screen()
        self.mock(answer, screen, inline=False)
        agent = AsyncAgent(scope="desktop", base_url="https://example.org/ai/v1/", model="lab/vlm", api_key="test")
        self.assertEqual((await agent.run("choose West"))["answer"], "West")
        await agent.aclose()
        self.assertEqual(screen.sent, ["click 2"])
        self.assertEqual(len(requests), 2)
        for req in requests:
            self.assertEqual(str(req.url), "https://example.org/ai/v1/chat/completions")
            body = json.loads(req.content)
            self.assertEqual(set(body), {"model", "messages", "stream"})
            self.assertEqual(body["model"], "lab/vlm")
            self.assertTrue(body["stream"])
            current = pack(body["messages"][-1])
            self.assertIn("button West", current)
            self.assertIn("data:image/jpeg;base64,", current)

    async def test_custom_local_endpoint_does_not_inherit_keys(self):
        url = "http://127.0.0.1:8080/v1/chat/completions"
        provider = resolve_provider("custom", base_url=url, model="local-vl")
        self.assertEqual(provider.endpoint, url)
        with patch.dict(os.environ, {p.key_env: "preset-key" for p in PROVIDERS.values()}):
            async with model_client(provider) as http:
                self.assertNotIn("authorization", http.headers)
            async with model_client(provider, "my-key") as http:
                self.assertEqual(http.headers["authorization"], "Bearer my-key")

    def test_cli_uses_custom_key_only_with_a_custom_endpoint(self):
        argv = ["async_agent", "--desktop"]
        with (
            patch("sys.argv", argv),
            patch.dict(os.environ, CUA_CUSTOM_API_KEY="custom-only"),
            patch.object(__main__, "run", AsyncMock()),
            patch.object(__main__, "AsyncAgent", wraps=AsyncAgent) as create,
        ):
            __main__.main()
            argv.extend(["--base-url", "https://example.org/v1", "--model", "lab/vlm"])
            argv.extend(["--compact-wait-tokens", "90000"])
            __main__.main()
        default, custom = (call.kwargs for call in create.call_args_list)
        self.assertEqual(resolve_provider(default["provider"]), PROVIDERS["deepseek"])
        self.assertIsNone(default["api_key"])
        self.assertEqual(default["compact_wait_tokens"], 524288)
        self.assertEqual(custom["compact_wait_tokens"], 90000)
        self.assertEqual(custom["model"], "lab/vlm")
        self.assertEqual(custom["base_url"], "https://example.org/v1")
        self.assertEqual(custom["api_key"], "custom-only")

    def test_cli_reports_an_unavailable_tree_separately_from_the_answer(self):
        with self.assertLogs(__main__.__name__, "WARNING") as warnings, patch("sys.stdout", io.StringIO()) as answers:
            __main__.notify("observation_error", code="missing_ax", reason="本次观察缺少无障碍树")
            self.assertIn("缺少无障碍树", " ".join(warnings.output))
            self.assertFalse(answers.getvalue())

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

    async def test_failure_archive_includes_http_context_without_private_data(self):
        self.mock(
            lambda req: httpx.Response(400, json={"error": {"code": "bad_input", "message": "PRIVATE"}}), Screen()
        )
        folder = self.enterContext(TemporaryDirectory())
        agent = AsyncAgent(scope="desktop", log_dir=folder, api_key="OFFLINE-SECRET")
        with self.assertRaisesRegex(RuntimeError, "HTTP 400"):
            await agent.run("choose West")
        turn = json.loads(gzip.decompress((agent.log_path / "1/session.json.gz").read_bytes()))
        self.assertEqual(turn["result"]["status"], "error")
        self.assertEqual(turn["calls"][0]["status"], 400)
        self.assertEqual(turn["calls"][0]["code"], "bad_input")
        self.assertTrue(turn["screens"])
        self.assertEqual(turn["observation"], "hybrid")
        self.assertIn("wire.py", pack(turn["failure"]))
        self.assertNotIn("OFFLINE-SECRET", pack(turn))
        self.assertNotIn("PRIVATE", pack(turn))

    async def test_archive_write_failure_does_not_replace_task_result(self):
        self.mock(lambda req: stream("done West"), Screen())
        folder = self.enterContext(TemporaryDirectory())
        events = []
        agent = AsyncAgent(scope="desktop", log_dir=folder, api_key="offline", on_event=lambda k, **d: events.append(k))
        with patch(MODULE + ".Archive._finish", side_effect=OSError("disk full")):
            self.assertEqual((await agent.run("choose West"))["answer"], "West")
        self.assertIn("diagnostic_error", events)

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
                    self.assertIn("\nEND", body["stop"])
                    self.assertIn("\nuser实际回执：", body["stop"])
                    self.assertIn("\n实际回执：{", body["stop"])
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

    async def test_canonical_reply_reaches_history_and_events_but_archive_keeps_original(self):
        raw = "fact：选中目标\n```text\nclick 2\n```"
        requests, events = [], []

        def answer(req):
            requests.append(json.loads(req.content)["messages"])
            return stream(raw if len(requests) == 1 else "done ok", reason="HIDDEN")

        screen = Screen()
        self.mock(answer, screen)
        folder = self.enterContext(TemporaryDirectory())
        agent = AsyncAgent(
            scope="desktop",
            log_dir=folder,
            api_key="offline",
            on_event=lambda kind, **data: events.append((kind, data)),
        )
        result = await agent.run("choose")
        self.assertEqual(result["answer"], "ok")
        self.assertEqual(screen.sent, ["click 2"])
        self.assertEqual(requests[1][:-2], requests[0])
        self.assertEqual(requests[1][-2], {"role": "assistant", "content": "fact 选中目标\nclick 2"})
        self.assertNotIn("HIDDEN", pack(events))
        self.assertEqual([d["actor"] for kind, d in events if kind == "request"], ["think", "fast"])
        self.assertEqual([d["text"] for kind, d in events if kind == "fact"], ["选中目标"])
        self.assertEqual([d["request"] for kind, d in events if kind == "submitted"], ["click 2"])
        self.assertEqual([d["status"] for kind, d in events if kind == "receipt"], ["dispatched"])
        log = json.loads(gzip.decompress((agent.log_path / "1/session.json.gz").read_bytes()))
        self.assertEqual(log["calls"][0]["text"], raw)
        changes = [e for e in log["events"] if e["kind"] == "history_correction"]
        self.assertEqual(changes[0]["history_content"], requests[1][-2]["content"])
        await agent.aclose()

    def test_default_serial_context_and_reset(self):
        agent = AsyncAgent(scope="desktop", api_key="offline")
        self.assertEqual(agent.history.limit, 512 * 1024)
        self.assertEqual(next(agent.history.window_ids), 1)
        self.assertEqual(next(agent.history.window_ids), 2)
        agent.reset()
        self.assertEqual(next(agent.history.window_ids), 1)

    async def test_default_projects_files_only_on_wire_through_follow_up_and_reclaims_on_close(self):
        chat, uploads, deleted = [], [], []
        screen = Screen()

        def answer(req):
            if req.method == "DELETE":
                deleted.append(req.url.path)
                return httpx.Response(200, json={"deleted": True})
            if req.url.path.endswith("/files"):
                uploads.append(req.url.path)
                now = int(time.time())
                return httpx.Response(
                    200,
                    json={
                        "id": "file-api-test",
                        "purpose": "user_data",
                        "bytes": len(screen.image.jpeg),
                        "created_at": now,
                        "expires_at": now + 3600,
                    },
                )
            chat.append(json.loads(req.content)["messages"])
            return stream("done ok")

        self.mock(answer, screen, inline=False)
        agent = AsyncAgent(scope="desktop", api_key="offline")
        await agent.run("look")
        screen.frames.clear()
        await agent.run("repeat")
        self.assertEqual(len(uploads), 1)
        self.assertIn("data:image/jpeg;base64,", pack(chat[0]))
        self.assertNotIn("data:image/", pack(chat[1]))
        self.assertEqual(pack(chat[1]).count("file-api-test"), 2)
        self.assertEqual(pack(agent.history.messages).count("data:image/jpeg;base64,"), 2)
        self.assertFalse(deleted)
        await agent.aclose()
        self.assertEqual(deleted, [f"{uploads[0]}/file-api-test"])

    async def test_action_vocabulary_matches_platform_and_scope(self):
        views = []

        def answer(request):
            views.append(json.loads(request.content)["messages"])
            return stream("key enter" if len(views) == 1 else "done ok")

        for platform, scope, selection, desktop in (
            ("win32", "desktop", False, True),
            ("darwin", "desktop", True, True),
            ("darwin", "window", False, False),
        ):
            with self.subTest(platform=platform, scope=scope), patch("sys.platform", platform):
                views.clear()
                screen = Screen()
                screen.scope = scope
                self.mock(answer, screen)
                params = {"app": "A", "title": "B"} if scope == "window" else {}
                await AsyncAgent(scope=scope, api_key="offline", **params).run("test")
                system = views[0][0]["content"]
                self.assertEqual("select " in system, selection)
                self.assertEqual("replace " in system, desktop)
                self.assertEqual("open W" in system, desktop)
                self.assertIn("wait 单独一行", system)
                self.assertEqual("drag x1 y1 x2 y2" in system, desktop)
                self.assertNotIn("@window:", system)
                fast = json.loads(views[1][-1]["content"][-1]["text"])["本轮"]
                self.assertEqual("select" in fast, selection)
                self.assertEqual("replace" in fast, desktop)
                self.assertEqual("list_windows" in fast, desktop)
                self.assertEqual("drag、" in fast, desktop)

    def desktop_clients(self, platform):
        count = 2 if platform == "win32" else 3
        clients = [MagicMock(_frame_display=MagicMock(return_value=None)) for _ in range(count)]
        for client in clients:
            client.__enter__.return_value = client
        writer, reader = clients[:2]
        reader.list_apps.return_value = [SimpleNamespace(display_name="A", is_running=True, visible_window_count=1)]
        reader.list_windows.return_value.windows = [
            SimpleNamespace(app_is_foreground=True, app_id=2, window_ref=1, title="A")
        ]
        sent = SimpleNamespace(status="dispatched", detail="", impact=None, observation_status="available")
        writer.press_key.return_value = writer.click.return_value = reader.click.return_value = sent

        def latest(**_):
            now = time.time()
            return Frame("1", now, now, True, "desktop", 0, 0, 8, 4, (0, 0), (2, 2), (), bytes(128))

        camera = writer if platform == "win32" else clients[2]
        camera.watch.return_value.latest.side_effect = latest
        self.enterContext(patch("sys.platform", platform))
        self.enterContext(
            patch(
                "computer_use.realtime_interface.desktop.Computer",
                side_effect=[*clients, AssertionError("cold writer")],
            )
        )
        return writer, reader

    async def test_macos_desktop_preserves_the_sdk_tree_across_effort_changes(self):
        writer, reader = self.desktop_clients("darwin")
        tree = "Window 1\nTree: full\nAX: collected; Image: not requested.\n7 button West"
        reader.app.return_value.read.return_value = SimpleNamespace(text=tree)
        messages = []

        def answer(request):
            messages.append(json.loads(request.content)["messages"])
            return stream("fact ready\nkey tab" if len(messages) == 1 else "done ok")

        self.mock(answer)
        result = await AsyncAgent(scope="desktop", api_key="offline").run("inspect")
        self.assertEqual(result["answer"], "ok")
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[1][: len(messages[0])], messages[0])
        self.assertEqual(messages[0][0]["content"].splitlines()[0], "当前操作系统是 macOS。")
        for sent in messages:
            parts = sent[-1]["content"]
            self.assertEqual(parts[-2]["type"], "image_url")
            self.assertEqual(json.loads(parts[-1]["text"])["界面"]["tree"], tree)
        writer.press_key.assert_called_once()

    async def test_macos_reports_partial_and_missing_surfaces_then_recovers_without_replaying(self):
        writer, reader = self.desktop_clients("darwin")
        first = "Window 1\nTree: full\nAX: collected; Image: not requested.\n7 button West"
        partial = first + "\nMenu source 8\nAX: unavailable; Image: not requested."
        gap = "Window 1\nTree: unavailable\nAX: unavailable; Image: not requested."
        frames = [first, partial, gap, first]
        reader.app.return_value.read.side_effect = [SimpleNamespace(text=text) for text in frames]
        observations = []

        def answer(request):
            parts = json.loads(request.content)["messages"][-1]["content"]
            self.assertEqual(sum(p["type"] == "image_url" for p in parts), 1)
            observations.append(json.loads(parts[-1]["text"])["界面"])
            return stream(["click_xy 3 2", "think verify", "wait 1", "done ok"][len(observations) - 1])

        self.mock(answer)
        result = await AsyncAgent(scope="desktop", api_key="offline").run("inspect")
        self.assertEqual(result["answer"], "ok")
        self.assertEqual([v["tree"] for v in observations], frames)
        self.assertEqual([v.get("accessibility") for v in observations], [None, None, "unavailable", None])
        writer.click.assert_called_once()
        self.assertEqual(result["issued"], 1)

    async def test_macos_empty_read_is_not_a_status_report(self):
        writer, reader = self.desktop_clients("darwin")
        reader.app.return_value.read.return_value = SimpleNamespace(text="")
        self.mock(lambda req: self.fail("no AX report for this frame"))
        with self.assertRaisesRegex(RuntimeError, "Incomplete Hybrid"):
            await AsyncAgent(scope="desktop", api_key="offline").run("inspect")
        writer.click.assert_not_called()

    async def test_windows_on_demand_capture_warms_writer_and_keeps_separate_element_bindings(self):
        writer, reader = self.desktop_clients("win32")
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
        self.assertIn("盘符路径", calls[0]["messages"][0]["content"])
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
        writer, reader = self.desktop_clients("win32")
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
        events = []
        agent = AsyncAgent(
            scope="desktop", api_key="offline", on_event=lambda kind, **data: events.append((kind, data))
        )
        result = await agent.run("choose")
        self.assertTrue(any(kind == "observation_error" and d.get("code") == "missing_ax" for kind, d in events))
        self.assertEqual(views[0]["accessibility"], "unavailable")
        self.assertEqual(views[0]["tree"], "Window 1\nTree: unavailable")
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

        messages = bodies[-1]["messages"]
        self.assertEqual(messages[:-1], bodies[0]["messages"])
        self.assertIn("直接输出纯文本命令", messages[0]["content"])
        self.assertIn("不要调用工具", messages[0]["content"])

    async def test_partial_batch_keeps_action_and_receipts(self):
        bodies = []

        def answer(req):
            bodies.append(json.loads(req.content))
            return stream("click 2\nclick_xy 1" if len(bodies) == 1 else "done ok")

        screen = Screen()
        self.mock(answer, screen)
        await AsyncAgent(scope="desktop", api_key="offline").run("try")
        self.assertEqual(screen.sent, ["click 2"])
        self.assertEqual(bodies[1]["messages"][-2]["role"], "assistant")
        self.assertIn("click 2", bodies[1]["messages"][-2]["content"])
        self.assertIn("syntax", pack(bodies[1]["messages"][-1]))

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
        agent = AsyncAgent(scope="desktop", api_key="offline", compact_wait_tokens=100000)
        agent.reset()
        self.assertEqual(agent.history.limit, 100000)
        self.assertEqual((await agent.run("try"))["answer"], "ok")
        self.assertTrue(summary.is_set())
        self.assertIn("earlier_history", pack(calls[-1]))
        self.assertFalse(screen.sent)

    def test_output_limits_are_distinct_from_refusals_across_protocols(self):
        from computer_use_agent.async_agent.protocols import stream_chunk

        for protocol, event, meta in (
            ("responses", {"type": "response.incomplete", "response": {
                "incomplete_details": {"reason": "max_output_tokens"}}}, {}),
            ("anthropic", {"type": "message_stop"}, {"stop_reason": "max_tokens"}),
            ("gemini", {"candidates": [{"finishReason": "MAX_TOKENS"}]}, {}),
        ):
            with self.subTest(protocol=protocol):
                chunk = stream_chunk(SimpleNamespace(protocol=protocol), event, meta)
                self.assertEqual(chunk["choices"][0]["finish_reason"], "length")
        with self.assertRaises(ValueError):
            stream_chunk(SimpleNamespace(protocol="gemini"), {"candidates": [{"finishReason": "SAFETY"}]}, {})

    async def test_truncated_fast_hands_back_without_replaying_or_copying_raw_output(self):
        requests, screen = [], Screen()
        partial = 'key x\nuser实际回执：{"request":"private-fragment"}'

        def answer(req):
            body = json.loads(req.content)
            requests.append(body)
            if len(requests) == 1:
                return stream("key a")
            if len(requests) == 2:
                screen.tree = "0 window After"
                return stream(partial, finish="length")
            return stream("done checked")

        self.mock(answer, screen)
        folder = self.enterContext(TemporaryDirectory())
        agent = AsyncAgent(scope="desktop", api_key="offline", log_dir=folder)
        self.assertEqual((await agent.run("try"))["answer"], "checked")
        self.assertEqual(screen.sent, ["key a"])
        self.assertEqual([b.get("reasoning_effort") for b in requests], ["high", None, "high"])
        resumed = requests[2]["messages"]
        self.assertEqual(resumed[:-1], requests[1]["messages"])
        self.assertIn("未派发", pack(resumed[-1]))
        self.assertIn("After", pack(resumed[-1]))
        self.assertNotIn("private-fragment", pack(resumed))
        log = json.loads(gzip.decompress((agent.log_path / "1/session.json.gz").read_bytes()))
        self.assertEqual(log["calls"][1]["text"], partial)
        self.assertTrue(any(e.get("trigger") == "truncated" for e in log["events"]))
        await agent.aclose()

    async def test_high_truncation_stops_cleanly_even_on_follow_up(self):
        requests, screen = [], Screen()

        def answer(req):
            requests.append(json.loads(req.content))
            return stream("key private-fragment", finish="length") if len(requests) <= 2 else stream("done ok")

        self.mock(answer, screen)
        agent = AsyncAgent(scope="desktop", api_key="offline")
        with self.assertRaises(RuntimeError):
            await agent.run("start")
        self.assertEqual(len(requests), 1)
        screen.frames.clear()
        with self.assertRaises(RuntimeError):
            await agent.run("continue")
        self.assertNotIn("private-fragment", pack(requests[1]))
        self.assertFalse(screen.sent)
        await agent.aclose()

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

    async def test_keepalive_does_not_extend_model_progress_deadline(self):
        class Idle(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield b": keep-alive\n\n"
                yield b'data: {"choices":[{"delta":{"role":"assistant"}}]}\n\n'
                for _ in range(25):
                    await asyncio.sleep(0.01)
                    yield b": keep-alive\n\n"

        screen = Screen()
        answer = MagicMock(return_value=httpx.Response(200, stream=Idle()))
        self.mock(answer, screen)
        agent = AsyncAgent(scope="desktop", api_key="offline")
        with (
            patch("computer_use_agent.async_agent.wire.OUTPUT_IDLE_SECONDS", 0.08),
            self.assertRaisesRegex(TimeoutError, "first_output"),
        ):
            await agent.run("read")
        self.assertEqual(answer.call_count, 1)
        self.assertFalse(screen.sent)

    async def test_stream_progress_is_not_a_total_limit_or_a_reasoning_leak(self):
        class Active(httpx.AsyncByteStream):
            async def __aiter__(self):
                for _ in range(5):
                    await asyncio.sleep(0.03)
                    yield b'data: {"choices":[{"delta":{"reasoning_content":"private"}}]}\n\n'
                yield stream("done OK").content

        events = []
        self.mock(lambda req: httpx.Response(200, stream=Active()), Screen())
        agent = AsyncAgent(scope="desktop", api_key="offline", on_event=lambda kind, **kw: events.append((kind, kw)))
        with patch("computer_use_agent.async_agent.wire.OUTPUT_IDLE_SECONDS", 0.1):
            self.assertEqual((await agent.run("read"))["answer"], "OK")
        self.assertEqual([data["phase"] for kind, data in events if kind == "model_progress"], ["reasoning", "text"])
        self.assertNotIn("private", str(events))
