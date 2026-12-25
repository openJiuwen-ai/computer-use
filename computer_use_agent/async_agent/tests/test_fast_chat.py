"""Dialogue contracts with simulated streams and a local in-memory device."""

import asyncio
import base64
import json
import unittest
from dataclasses import replace
from io import BytesIO
from unittest.mock import patch

import httpx
from fixtures_async import Window, response, stream, tool
from PIL import Image, JpegImagePlugin

from computer_use_agent.async_agent.audit import verify
from computer_use_agent.async_agent.common import pack
from computer_use_agent.async_agent.coordination import WORK
from computer_use_agent.async_agent.fast_chat import FILES, PAIRS
from computer_use_agent.async_agent.journal import Journal
from computer_use_agent.async_agent.prompts import AX_POINTER, BATCH, REVIEW, VALUE
from computer_use_agent.async_agent.runtime import Runtime, rows
from computer_use_agent.async_agent.sdk import Target, stamp
from computer_use_agent.async_agent.vision import encode, illustrated


def state(msg):
    return json.loads(next(p["text"] for p in msg["content"] if p["type"] == "text"))


def session(mode=None, http=None, **options):
    return Runtime(
        Window(),
        http,
        Journal(),
        "Select the visible target",
        asyncio.Event(),
        lambda *a, **k: None,
        fast_protocol=mode,
        **options,
    )


