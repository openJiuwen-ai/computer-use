"""Exercise the real Serial transport without credentials, a network or a desktop."""

import asyncio
import base64
import gzip
import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx

from computer_use_agent.async_agent import pictures
from computer_use_agent.async_agent.archive import Archive
from computer_use_agent.async_agent.common import PROVIDERS, digest, pack
from computer_use_agent.async_agent.journal import Journal
from computer_use_agent.async_agent.wire import Trace, View

RAW = b"\xff\xd8\xffOffline screenshot"
ENCODED = base64.b64encode(RAW).decode("ascii")
IMAGE = {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + ENCODED}}
AX = {"type": "text", "text": "2 button West"}
OBSERVATION = {"role": "user", "content": [IMAGE, AX]}
ANSWER = {"role": "assistant", "content": "done ok"}
FRAME = SimpleNamespace(seq=4, image=ENCODED, view=SimpleNamespace(image=SimpleNamespace(jpeg=RAW)), observed_ms=0.1)


class Screens(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.enterContext(patch.dict(os.environ))
        os.environ.pop("CUA_DEEPSEEK_IMAGES", None)
        os.environ.pop("CUA_SCREEN_IMAGES", None)
        self.http = await self.enterAsyncContext(self.connect())
        self.enterContext(patch.object(pictures, "client", side_effect=lambda *_: self.connect()))
        self.raw_size = len(RAW)
        self.chat, self.posts, self.deleted = [], [], []
        self.faults, self.gate = [], None
        self.files = pictures.ScreenFiles(PROVIDERS["deepseek"], "offline")
        self.trace = self.start()
        self.journal = Journal()

    def connect(self):
        return httpx.AsyncClient(transport=httpx.MockTransport(self.reply))

    def start(self):
        trace = Trace(self.http, self.files.provider)
        self.files.begin(trace)
        return trace

    async def asyncTearDown(self):
        await self.files.finish()
        await self.files.close()

    async def reply(self, request):
        if request.method == "DELETE":
            self.deleted.append(request.url.path.split("/")[-1])
            return httpx.Response(200, json={"deleted": True})
        if str(request.url) == pictures.FILES:
            self.posts.append(request.content)
            if self.gate:
                await self.gate.wait()
            if self.faults:
                result = self.faults.pop(0)
                if isinstance(result, Exception):
                    raise result
                return result
            now = int(pictures.time())
            data = {
                "id": f"file-api-{len(self.posts)}",
                "purpose": "user_data",
                "bytes": self.raw_size,
                "created_at": now,
                "expires_at": now + 3600,
            }
            return httpx.Response(200, json=data)
        await request.extensions["trace"]("http11.send_request_body.complete", {})
        self.chat.append(request.content)
        await asyncio.sleep(0)
        usage = {"prompt_tokens": 75, "prompt_cache_hit_tokens": 30}
        chunks = [
            {"choices": [{"delta": {"reasoning_content": "hidden"}}]},
            {"choices": [{"delta": {"content": "done ok"}, "finish_reason": "stop"}]},
            {"choices": [], "usage": usage},
        ]
        return httpx.Response(200, content="".join(f"data: {pack(row)}\n\n" for row in chunks) + "data: [DONE]\n\n")

    async def ask(self, actor="fast", messages=None):
        view = View(actor, 4, FRAME, messages or [OBSERVATION])
        return await self.trace.call(self.journal, view)

    async def test_public_entry_uses_files_by_default_until_reset(self):
        from fixtures_async import Screen

        from computer_use_agent.async_agent import agent

        screen = Screen()
        self.raw_size = len(screen.image.jpeg)
        self.enterContext(patch.object(agent, "client", side_effect=lambda *_: self.connect()))
        self.enterContext(patch.object(agent, "Runtime", return_value=screen))
        assistant = agent.AsyncAgent(scope="desktop", api_key="offline")
        try:
            # The desktop panel applies its defaults even before the first turn.
            assistant.set_reasoning(high=True, fast=False)
            await assistant.run("read")
            screen.frames.clear()
            assistant.set_reasoning(high=False, fast=False)
            await assistant.run("read again")
            screen.frames.clear()
            assistant.set_reasoning(high=True, fast=True)
            await assistant.run("check")
            self.assertEqual(len(self.posts), 1)
            self.assertIn(b"data:image/jpeg", self.chat[0])
            self.assertEqual(self.chat[1].count(b"file-api-1"), 2)
            self.assertIn(b"2 button West", self.chat[1])
            self.assertNotIn(b"data:image/", self.chat[1])
            first, second, third = (json.loads(wire)["messages"] for wire in self.chat)
            # Only the just-uploaded image changes representation. Stable
            # references, the AX tree and public history remain byte-identical.
            self.assertEqual(first[0], second[0])
            self.assertEqual(first[-1]["content"][-1], second[1]["content"][-1])
            self.assertEqual(second, third[:-2])
            self.assertFalse(self.deleted)
            assistant.reset()
        finally:
            await assistant.aclose()
        self.assertEqual(self.deleted, ["file-api-1"])

    async def test_file_references_stay_bound_to_the_original_endpoint(self):
        other = replace(
            self.files.provider, endpoint="https://example.org/chat/completions", reasoning_modes=(True, False)
        )
        trace = Trace(self.http, other)
        self.files.begin(trace)
        self.assertIsNone(trace.screen_files)

    async def test_shared_wire_references_and_archived_original_followup(self):
        self.assertEqual(self.trace.log["fast_storage"], "file")
        first = await self.ask("think")
        self.assertEqual(first["image_usage"]["current_bytes"], len(ENCODED))
        history = [OBSERVATION, ANSWER, OBSERVATION]
        for actor in ("fast", "supervisor", "summary"):
            call = await self.ask(actor, history)
            self.assertEqual(call["image_usage"]["history_files"], 1)
            self.assertEqual(self.chat[-1].count(b"file-api-1"), 2)
            self.assertIn(b"2 button West", self.chat[-1])
        self.assertEqual(pack(history).count("data:image/"), 2)
        self.assertIn(RAW, self.posts[0])
        self.assertIn(b"3600", self.posts[0])
        self.assertIn(b"user_data", self.posts[0])
        await self.files.finish()
        self.files.retain([])
        self.assertEqual(self.files.images, {})
        self.trace = self.start()
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.trace.archive = Archive(folder, self.trace.log)
        try:
            await self.ask("think")
        finally:
            await self.trace.archive.close({"status": "reported"})
        log = json.loads(gzip.decompress((folder / "session.json.gz").read_bytes()))
        (call,) = log["calls"]
        self.assertEqual(call["body"].encode(), self.chat[-1])
        self.assertEqual(call["request"], digest(self.chat[-1]))
        self.assertEqual(call["image_usage"]["current_files"], 1)
        self.assertEqual(call["prompt_cache_miss_tokens"], 45)
        self.assertIsNotNone(call["ttft_ms"])
        self.assertNotIn("hidden", pack(log))
        self.assertEqual(log["screens"], {digest(RAW): ENCODED})
        self.assertEqual(log["screen_files"]["file-api-1"]["checksum"], digest(RAW))
        self.assertEqual(len(self.posts), 1)
        self.assertFalse(self.deleted)
        self.files.reset()
        await self.files.close()
        self.assertEqual(self.deleted, ["file-api-1"])

    async def test_pending_upload_never_blocks_or_repeats(self):
        self.gate = asyncio.Event()
        async with asyncio.timeout(1):
            await self.ask("think")
            await self.ask("fast", [OBSERVATION, ANSWER, OBSERVATION])
        self.assertEqual(self.chat[-1].count(b"data:image/"), 2)
        self.gate.set()
        await asyncio.gather(*self.files.tasks)
        await self.ask()
        self.assertIn(b"file-api-1", self.chat[-1])
        self.assertEqual(len(self.posts), 1)

    async def test_retry_only_storage_and_renew_expired_image(self):
        self.faults = [httpx.Response(503)]
        await self.ask()
        await asyncio.gather(*self.files.tasks)
        self.assertEqual((len(self.chat), len(self.posts)), (1, 2))
        await self.ask()
        self.assertIn(b"file-api-2", self.chat[-1])
        with patch.object(pictures, "time", return_value=pictures.time() + 3550):
            await self.ask()
            self.assertIn(b"data:image/", self.chat[-1])
            await self.ask()
            self.assertIn(b"file-api-3", self.chat[-1])
        self.assertEqual(len(self.posts), 3)
        await self.files.close()
        self.assertCountEqual(self.deleted, ["file-api-2", "file-api-3"])

    async def test_ambiguous_upload_never_replayed(self):
        self.faults = [httpx.ReadTimeout("lost acknowledgement")]
        await self.ask()
        await self.ask()
        self.assertEqual(len(self.posts), 1)
        self.assertIn(b"data:image/", self.chat[-1])
        self.assertFalse(self.files.owned)

    async def test_unverified_receipt_is_cleaned_up_but_never_used(self):
        self.faults = [httpx.Response(200, json={"id": "file-api-missing"})]
        await self.ask()
        await self.ask()
        self.assertIn(b"data:image/", self.chat[-1])
        await self.files.close()
        self.assertEqual(self.deleted, ["file-api-missing"])

    async def test_rejects_bad_id_and_checksum(self):
        self.faults = [httpx.Response(200, json={"id": "../bad"})]
        await self.ask()
        self.assertFalse(self.files.owned)
        self.files.retain([])
        await self.files.finish()
        self.trace = self.start()
        self.trace.log["frame_images"] = {"4": {"checksum": digest(b"other")}}
        await self.ask()
        self.assertEqual(len(self.posts), 1)
        self.assertFalse(self.files.owned)

    async def test_cancel_pending_upload_before_turn_closes(self):
        self.gate = asyncio.Event()
        await self.ask()
        await self.files.finish()
        self.assertFalse(self.files.tasks)
        (upload,) = [e for e in self.trace.log["events"] if e["kind"] == "screen_upload"]
        self.assertEqual(upload["error"], "cancelled")

    async def test_inline_override_keeps_pixels(self):
        os.environ["CUA_SCREEN_IMAGES"] = "inline"
        for provider in ("bailian", "deepseek"):
            self.files = pictures.ScreenFiles(PROVIDERS[provider], "offline")
            self.trace = self.start()
            self.assertEqual(self.trace.log["fast_storage"], "inline")
            await self.ask()
            self.assertIn(b"data:image/", self.chat[-1])
            self.assertFalse(self.posts)
