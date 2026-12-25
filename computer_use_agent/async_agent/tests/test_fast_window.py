"""Offline Fast context checks. No desktop, key or remote service."""

import asyncio
import json
from dataclasses import replace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

import httpx
from fixtures_async import stream
from test_fast_chat import session, state

from computer_use_agent.async_agent.audit import verify
from computer_use_agent.async_agent.common import pack
from computer_use_agent.async_agent.fast_chat import FILES, history_text
from computer_use_agent.async_agent.fast_summary import SUMMARY
from computer_use_agent.async_agent.fast_window import CONTEXT, INPUT_LIMIT, PREPARE
from computer_use_agent.async_agent.images import image_usage


def advance(rt, tokens, text="help next"):
    cid = len(rt.t.log["calls"])
    d = rt.view("fast")
    rt.t.log["calls"].append({"usage": {"prompt_tokens": tokens}})
    rt.chat.remember(d, text, cid)
    rt.journal.add("fast", "receipt", call=cid, status="dispatched")
    return d


class Window(IsolatedAsyncioTestCase):
    async def test_meter_counts_net_text_growth_and_all_cache_hits(self):
        rt = session()
        await rt.observer.refresh()
        # Simulate a large persistent view and a mostly cached input. The
        # next prompt carries exactly one full copy and an AX delta.
        tree = "visible row\n" * 8500
        f = rt.observer.current
        rt.observer.current = replace(f, view=replace(f.view, text=pack({"tree": tree})))
        for i in range(2):
            advance(rt, 36000)
        rt.t.log["calls"][-1]["usage"].update(prompt_cache_hit_tokens=35000, prompt_cache_miss_tokens=1000)
        rt.view("fast")
        stats = rt.chat.window.stats
        self.assertEqual(stats["previous_prompt_tokens"], 36000)
        self.assertGreaterEqual(stats["projected_tokens"], 36000)
        self.assertLess(stats["projected_tokens"], 42000)
        self.assertLess(stats["tokens_per_byte"], 0.6)

    def test_history_deltas_are_lossless_and_current_text_stays_full(self):
        tree = "".join(f"line {i}\n" for i in range(300))
        note = {"through": 2, "frame": 1, "text": "first"}
        old = {"current": {"event": 1, "tree": tree}, "history": [], "work": {"partial": note}}
        base = history_text(pack(old), None)[1]
        new = dict(
            old,
            current={"event": 3, "tree": tree.replace("line 90\n", "updated\n")},
            work={"partial": dict(note, text="first\nsecond")},
        )
        encoded, full = history_text(pack(new), base)
        self.assertEqual(json.loads(full), new)
        delta = json.loads(encoded)
        lines = tree.splitlines(keepends=True)
        for index, line in delta["current"]["tree"]["replaceLines"].items():
            lines[int(index) - 1] = line
        self.assertEqual("".join(lines), new["current"]["tree"])
        self.assertEqual(delta["work_update"]["partial"]["append"], "\nsecond")
        self.assertNotIn("first", encoded)

    async def test_no_eviction_at_12_pairs_or_96_kib(self):
        rt = session()
        await rt.observer.refresh()
        for i in range(37):
            rt.journal.add("fast", "receipt", call=i, status="read", result="z" * 6000)
            advance(rt, 5000 * (i + 1))
        messages = rt.view("fast").messages
        self.assertEqual(sum(m["role"] == "assistant" for m in messages), 37)
        self.assertEqual(pack(messages).count("z" * 6000), 37)
        self.assertEqual(rt.chat.window.stats["dropped"], 0)
        self.assertEqual(rt.chat.window.stats["previous_prompt_tokens"], 185000)

    async def test_server_usage_and_new_observation_trigger_the_cut(self):
        rt = session()
        await rt.observer.refresh()
        for i in range(8):
            advance(rt, (i + 1) * 27000, f"help {i}")
        advance(rt, INPUT_LIMIT - 2500, "help keep")
        rt.journal.add("fast", "receipt", call=8, status="read", result="b" * 4096)
        d = rt.view("fast")
        stats = rt.chat.window.stats
        self.assertGreaterEqual(stats["projected_tokens"], INPUT_LIMIT)
        self.assertGreater(stats["dropped"], 0)
        self.assertEqual(d.messages[-2]["content"], "help keep")
        self.assertEqual(state(d.messages[-1])["history"][-1]["data"]["result"], "b" * 4096)

    async def test_media_limit_preserves_text_and_latest_visual_evidence(self):
        rt = session()
        for i in range(5):
            rt.actions.port.visible = (i, i, i)
            await rt.observer.refresh()
            advance(rt, 5000 * (i + 1), f"help {i}")
        with patch("computer_use_agent.async_agent.fast_chat.IMAGE_LIMIT", 3):
            messages = rt.view("fast").messages
        self.assertEqual(image_usage(messages)["history_inline"], 2)
        self.assertEqual(messages[2]["content"][0]["type"], "text")
        self.assertEqual(messages[-3]["content"][0]["type"], "image_url")
        self.assertEqual(messages[-1]["content"][0]["type"], "image_url")
        self.assertEqual(sum(m["role"] == "assistant" for m in messages), 5)

    async def test_no_usage_bounds_unseen_input_without_counting_base64_as_text(self):
        rt = session()
        await rt.observer.refresh()
        removed = 0
        for i in range(5):
            rt.chat.remember(rt.view("fast"), "help " + "q" * 200000, i)
            removed += rt.chat.window.stats["dropped"]
            rt.journal.add("fast", "receipt", call=i, status="dispatched")
        rt.view("fast")
        self.assertIsNone(rt.chat.window.stats["previous_prompt_tokens"])
        self.assertEqual(removed + rt.chat.window.stats["dropped"], 4)
        self.assertEqual(rt.chat.window.stats["retained"], 1)

    async def test_first_surviving_history_becomes_a_complete_base(self):
        rt = session()
        frame = await rt.observer.refresh()
        tree = "visible row\n" * 250
        view = replace(frame.view, text=pack({"tree": tree}))
        rt.observer.current = replace(frame, view=view)
        for i in range(8):
            advance(rt, INPUT_LIMIT if i == 7 else 25000 * i)
        self.assertIsInstance(json.loads(rt.chat.turns[-1].texts[0])["current"]["tree"], dict)
        d = rt.view("fast")
        self.assertEqual(state(d.messages[3])["current"]["tree"], tree)
        self.assertEqual(state(d.messages[-1])["current"]["tree"], tree)
        self.assertEqual(json.loads(rt.chat.turns[0].texts[0])["current"]["tree"], tree)
        self.assertIn("work", state(d.messages[3]))

    async def test_new_instruction_starts_a_fresh_meter(self):
        rt = session()
        await rt.observer.refresh()
        advance(rt, INPUT_LIMIT)
        rt.user("Read the current selection")
        d = rt.view("fast")
        self.assertIsNone(rt.chat.window.stats["previous_prompt_tokens"])
        self.assertEqual(rt.chat.window.stats["retained"], 0)
        self.assertNotIn("assistant", [m["role"] for m in d.messages])

    async def test_late_summary_cannot_cross_user_or_stage(self):
        for transition in ("stage", "user"):
            rt = session()
            await rt.observer.refresh()
            advance(rt, PREPARE)
            rt.view("fast")
            w = rt.chat.window
            w.pending.request(1, rt.journal, rt.observer.current, rt.owner)
            if transition == "stage":
                rt.stage = rt.journal.add("main", "assignment", instruction="Read").seq
            else:
                rt.user("Read the current selection")
            rt.view("fast")
            w.finish(1, "STALE")
            self.assertIsNone(w.memo)
            self.assertIsNone(w.pending)
            self.assertNotIn("STALE", pack(rt.view("fast").messages))


