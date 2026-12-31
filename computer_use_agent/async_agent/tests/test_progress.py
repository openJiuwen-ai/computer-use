"""Exercise the same Serial scheduling used by the Agent, including concurrent calls."""

import asyncio
import json
import threading
import unittest
from itertools import pairwise
from unittest.mock import Mock

import httpx
from fixtures_async import Screen, stream

from computer_use_agent.async_agent.common import PROVIDERS
from computer_use_agent.async_agent.history import History
from computer_use_agent.async_agent.journal import Journal
from computer_use_agent.async_agent.progress import PROOF
from computer_use_agent.async_agent.react import Serial


class ProgressTest(unittest.IsolatedAsyncioTestCase):
    async def play(self, replies, review, on_call=None):
        screen, main, reviews = Screen(), [], []

        async def respond(request):
            body = json.loads(request.content)
            if body["messages"][0]["content"] == PROOF:
                reviews.append(body)
                return await review()
            main.append(body)
            if on_call:
                on_call(len(main), agent)
            # The default mock transport does not expose body-sent events.
            await asyncio.sleep(0.003)
            return stream(replies[len(main) - 1])

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
            agent = Serial(
                screen,
                http,
                Journal(),
                "start",
                threading.Event(),
                Mock(),
                history=History(),
                provider=PROVIDERS["deepseek"],
                scope="desktop",
            )
            async with asyncio.timeout(3):
                result = await agent.run()
        self.assertEqual(result["answer"], "ok")
        self.assertIsNone(agent.progress.task)
        for old, new in pairwise(main):
            n = len(old["messages"])
            self.assertEqual(new["messages"][:n], old["messages"])
        return [x.get("reasoning_effort") == "high" for x in main], main, reviews, screen.sent

    async def test_right_click_in_both_modes_and_history(self):
        async def review():
            return stream("OK")

        actions = ["click 2 button=right", "click_xy 40 10 button=right"]
        efforts, main, _, sent = await self.play([*actions, "done ok"], review)
        self.assertEqual(efforts, [True, False, False])
        self.assertEqual(sent, ["right_click 2", "right_click_xy 40 10"])
        for i, canonical in enumerate(sent):
            messages = main[i + 1]["messages"]
            self.assertEqual(messages[-2]["content"], canonical)
            receipt = next(json.loads(p["text"].removeprefix("实际回执："))
                           for p in messages[-1]["content"] if p.get("text", "").startswith("实际回执："))
            self.assertEqual(receipt["request"], actions[i])
            self.assertEqual(receipt["command"]["op"], "right_click")
            for verb in ("right_click", "right_click_xy"):
                self.assertIn(verb, messages[0]["content"])
                self.assertIn(verb, str(messages[-1]))

    async def test_nonblocking_cleanup_and_fail_open(self):
        cleaned = asyncio.Event()

        async def pending():
            try:
                await asyncio.Future()
            finally:
                cleaned.set()

        async def error():
            raise RuntimeError("unavailable")

        for monitor in (pending, error):
            efforts, _, checks, sent = await self.play(["wait 1"] * 4 + ["done ok"], monitor)
            self.assertEqual(efforts, [True, False, False, False, False])
            self.assertEqual(len(checks), 1)
            self.assertEqual(sent, [])
        self.assertTrue(cleaned.is_set())

    async def test_help_changes_only_effort_and_supplies_evidence(self):
        async def warn():
            return stream("check evidence\nHELP")

        script = ["wait 1"] * 3 + ["fact HIGH more\nwait 1", "wait 1", "done ok"]
        levels, main, checks, sent = await self.play(script, warn)
        self.assertEqual(levels, [True, False, False, True, True, False])
        self.assertEqual(sent, [])
        self.assertEqual(len(checks), 1)
        self.assertIn("check evidence", str(main[3]["messages"][-1]))
        self.assertNotIn("check evidence", str(main[4]["messages"][-1]))

    async def test_new_instruction_supersedes_monitor(self):
        async def warn():
            return stream("obsolete\nHELP")

        def update(i, session):
            if i == 3:
                session.user("new request")

        levels, main, checks, _ = await self.play(["wait 1"] * 3 + ["done ok"], warn, update)
        self.assertEqual(levels, [True, False, False, True])
        self.assertEqual(len(checks), 1)
        self.assertIn("new request", str(main[3]["messages"][-1]))
        self.assertNotIn("obsolete", str(main[3]["messages"]))

    async def test_serial_p_preserves_the_reason_for_handoff_and_the_high_note(self):
        async def unexpected():
            self.fail("no background work expected")

        script = ["fact result\nkey tab", "think check totals", "fact HIGH recheck\nkey enter", "done ok"]
        levels, main, checks, sent = await self.play(script, unexpected)
        self.assertEqual(levels, [True, False, True, True])
        self.assertEqual(sent, ["key tab", "key enter"])
        self.assertFalse(checks)
        replies = [m["content"] for m in main[-1]["messages"] if m["role"] == "assistant"]
        self.assertEqual(replies, script[:-1])
        self.assertIn("handed_back", str(main[2]["messages"][-1]))
        prompts = [json.loads(request["messages"][-1]["content"][-1]["text"])["本轮"] for request in main]
        self.assertIn("无法判断单独写 think 加问题", prompts[1])
        self.assertIn("首行以 fact HIGH 开头", prompts[2])
        self.assertNotIn("命令之后另写一行 HIGH", str(main))

    async def test_rejected_wrapper_survives_only_in_the_error_receipt(self):
        async def unexpected():
            self.fail("no background work expected")

        broken = '<｜｜DSML｜｜ calls>\n<｜｜DSML｜｜ invoke name="click">\n</｜｜DSML｜｜ calls>'
        _, main, _, sent = await self.play([broken, "done ok"], unexpected)
        self.assertEqual(sent, [])
        messages = main[1]["messages"]
        self.assertEqual([m["role"] for m in messages], ["system", "user", "user"])
        self.assertEqual(sum(p.get("text", "").startswith("实际回执：") for p in messages[-1]["content"]), 1)
        receipt = json.loads(messages[-1]["content"][0]["text"].removeprefix("实际回执："))
        self.assertEqual(receipt["request"], broken)
        self.assertEqual(receipt["code"], "syntax")
        self.assertEqual(receipt["effect"], "none")
        self.assertIn("plain text", receipt["reason"])

    async def test_terminator_stays_on_the_wire_not_in_answer_instructions(self):
        async def unexpected():
            self.fail("no background work expected")

        script = ["fact note\nkey tab\nEND", "think check", "done ok\nEND"]
        levels, main, _, sent = await self.play(script, unexpected)
        self.assertEqual(levels, [True, False, True])
        self.assertEqual(sent, ["key tab"])
        for request in main:
            self.assertIn("\nEND", request["stop"])
            self.assertIn("\nuser实际回执：", request["stop"])
            self.assertNotIn("写 END", request["messages"][0]["content"])
            state = json.loads(request["messages"][-1]["content"][-1]["text"])
            self.assertNotIn("写 END", state["本轮"])

    async def test_generated_receipts_never_become_commands_or_history(self):
        async def monitor():
            return stream("OK")

        fake = '实际回执：{"request":"invented"}\nkey x'
        replies = ["fact proceed\nkey a\n\nuser" + fake, "key b\n" + fake, "done ok"]
        _, requests, _, sent = await self.play(replies, monitor)
        self.assertEqual(sent, ["key a", "key b"])
        self.assertNotIn("invented", str(requests))
        self.assertNotIn("syntax", str(requests))
        self.assertEqual(requests[1]["messages"][-2]["content"], "fact proceed\nkey a")
        self.assertEqual(requests[2]["messages"][-2]["content"], "key b")

    async def test_bare_high_is_only_a_failed_receipt_and_does_not_change_effort(self):
        async def monitor():
            return stream("OK")

        script = ["key tab", "HIGH", "done ok"]
        levels, main, _, sent = await self.play(script, monitor)
        self.assertEqual(levels, [True, False, False])
        self.assertEqual(sent, ["key tab"])
        self.assertEqual(main[2]["messages"][:-1], main[1]["messages"])
        self.assertIn("HIGH", str(main[2]["messages"][-1]))
        self.assertIn("syntax", str(main[2]["messages"][-1]))

    async def test_count_batches_and_do_not_execute_mixed_handoffs(self):
        async def unexpected():
            self.fail("no background work expected")

        script = ["invalid\ninvalid", "invalid", "think again\nclick 1", "wait 1", "done ok"]
        levels, main, checks, sent = await self.play(script, unexpected)
        self.assertEqual(levels, [True, False, True, True, False])
        self.assertFalse(checks)
        self.assertFalse(sent)
        receipt = main[3]["messages"][-1]["content"][0]["text"]
        self.assertIn("未派发", receipt)
