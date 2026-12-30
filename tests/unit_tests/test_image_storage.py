"""Vendor file protocols and their security boundaries, using only synthetic data."""

import asyncio
import base64
import json
import os
import unittest
from dataclasses import replace
from datetime import UTC, datetime
from time import time
from types import SimpleNamespace
from unittest.mock import patch

import httpx

from computer_use_agent.async_agent import pictures
from computer_use_agent.async_agent.common import PROVIDERS, Provider, digest, pack, resolve_provider
from computer_use_agent.async_agent.journal import Journal
from computer_use_agent.async_agent.wire import Trace, View

RAW = b"\xff\xd8\xffsynthetic.jpg"
AX = {"type": "text", "text": "Visible controls"}
INLINE = {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(RAW).decode()}}
OSS = "https://dashscope-file-mgr.oss-cn-beijing.aliyuncs.com"
GEMINI = "https://generativelanguage.googleapis.com"
GEMINI_FILE = GEMINI + "/v1beta/files/abc123"


def timestamp(seconds):
    return datetime.fromtimestamp(seconds, tz=UTC).isoformat().replace("+00:00", "Z")


class Storage(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ))
        for key in ("CUA_SCREEN_IMAGES", "CUA_DEEPSEEK_IMAGES"):
            os.environ.pop(key, None)
        self.requests = []
        self.responses = []
        self.enterContext(patch.object(pictures, "client", side_effect=lambda *_: self.client()))

    def client(self):
        def handle(request):
            self.requests.append(request)
            return self.responses.pop(0)

        return httpx.AsyncClient(
            headers={"Authorization": "Bearer secret", "x-goog-api-key": "secret", "Cookie": "token=secret"},
            transport=httpx.MockTransport(handle),
        )

    async def start(self, provider, *responses):
        self.responses.extend(responses)
        self.files = pictures.ScreenFiles(provider, "offline")
        # The panel sets its reasoning defaults after constructing the screenshot store.
        http = await self.enterAsyncContext(self.client())
        self.trace = Trace(http, replace(provider, reasoning_modes=(True, False)))
        self.files.begin(self.trace)
        self.addAsyncCleanup(self.files.close)
        self.addAsyncCleanup(self.files.finish)

    async def history_reference(self):
        obs = {"role": "user", "content": [INLINE, AX]}
        frame = SimpleNamespace(seq=1, observed_ms=0)
        self.trace.log["frame_images"] = {"1": {"checksum": digest(RAW)}}
        first = self.files.request(self.trace, View("think", 1, frame, [obs]))
        self.assertIs(first.messages[0], obs)
        await asyncio.gather(*self.files.tasks)
        followup = Trace(self.trace.http, replace(self.trace.provider, reasoning_modes=(False, True)))
        self.files.begin(followup)
        messages = [obs, {"role": "assistant", "content": "done"}, obs]
        view = self.files.request(followup, View("fast", 2, frame, messages))
        self.assertEqual(pictures.image_usage(view.messages)["history_files"], 1)
        self.assertEqual(obs["content"], [INLINE, AX])
        return view.messages[0]["content"][0]

    async def test_dashscope_signed_form_and_reference_preserve_ax_and_no_api_key(self):
        await self.start(PROVIDERS["bailian"], self.policy(), httpx.Response(200))
        obs = {"role": "user", "content": [INLINE, AX]}
        self.trace.log["frame_images"] = {"1": {"checksum": digest(RAW)}}
        view = View("think", 1, SimpleNamespace(seq=1, observed_ms=0), [obs])
        self.assertIs(self.files.request(self.trace, view).messages[-1], obs)
        await asyncio.gather(*self.files.tasks)
        view.messages.append(obs)
        projected = self.files.request(self.trace, view)
        policy, post = self.requests
        self.assertEqual(policy.url.params["model"], self.files.provider.model)
        self.assertEqual(policy.url.params["action"], "getPolicy")
        self.assertEqual(str(post.url).rstrip("/"), OSS)
        self.assertNotIn("secret", str(post.headers))
        self.assertIn(RAW, post.content)
        self.assertIn(b"private", post.content)
        self.assertNotIn("form-secret", pack(self.trace.log))
        part, ax = projected.messages[0]["content"]
        self.assertEqual(ax, AX)
        self.assertEqual(obs["content"][0], INLINE)
        url = part["image_url"]["url"]
        self.assertTrue(url.startswith("oss://dashscope-instant/test/"))
        self.assertIn(url[6:].encode(), post.content)
        self.assertEqual(self.trace.log["screen_files"][url]["checksum"], digest(RAW))
        self.assertEqual(pictures.image_usage(projected.messages)["history_files"], 1)
        self.assertEqual(pictures.image_usage(projected.messages)["current_files"], 1)
        self.assertFalse(self.files.owned)
        chunks = 'data: {"choices":[{"delta":{"content":"done ok"},"finish_reason":"stop"}]}\n\n'
        self.responses.extend(
            [httpx.Response(400, json={"error": {"code": "invalid_file_id"}}), httpx.Response(200, text=chunks)]
        )
        await self.trace.call(Journal(), view)
        referenced, inline = self.requests[2:]
        self.assertEqual(referenced.headers["X-DashScope-OssResourceResolve"], "enable")
        self.assertEqual(json.loads(referenced.content)["messages"], projected.messages)
        self.assertNotIn("X-DashScope-OssResourceResolve", inline.headers)
        self.assertEqual(json.loads(inline.content)["messages"], view.messages)
        self.assertIsNone(self.trace.screen_files)
        self.assertIsNone(await self.files.upload(self.trace, RAW))

    @staticmethod
    def policy(**fields):
        data = {
            "upload_host": OSS,
            "upload_dir": "dashscope-instant/test",
            "policy": "form-secret",
            "signature": "form-secret",
            "oss_access_key_id": "form-secret",
            "x_oss_object_acl": "private",
            "x_oss_forbid_overwrite": "true",
        }
        return httpx.Response(200, json={"data": {**data, **fields}})

    async def test_unsafe_policy_never_receives_pixels_or_credentials(self):
        for policy in (
            self.policy(upload_host=OSS + ".invalid"),
            self.policy(upload_host="https://other.oss-cn-beijing.aliyuncs.com"),
            self.policy(upload_dir="dashscope-instant/../invalid"),
            self.policy(x_oss_object_acl="public-read"),
            self.policy(x_oss_forbid_overwrite="false"),
        ):
            self.requests.clear()
            await self.start(PROVIDERS["bailian"], policy)
            self.assertIsNone(await self.files.upload(self.trace, RAW))
            self.assertEqual(len(self.requests), 1)
            self.assertNotIn(RAW, self.requests[0].content)
            self.assertIn("error", self.trace.log["events"][-1])

    async def test_custom_domain_stays_inline(self):
        for base, model in (
            ("https://api.openai.com.invalid/v1/responses", "gpt-5.4"),
            ("http://api.deepseek.com", "deepseek-flash"),
            ("https://api.deepseek.com:8443", "deepseek-flash"),
            ("https://api.openai.com/v1/chat/completions", "gpt-5.4"),
            ("https://dashscope.aliyuncs.com/compatible-mode/v1/responses", "qwen4-35b-a3b"),
            ("https://api.anthropic.com/v1/messages", "unknown-model"),
        ):
            await self.start(resolve_provider(base_url=base, model=model))
            self.assertFalse(self.files.enabled)
            self.assertIsNone(await self.files.upload(self.trace, RAW))
            self.assertFalse(self.requests)

    async def test_policy_rejection_has_status_but_no_body(self):
        await self.start(PROVIDERS["bailian"], httpx.Response(403, text="do-not-log"))
        self.assertIsNone(await self.files.upload(self.trace, RAW))
        (event,) = self.trace.log["events"]
        self.assertEqual(event["status"], 403)
        self.assertEqual(event["attempts"][0]["policy_status"], 403)
        self.assertNotIn("do-not-log", pack(self.trace.log))

    async def test_openai_vision_and_cleanup(self):
        now = int(time())
        info = {"id": "file-img", "bytes": len(RAW), "created_at": now, "expires_at": now + 3600, "purpose": "vision"}
        await self.start(
            resolve_provider(base_url="https://api.openai.com/v1/responses", model="gpt-5.4"),
            httpx.Response(200, json=info),
            httpx.Response(200, json={"id": info["id"], "deleted": True}),
        )
        self.assertEqual(await self.history_reference(), {"type": "file", "file_id": info["id"]})
        self.assertEqual(await self.files.upload(self.trace, RAW), {"type": "file", "file_id": info["id"]})
        await self.files.close()
        post, delete = self.requests
        self.assertEqual(str(post.url), "https://api.openai.com/v1/files")
        self.assertIn(b"vision", post.content)
        self.assertIn(b"expires_after[seconds]", post.content)
        self.assertEqual(delete.method, "DELETE")
        self.assertEqual(str(delete.url), str(post.url) + "/file-img")

    async def test_anthropic_expiry_and_delete_shape(self):
        now = int(time())
        info = {
            "id": "file_abc",
            "size_bytes": len(RAW),
            "mime_type": "image/jpeg",
            "created_at": timestamp(now),
            "expires_at": timestamp(now + 3600),
        }
        await self.start(
            resolve_provider(base_url="https://api.anthropic.com/v1/messages", model="claude-sonnet-4-6"),
            httpx.Response(200, json=info),
            httpx.Response(200, json={"id": info["id"], "type": "file_deleted"}),
        )
        self.assertEqual(await self.history_reference(), {"type": "file", "file_id": info["id"]})
        await self.files.close()
        post, delete = self.requests
        self.assertIn(b"expires_in_seconds", post.content)
        self.assertEqual(str(delete.url), "https://api.anthropic.com/v1/files/file_abc")

    async def test_ark_waits_for_active_then_deletes_original_id(self):
        now = int(time())
        info = {
            "id": "file-abc",
            "bytes": len(RAW),
            "purpose": "user_data",
            "mime_type": "image/jpeg",
            "created_at": now,
            "expire_at": now + 86460,
        }
        await self.start(
            Provider("custom", "https://ark.cn-beijing.volces.com/api/v3/chat/completions", "doubao-seed-2-0-pro"),
            httpx.Response(200, json={**info, "status": "processing"}),
            httpx.Response(200, json={**info, "status": "active"}),
            httpx.Response(200, json={"id": info["id"], "deleted": True}),
        )
        self.assertEqual(await self.history_reference(), {"type": "file", "file_id": info["id"]})
        await self.files.close()
        post, get, delete = self.requests
        self.assertIn(b"expire_at", post.content)
        self.assertEqual(str(get.url), "https://ark.cn-beijing.volces.com/api/v3/files/file-abc")
        self.assertEqual(get.url, delete.url)
        self.assertEqual(get.method, "GET")

    async def test_gemini_resumable_two_hops_only_first_gets_key(self):
        info = {
            "name": "files/abc123",
            "uri": GEMINI_FILE,
            "sizeBytes": str(len(RAW)),
            "mimeType": "image/jpeg",
            "expirationTime": timestamp(time() + 172800),
            "state": "ACTIVE",
        }
        await self.start(
            resolve_provider(base_url=GEMINI, model="gemini-2.5-pro"),
            httpx.Response(200, headers={"x-goog-upload-url": GEMINI + "/upload/v1beta/files?upload_id=hidden"}),
            httpx.Response(200, json={"file": info}),
            httpx.Response(200, json={}),
        )
        self.assertEqual(await self.history_reference(), {"type": "file", "file_id": GEMINI_FILE})
        await self.files.close()
        start, post, delete = self.requests
        self.assertEqual(start.headers["x-goog-upload-command"], "start")
        self.assertNotIn("secret", str(post.headers))
        self.assertEqual(post.headers["x-goog-upload-command"], "upload, finalize")
        self.assertEqual(post.content, RAW)
        self.assertEqual(str(delete.url), GEMINI_FILE)
        self.assertNotIn("hidden", pack(self.trace.log))

    async def test_ark_foreign_polled_id_is_never_used_or_deleted(self):
        await self.start(
            resolve_provider(base_url="https://ark.cn-beijing.volces.com/api/v3", model="doubao-seed-2-0-pro"),
            httpx.Response(201, json={"id": "file-own", "status": "processing"}),
            httpx.Response(200, json={"id": "file-other", "status": "active"}),
            httpx.Response(200, json={"id": "file-own", "deleted": True}),
        )
        self.assertIsNone(await self.files.upload(self.trace, RAW))
        self.assertEqual(self.files.owned, {"file-own"})
        await self.files.close()
        self.assertEqual([r.method for r in self.requests], ["POST", "GET", "DELETE"])
        self.assertTrue(self.requests[-1].url.path.endswith("/file-own"))

    async def test_gemini_foreign_resumable_session_falls_back(self):
        await self.start(
            resolve_provider(base_url=GEMINI, model="gemini-2.5-pro"),
            httpx.Response(200, headers={"x-goog-upload-url": "https://relay.invalid/upload/v1beta/files?upload_id=x"}),
        )
        self.assertIsNone(await self.files.upload(self.trace, RAW))
        self.assertEqual(len(self.requests), 1)
        self.assertNotIn(RAW, self.requests[0].content)
