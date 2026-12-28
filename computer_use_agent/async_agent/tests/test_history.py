"""Asynchronous prefix compaction must preserve the growing tail."""

import asyncio
import unittest
from unittest.mock import Mock

from computer_use_agent.async_agent.common import pack
from computer_use_agent.async_agent.history import History
from computer_use_agent.async_agent.react import SYSTEM
from computer_use_agent.async_agent.wire import View


class TestHistory(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.h = History(10000, files=Mock())
        self.log = Mock()
        self.next = {"role": "user", "content": "next"}

    def add(self, n):
        new = {"role": "user", "content": f"observation {n}"}
        self.h.commit(View("fast", n, None, self.h.request(SYSTEM, new)), f"action {n}", n)

    async def test_background_keeps_tail_and_later_commits(self):
        ready = asyncio.Event()
        frozen = []

        async def summarize(old):
            frozen.extend(old)
            await ready.wait()
            return "earlier evidence"

        for n in (2000, 4600, 8700):
            self.add(n)
            await self.h.prepare(self.next, summarize, self.log)
        self.assertIsNone(self.h.pending)
        self.add(9030)
        await self.h.prepare(self.next, summarize, self.log)
        await asyncio.sleep(0)
        self.assertEqual(frozen, self.h.messages[:4])
        self.add(9200)
        await self.h.prepare(self.next, summarize, self.log)
        self.assertEqual(len(self.h.messages), 10)
        self.add(9600)
        tail = self.h.messages[4:]
        waiter = asyncio.create_task(self.h.prepare(self.next, summarize, self.log))
        await asyncio.sleep(0)
        self.assertFalse(waiter.done())
        ready.set()
        self.assertTrue(await waiter)
        self.assertEqual(self.h.through, 9600)
        self.assertEqual(self.h.messages, tail)
        self.h.files.retain.assert_called_once_with(tail)
        self.assertIn("earlier evidence", pack(self.h.memo))
        self.assertEqual(
            [c.args[0] for c in self.log.call_args_list],
            ["compact_start", "compact_wait", "compact_apply"],
        )

    async def test_cancel_or_error_leaves_complete_history(self):
        self.add(9100)
        before = pack(self.h.messages)

        async def wait(_):
            await asyncio.Event().wait()

        await self.h.prepare(self.next, wait, self.log)
        await self.h.close_turn(self.log)
        self.assertEqual(pack(self.h.messages), before)

        async def failed(_):
            raise ValueError("service failure")

        self.add(9720)
        before = pack(self.h.messages)
        with self.assertRaisesRegex(ValueError, "service failure"):
            await self.h.prepare(self.next, failed, self.log)
        self.assertEqual(pack(self.h.messages), before)
        self.assertFalse(self.h.memo)
        self.h.files.retain.assert_not_called()
        self.assertIsNone(self.h.pending)