class AsyncSummary(IsolatedAsyncioTestCase):
    async def run_case(self, mode):
        # Drive the normal SSE, Fast task and journal with injected usage.
        # No threshold, instruction or future branch is sent to the model.
        self.assertEqual(CONTEXT, 256 * 1024)
        fast, summaries = [], []
        started, release = asyncio.Event(), asyncio.Event()
        usage = [
            50000,
            100000,
            160000,
            PREPARE,
            226000,
            240000,
            INPUT_LIMIT,
            PREPARE,
            230000,
            INPUT_LIMIT,
            121000,
        ]

        async def handle(req):
            if str(req.url).startswith(FILES):
                return httpx.Response(200, json={"id": "file-api-history", "deleted": True})
            body = json.loads(req.content)
            if body["messages"][0]["content"] == SUMMARY:
                summaries.append(body)
                if len(summaries) == 1:
                    started.set()
                    if mode == "late":
                        await release.wait()
                    if mode == "error":
                        return httpx.Response(503)
                return stream(f"MEMORY-{len(summaries)}")

            fast.append(body["messages"])
            index = len(fast)
            await req.extensions["trace"]("http11.send_request_body.complete", {})
            if index == 5:
                await started.wait()
                if mode != "late":
                    await rt.summarizer
            if index == 8 and mode == "late":
                # Seven physical submissions progressed while the response
                # was withheld. No device input was launched by the summary.
                self.assertEqual(rt.issued, 7)
                self.assertFalse(rt.summarizer.done())
                release.set()
                await rt.summarizer
            if index == 9:
                await rt.summarizer
            text = f"click_xy {index} 2" if index < len(usage) else "finish done"
            chunk = {
                "choices": [{"delta": {"content": text}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": usage[index - 1]},
            }
            return httpx.Response(200, content="data: " + pack(chunk) + "\n\ndata: [DONE]\n\n")

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http:
            rt = session(http=http)
            await rt.observer.refresh()
            try:
                async with asyncio.timeout(5), asyncio.TaskGroup() as group:
                    rt.group = group
                    await rt.operate_fast()
            finally:
                await rt.uploads.close()
        self.assertEqual(len(summaries), 2)
        self.assertEqual(rt.issued, 10)
        self.assertEqual(verify([rt.t.log])["submitted"], 10)
        for body in summaries:
            self.assertNotIn("tools", body)
            self.assertNotIn("stop", body)
            self.assertEqual(body["thinking"], {"type": "enabled"})
            self.assertEqual(body["reasoning_effort"], "high")
            self.assertIn("file-api-history", pack(body))
            self.assertNotIn("data:image", pack(body))
        self.assertIn("click_xy 1 2", pack(summaries[0]))
        self.assertNotIn("click_xy 4 2", pack(summaries[0]))
        self.assertNotIn("click_xy 1 2", pack(summaries[1]))
        self.assertIn("click_xy 4 2", pack(summaries[1]))
        self.assertNotIn("earlier_history", pack(fast[:7]))
        self.assertIn("click_xy 1 2", pack(fast[6]))
        self.assertNotIn("click_xy 1 2", pack(fast[7]))
        self.assertEqual(state(fast[7][2])["earlier_history"]["incomplete"], mode != "ready")
        self.assertEqual("MEMORY-1" in pack(fast[7]), mode == "ready")
        self.assertEqual("MEMORY-1" in pack(fast[8]), mode != "error")
        self.assertEqual("MEMORY-1" in pack(summaries[1]), mode != "error")
        self.assertIn("MEMORY-2", pack(fast[-1]))
        self.assertNotIn("MEMORY-1", pack(fast[-1]))
        self.assertEqual(state(fast[-1][2])["earlier_history"]["incomplete"], mode == "error")
        return rt.t.log

    async def test_ready_result_is_invisible_until_pressure_and_replay_is_exact(self):
        log = await self.run_case("ready")
        first = next(c for c in log["calls"] if c["actor"] == "summary")
        log["records"][first["pieces"][0]]["text"] = "tampered"
        with self.assertRaises(ValueError):
            verify([log])

    async def test_late_result_replaces_a_partial_record_without_blocking(self):
        await self.run_case("late")

    async def test_failure_is_explicit_and_does_not_stop_fast(self):
        await self.run_case("error")