class Dialogue(unittest.IsolatedAsyncioTestCase):
    async def test_window_jpeg_binding_and_identical_wire_bytes(self):
        anchor = object()
        image = Image.new("RGB", (1920, 1080), "teal")
        png = encode(image.copy(), anchor, window=True)
        pic = encode(image, anchor, window=True, jpeg=True)
        self.assertEqual(pic.size, (1600, 900))
        with Image.open(BytesIO(pic.encoded)) as jpg:
            self.assertEqual(jpg.format, "JPEG")
            self.assertEqual(JpegImagePlugin.get_sampling(jpg), 0)
        for xy in [(0, 0), (800, 450), (1599, 899)]:
            self.assertEqual(pic.target(xy).point, png.target(xy).point)
            self.assertIs(pic.target(xy).anchor, anchor)

        async def read():
            return illustrated(None, pic, stamp(), {})

        posts = []

        async def handle(req):
            if req.method == "DELETE":
                return httpx.Response(200, json={"deleted": True})
            posts.append(req.content)
            return httpx.Response(200, json={"id": "file-api-jpeg"})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http:
            rt = session(http=http)
            rt.actions.port.read = read
            frame = await rt.observer.refresh()
            url = "data:image/jpeg;base64," + base64.b64encode(pic.encoded).decode()
            for actor in ("fast", "main", "state"):
                self.assertIn(url, pack(rt.view(actor).messages))
            rt.chat.remember(rt.view("fast"), "help sync", 0)
            self.assertEqual(pack(rt.view("fast").messages).count(url), 2)
            rt.uploads.submit(frame)
            await asyncio.gather(*rt.uploads.tasks)
            self.assertEqual(len(posts), 1)
            self.assertIn(b"image/jpeg", posts[0])
            self.assertIn(b'filename="screen.jpeg"', posts[0])
            self.assertIn(pic.encoded, posts[0])
            history = pack(rt.view("fast").messages)
            self.assertIn("file-api-jpeg", history)
            self.assertEqual(history.count(url), 1)
            await rt.uploads.close()

    async def test_s_targets_use_the_decision_frame_and_keep_repetitions(self):
        rt = session()
        frame = await rt.observer.refresh()
        for i, label in [(2, "7"), (7, "Open"), (8, "Open")]:
            frame.view.targets[i] = Target(i, "Button", (label,), (i * 5, 5, 4, 4), True, False, False, ())
        first = rt.view("fast")
        self.assertIn(VALUE + BATCH, first.messages[0]["content"])
        self.assertNotIn(AX_POINTER, first.messages[0]["content"])
        self.assertIn("click_xy", first.messages[0]["content"])
        self.assertIn("control names and element IDs", first.messages[0]["content"])
        self.assertNotIn("check", state(first.messages[-1]))
        rt.actions.port.visible = "blue"
        await rt.observer.refresh()
        await rt.actions.execute("fast", 0, frame, rows(['click "7"', "click 7", 'click "7"', "click 8"]))
        self.assertEqual([t.idx for t in rt.actions.port.sent], [2, 7, 2, 8])
        self.assertEqual(state(rt.view("fast").messages[-1])["check"], REVIEW)
        self.assertNotIn(VALUE, pack(rt.view("main").messages))
        self.assertNotIn("check", state(rt.view("state").messages[-1]))
        rt.user("Read the window")
        self.assertNotIn("check", state(rt.view("fast").messages[-1]))

    async def test_s_checks_pending_inputs_but_not_waits_or_rejections(self):
        rt = session()
        frame = await rt.observer.refresh()

        def current():
            return state(rt.view("fast").messages[-1])

        rt.journal.add("fast", "receipt", call=0, status="waited", frame=frame.seq)
        self.assertNotIn("check", current())
        rt.journal.add("fast", "submitted", call=1, frame=frame.seq)
        self.assertEqual(current()["check"], REVIEW)
        rt.journal.add("fast", "receipt", call=1, status="error", effect="none")
        self.assertNotIn("check", current())
        rt.journal.add("fast", "receipt", call=2, status="verified")
        self.assertEqual(current()["check"], REVIEW)
        rt.new_stage = True
        rt.delegate("delegate", {"instruction": "Read the current view"}, 3)
        self.assertNotIn("check", current())

    async def test_interleaved_receipts_and_instruction(self):
        rt = session("chat-text")
        old = await rt.observer.refresh()
        orig = rt.view("fast")
        out = "fact first\nclick_xy 24 18"
        # A receipt may precede the completed response.
        r = rt.journal.add("fast", "receipt", call=2, frame=old.seq, status="dispatched")
        rt.chat.remember(orig, out)
        rt.delegate("delegate", {"instruction": "Check again"}, 0)
        rt.actions.port.visible = "red"
        await rt.observer.refresh()
        now = rt.view("fast")
        self.assertEqual(
            [m["role"] for m in now.messages],
            ["system", "user", "user", "assistant", "user"],
        )
        self.assertEqual(now.messages[-2]["content"], out)
        self.assertNotIn(old.image, pack(now.messages))
        self.assertEqual(state(now.messages[-1])["assignment"]["instruction"], "Check again")
        self.assertIn(r.seq, [e["seq"] for e in state(now.messages[-1])["history"]])
        self.assertEqual(now.tools, [])
        self.assertEqual(now.private_sources, ())
        rt.chat.remember(now, "help next")
        third = rt.view("fast")
        self.assertNotIn(r.seq, [e["seq"] for e in state(third.messages[-1])["history"]])
        self.assertEqual(third.messages[:-3], now.messages[:-1])
        old_state = state(third.messages[-3])
        for key in ("current", "history", "assignment"):
            self.assertEqual(old_state[key], state(now.messages[-1])[key])
        self.assertNotIn("本次输出", old_state)
        rt.user("New instruction")
        self.assertNotIn("assistant", [m["role"] for m in rt.view("fast").messages])
        self.assertIn("New instruction", pack(rt.view("fast").messages))

    async def test_stage_and_size(self):
        rt = session("chat-images")
        await rt.observer.refresh()
        for i in range(PAIRS + 2):
            d = rt.view("fast")
            rt.chat.remember(d, "help " + str(i))
            rt.journal.add("fast", "help", text=str(i))
        msg = rt.view("fast").messages
        self.assertEqual(
            [m["content"] for m in msg if m["role"] == "assistant"],
            ["help " + str(i) for i in range(PAIRS + 2)],
        )
        with patch("computer_use_agent.async_agent.fast_chat.INLINE_BYTES", 0):
            self.assertEqual(pack(rt.view("fast").messages).count("data:image"), 1)
        rt.stage = rt.journal.add("main", "assignment", instruction="second").seq
        self.assertNotIn("assistant", [m["role"] for m in rt.view("fast").messages])

    async def test_frames_and_resumption(self):
        for mode in ("chat-text", "chat-images"):
            rt = session(mode)
            await rt.observer.refresh()
            rt.chat.remember(rt.view("fast"), "click_xy 1 2")
            a = rt.view("fast")
            rt.actions.port.future = "blue"
            self.assertEqual(a.messages, rt.view("fast").messages)
            rt.actions.port.visible = rt.actions.port.future
            await rt.observer.refresh()
            b = rt.view("fast")
            self.assertNotEqual(a.messages[-1], b.messages[-1])
            self.assertEqual(a.messages[:-1], b.messages[:-1])
            self.assertEqual(pack(b.messages).count("data:image"), 2 if mode == "chat-images" else 1)
            for role in ("state", "main", "worker-1", "reply-1"):
                self.assertNotIn("click_xy 1 2", pack(rt.view(role).messages))

    async def run_session(self, delay, **options):
        fast = []
        opened = asyncio.Event()
        unblock = asyncio.Event()
        files = []

        async def handle(req):
            if str(req.url).startswith(FILES):
                files.append(req.method)
                if req.method == "DELETE":
                    return httpx.Response(200, json={"deleted": True})
                self.assertIn(b"3600", req.content)
                opened.set()
                if delay:
                    await unblock.wait()
                return httpx.Response(200, json={"id": "file-api-test"})
            b = json.loads(req.content)
            if WORK in b["messages"][0]["content"]:
                self.assertNotIn("stop", b)
                return stream("Evidence")
            if b.get("tools"):
                self.assertNotIn("stop", b)
                self.assertEqual(b["reasoning_effort"], "high")
                if state(b["messages"][-1])["owner"] == "fast":
                    return tool("get_progress")
                return response(text="Done")
            self.assertNotIn("PRIVATE-SENTINEL", pack(b))
            if options:
                self.assertEqual(b["thinking"]["type"], "enabled")
                self.assertEqual(b["reasoning_effort"], options["fast_effort"])
                self.assertNotIn("temperature", b)
            else:
                self.assertEqual(b["thinking"]["type"], "disabled")
                self.assertNotIn("reasoning_effort", b)
                self.assertEqual(b["temperature"], 0)
            fast.append(b)
            if len(fast) == 1:
                # MockTransport does not emit httpcore's network callbacks.
                await req.extensions["trace"]("http11.send_request_body.started", {})
                await asyncio.sleep(0)
                self.assertFalse(opened.is_set())
                await req.extensions["trace"]("http11.send_request_body.complete", {})
                await opened.wait()
                text = "fact observed\nclick_xy 24 18"
            else:
                unblock.set()
                text = "finish done"
            return response(text=text) if options else stream(text)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http:
            rt = session(http=http, **options)
            result = await asyncio.wait_for(rt.run(), 3)
            self.assertEqual(result["status"], "reported")
        self.assertEqual(len(fast), 2)
        for body in fast:
            self.assertEqual(body["stop"], ["\nEND"])
            hint = "最后一条指令写完后另起一行写 END，作为文本结束符。"
            self.assertTrue(body["messages"][-1]["content"][-1]["text"].endswith(hint))
            self.assertEqual(pack(body["messages"]).count(hint), 1)
        self.assertEqual(rt.t.log["fast_targeting"], "progress-check")
        self.assertIn(VALUE + BATCH, fast[0]["messages"][0]["content"])
        self.assertNotIn("check", state(fast[0]["messages"][-1]))
        self.assertEqual(state(fast[1]["messages"][-1])["check"], REVIEW)
        for call in rt.t.log["calls"]:
            if call["actor"] == "state":
                self.assertEqual(json.loads(call["body"])["reasoning_effort"], "high")
        self.assertEqual(files, ["POST", "DELETE"])
        self.assertEqual(fast[1]["messages"][-2]["content"], "fact observed\nclick_xy 24 18")
        self.assertEqual(
            fast[1]["messages"][-3]["content"][0]["type"],
            "image_url" if delay else "file",
        )
        self.assertEqual(fast[1]["messages"][-1]["content"][0]["type"], "image_url")
        self.assertEqual(verify([rt.t.log])["submitted"], 1)
        self.assertNotIn("PRIVATE-SENTINEL", pack(rt.t.log))
        call = next(c for c in rt.t.log["calls"] if c["actor"] == "fast")
        self.assertLessEqual(call["body_start"], call["body_sent"])
        nxt = [c for c in rt.t.log["calls"] if c["actor"] == "fast"][1]
        self.assertEqual(nxt["image_usage"]["history_files"], int(not delay))
        self.assertEqual(nxt["image_usage"]["history_inline"], int(delay))
        self.assertEqual(nxt["image_usage"]["history_inline_bytes"] > 0, delay)
        rt.t.log["records"][call["pieces"][0]]["text"] += "\nwait 1"
        with self.assertRaises(ValueError):
            verify([rt.t.log])

    async def test_file(self):
        await self.run_session(False)

    async def test_fast_effort_and_private_stream(self):
        for effort in ("low", "high", "max"):
            with self.subTest(effort=effort):
                await self.run_session(False, fast_effort=effort)

    async def test_slow_upload_never_stalls_action(self):
        await self.run_session(True)

    async def test_history_prefix_is_stable_between_compactions(self):
        for version in (4, 5):
            rt = session()
            firsts = []
            previous = []
            for i in range(27):
                rt.actions.port.visible = (i, i, i)
                await rt.observer.refresh()
                d = replace(rt.view("fast"), version=version)
                old = d.messages[2:-1]
                if old:
                    firsts.append(old[1]["content"])
                    self.assertEqual(old[-1]["content"], f"help {i - 1}")
                    if previous and old[0] == previous[0]:
                        self.assertEqual(old[:-2], previous)
                previous = old
                rt.chat.remember(d, f"help {i}", i)
                rt.journal.add("fast", "receipt", call=i, status="dispatched")
            starts = [max(0, n - 12) for n in range(1, 27)]
            if version == 5:
                starts = [((n + 5) // 6) * 6 for n in starts]
            self.assertEqual(firsts, [f"help {n}" for n in starts])

    async def test_connect_failure_recovers_without_duplicate_uploads(self):
        attempts = []

        async def handle(req):
            if req.method == "DELETE":
                return httpx.Response(200, json={"deleted": True})
            attempts.append(req)
            if len(attempts) == 1:
                raise httpx.ConnectError("no connection")
            return httpx.Response(200, json={"id": "file-api-recovered"})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http:
            rt = session(http=http)
            frame = await rt.observer.refresh()
            first = rt.view("fast")
            rt.chat.remember(first, "help sync", 0)
            rt.uploads.submit(frame)
            rt.uploads.submit(frame)
            rt.t.log["calls"].append({})
            await asyncio.gather(*rt.uploads.tasks)
            e = next(iter(rt.uploads.entries.values()))
            self.assertEqual(len(attempts), 2)
            self.assertEqual(e["attempts"][0]["error"], "ConnectError")
            self.assertNotIn("error", e)
            self.assertEqual(e["ready_from"], 1)
            self.assertIn("file-api-recovered", pack(rt.view("fast").messages))
            # A later successful retry must not retroactively affect an older request.
            past = rt.chat.apply(first, rt.t.log, rt.stage, 0)
            self.assertNotIn("file-api-recovered", pack(past.messages))
            await rt.uploads.close()
            self.assertTrue(e["deleted"])

    async def test_failed_reply_is_not_an_example(self):
        for retry in ("none", "unknown", "partial"):
            rt = session()
            self.assertEqual(rt.fast_protocol, "chat-end")
            frame = await rt.observer.refresh()
            d = rt.view("fast")
            rt.chat.remember(d, "fact noticed\nclick 999", 2)
            rt.journal.add(
                "fast",
                "fact",
                text="fact noticed",
                call=2,
                through=d.cut,
                frame=frame.seq,
            )
            if retry == "partial":
                rt.journal.add(
                    "fast",
                    "receipt",
                    call=2,
                    status="dispatched",
                    frame=frame.seq,
                    request="click 2",
                )
            rt.journal.add(
                "fast",
                "receipt",
                call=2,
                status="error",
                effect="unknown" if retry == "unknown" else "none",
                frame=frame.seq,
                request="click 999",
                reason="invalid target",
            )
            nxt = rt.view("fast")
            self.assertEqual(
                [m["role"] for m in nxt.messages].count("assistant"),
                int(retry != "none"),
            )
            self.assertEqual(pack(nxt.messages).count("data:image/png;base64,"), 2)
            h = state(nxt.messages[-1])["history"]
            self.assertEqual(h[-1]["data"]["request"], "click 999")
            self.assertEqual(h[0]["kind"], "fact")
            rt.chat.remember(nxt, "help next", 3)
            later = rt.view("fast")
            self.assertEqual(
                sum(
                    r["kind"] == "fact"
                    for m in later.messages
                    if isinstance(m["content"], list)
                    for r in state(m)["history"]
                ),
                1,
            )

    async def test_v5_text_budget_compacts_a_block_and_keeps_the_latest_pair(self):
        rt = session()
        await rt.observer.refresh()
        with patch("computer_use_agent.async_agent.fast_chat.HISTORY_BYTES", 16000):
            for i in range(4):
                d = replace(rt.view("fast"), version=5)
                rt.chat.remember(d, f"help {i} " + "x" * 4000, i)
            self.assertLessEqual(sum(t.size for t in rt.chat.turns), 8000)
            self.assertTrue(rt.view("fast").messages[-2]["content"].startswith("help 3"))
            rt.chat.remember(replace(rt.view("fast"), version=5), "help next", 4)
            self.assertTrue(rt.view("fast").messages[-4]["content"].startswith("help 3"))

    async def test_permanent_rejection_and_ambiguous_timeout_are_not_retried(self):
        for status in (400, None):

            async def fail(req, status=status):
                if status is None:
                    raise httpx.ReadTimeout("unknown outcome")
                return httpx.Response(status)

            async with httpx.AsyncClient(transport=httpx.MockTransport(fail)) as http:
                rt = session(http=http)
                rt.uploads.submit(await rt.observer.refresh())
                await rt.uploads.close()
                entry = next(iter(rt.uploads.entries.values()))
                self.assertEqual(entry["status"], status)
                self.assertEqual(len(entry["attempts"]), 1)
                self.assertEqual(entry["failed_from"], 0)

    async def test_expiry_only_affects_subsequent_decisions(self):
        rt = session()
        frame = await rt.observer.refresh()
        rt.chat.remember(rt.view("fast"), "help sync", 0)
        key = rt.t.log["frame_images"][str(frame.seq)]["checksum"]
        entry = rt.uploads.entries[key] = {"id": "file-api-example", "ready_from": 0, "start": rt.t.now()}
        self.assertIn("file-api-example", pack(rt.view("fast").messages))
        rt.t.log["calls"].append({})
        entry["start"] -= 3600001
        rt.actions.port.visible = "blue"
        await rt.observer.refresh()
        latest = rt.view("fast")
        self.assertEqual(entry["expired_from"], 1)
        self.assertNotIn("file-api-example", pack(latest.messages))
        self.assertIn(frame.image, pack(latest.messages))
        rt.chat.remember(latest, "help next", 1)
        self.assertNotIn(frame.image, pack(rt.view("fast").messages))

    async def test_failed_storage_only_resends_latest_pair(self):
        async def fail(req):
            return httpx.Response(503)

        async with httpx.AsyncClient(transport=httpx.MockTransport(fail)) as http:
            rt = session("chat-images", http)
            frame = await rt.observer.refresh()
            rt.uploads.submit(frame)
            rt.chat.remember(rt.view("fast"), "help sync", 0)
            await rt.uploads.close()
            entry = next(iter(rt.uploads.entries.values()))
            self.assertEqual(entry["status"], 503)
            self.assertEqual(len(entry["attempts"]), 3)
            self.assertEqual(pack(rt.view("fast").messages).count("data:image"), 2)
            rt.actions.port.visible = "blue"
            await rt.observer.refresh()
            rt.chat.remember(rt.view("fast"), "help again", 1)
            later = pack(rt.view("fast").messages)
            self.assertNotIn(frame.image, later)
            self.assertIn("help sync", later)
