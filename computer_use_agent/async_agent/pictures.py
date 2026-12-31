"""Conversation-local screenshot storage. The transcript retains the original pixels."""

import asyncio
import base64
import os
import warnings
from dataclasses import dataclass, replace
from time import time

import httpx

from . import image_storage
from .common import client, digest
from .providers import capabilities

FILES = image_storage.FILES["deepseek"]


@dataclass
class Screenshot:
    checksum: str
    file_id: str | None = None
    expires: int = 0

    def part(self):
        if self.file_id is None:
            return None
        if self.file_id.startswith("oss://"):
            return {"type": "image_url", "image_url": {"url": self.file_id}}
        return {"type": "file", "file_id": self.file_id}


def image_part(message):
    """Serial places the screenshot immediately before its AX observation."""
    parts = message["content"]
    if isinstance(parts, list) and len(parts) >= 2 and parts[-2]["type"] == "image_url":
        return parts[-2]["image_url"]["url"]
    return None


def image_usage(messages):
    """Count the actual inline bytes on the wire, excluding data URL headers."""
    usage = {"current_bytes": 0, "history_files": 0, "history_inline": 0, "history_inline_bytes": 0}
    for index, message in enumerate(messages):
        parts = message["content"]
        if not isinstance(parts, list):
            continue
        current = index == len(messages) - 1
        for part in parts:
            if part["type"] == "file" or (
                part["type"] == "image_url" and part["image_url"]["url"].startswith("oss://")
            ):
                if current:
                    usage["current_files"] = 1
                else:
                    usage["history_files"] += 1
            elif part["type"] == "image_url":
                url = part["image_url"]["url"]
                size = len(url) - url.index(",") - 1
                if current:
                    usage["current_bytes"] += size
                else:
                    usage["history_inline"] += 1
                    usage["history_inline_bytes"] += size
    return usage


class ScreenFiles:
    def __init__(self, provider, api_key=None):
        self.provider, self.api_key = provider, api_key
        self.backend = capabilities(provider)["images"]
        mode = os.getenv("CUA_SCREEN_IMAGES")
        if mode is None and self.backend == "deepseek":
            mode = os.getenv("CUA_DEEPSEEK_IMAGES")
        self.enabled = self.backend != "inline" and mode in (None, "file")
        # URL keys reuse strings already held by history. Only the small
        # checksum -> receipt index needs to survive compaction.
        self.images = {}
        self.by_checksum = {}
        self.owned = set()
        self.tasks = set()
        self.started = {}
        self.cleanups = set()
        self.limit = None
        self.rejected = False

    def begin(self, trace):
        # Desktop effort preferences change between turns without changing the file service.
        storage_provider = replace(trace.provider, reasoning_modes=self.provider.reasoning_modes)
        active = self.enabled and not self.rejected and storage_provider == self.provider
        trace.screen_files = self if active else None
        trace.log["fast_storage"] = "file" if active else "inline"
        trace.log["image_backend"] = self.backend if active else "inline"
        self.limit = asyncio.Semaphore(2)

    def reject(self, trace):
        """An explicit model-side reference rejection leaves all original pixels available."""
        if trace.screen_files is not self:
            return
        self.rejected = True
        trace.screen_files = None
        trace.event("screen_rejected", backend=self.backend)

    async def upload(self, trace, raw):
        """Await the same upload as a background request, for a synthetic-image probe only."""
        if trace.screen_files is not self:
            return None
        key = digest(raw)
        shot = self.by_checksum.setdefault(key, Screenshot(key))
        task = self._schedule(trace, raw, shot, time())
        if task:
            await task
        return shot.part()

    def _schedule(self, trace, source, shot, now):
        if shot.file_id and shot.expires <= now + 60:
            trace.event("screen_expired", previous=shot.file_id, checksum=shot.checksum)
            shot.file_id = None
            self.started.pop(shot.checksum, None)
        if shot.file_id:
            return None
        if shot.checksum not in self.started:
            task = asyncio.create_task(self._upload(trace, source, shot))
            self.started[shot.checksum] = task
            self.tasks.add(task)
            task.add_done_callback(self.tasks.discard)
        return self.started[shot.checksum]

    async def _post(self, trace, raw, shot, attempt):
        async with asyncio.timeout(10):
            fid, expires = await image_storage.upload(trace.http, self.provider, self.backend, raw, attempt, self.owned)
        attempt.update(bytes=len(raw), expires_at=expires)
        if expires <= time() + 60:
            raise ValueError("Expired file receipt")
        shot.file_id, shot.expires = fid, expires
        self._record(trace, shot)

    async def _upload(self, trace, source, shot):
        start, attempts, error = trace.now(), [], None
        try:
            raw = source if isinstance(source, bytes) else base64.b64decode(source.split(",", 1)[1], validate=True)
            if digest(raw) != shot.checksum:
                raise ValueError("Screenshot checksum mismatch")
            for delay in (0, 0.1, 0.25):
                if delay:
                    await asyncio.sleep(delay)
                async with self.limit:
                    await trace.fast_sent.wait()
                    if self.rejected:
                        error = "rejected"
                        return
                    attempt = {"start": trace.now()}
                    attempts.append(attempt)
                    try:
                        await self._post(trace, raw, shot, attempt)
                        return
                    except (
                        httpx.HTTPError,
                        httpx.InvalidURL,
                        OSError,
                        ValueError,
                        TypeError,
                        KeyError,
                        AttributeError,
                        OverflowError,
                    ) as exc:
                        attempt["error"] = type(exc).__name__
                        # A lost acknowledgement may already have created a file.
                        connect = isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout))
                        acknowledged = 200 <= attempt.get("status", 0) < 300
                        if isinstance(exc, httpx.HTTPStatusError):
                            attempt["status"] = exc.response.status_code
                        if acknowledged or (not connect and attempt.get("status") not in (502, 503, 504)):
                            break
                    finally:
                        attempt["ms"] = trace.now() - attempt["start"]
            error = attempts[-1]["error"]
        except asyncio.CancelledError:
            error = "cancelled"
            raise
        except (ValueError, IndexError) as exc:
            error = type(exc).__name__
        finally:
            info = {
                k: v for k, v in (attempts[-1] if attempts else {}).items() if k in ("status", "request_bytes", "bytes")
            }
            if error:
                info["error"] = error
            trace.event(
                "screen_upload",
                checksum=shot.checksum,
                start=start,
                ms=trace.now() - start,
                background=not isinstance(source, bytes),
                backend=self.backend,
                attempts=attempts,
                **info,
            )

    @staticmethod
    def _record(trace, shot):
        trace.log.setdefault("screen_files", {})[shot.file_id] = {"checksum": shot.checksum, "expires_at": shot.expires}

    def request(self, trace, view):
        """Project a snapshot for this request only. Never wait for storage."""
        if trace.screen_files is not self:
            return view
        messages = list(view.messages)
        now = time()
        for i, message in enumerate(messages):
            url = image_part(message)
            if not url or url.startswith("data:image/png;"):
                continue
            current = i == len(messages) - 1 and view.actor != "summary"
            shot = self.images.get(url)
            if shot is None:
                if not current:
                    continue
                key = trace.log["frame_images"][str(view.frame.seq)]["checksum"]
                shot = self.images[url] = self.by_checksum.setdefault(key, Screenshot(key))
            if self._schedule(trace, url, shot, now):
                if current:
                    trace.event("screen_direct", frame=view.frame.seq, checksum=shot.checksum)
                continue
            self._record(trace, shot)
            parts = list(message["content"])
            parts[-2] = shot.part()
            messages[i] = dict(message, content=parts)
            if current:
                trace.event("screen_file", frame=view.frame.seq, file_id=shot.file_id, reused=True)
        return replace(view, messages=messages)

    def retain(self, messages):
        """Release old inline images when their messages have been compressed."""
        urls = map(image_part, messages)
        self.images = {url: self.images[url] for url in urls if url in self.images}

    async def finish(self):
        """Bound turn-end work before HTTP and archive close. Keep IDs for follow-ups."""
        try:
            if self.tasks and not asyncio.current_task().cancelling():
                await asyncio.wait(tuple(self.tasks), timeout=0.25)
        finally:
            pending = list(self.tasks)
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            self.tasks.clear()
            self.started.clear()

    async def _cleanup(self, ids):
        limit = asyncio.Semaphore(2)

        async def delete(http, fid):
            async with limit:
                try:
                    if await image_storage.deleted(http, self.backend, fid):
                        ids.discard(fid)
                except (httpx.HTTPError, OSError, ValueError, AttributeError):
                    pass

        try:
            async with asyncio.timeout(4), client(self.provider, self.api_key) as http:
                await asyncio.gather(*(delete(http, fid) for fid in ids))
        except (httpx.HTTPError, OSError, ValueError) as exc:
            warnings.warn(f"Screenshot cleanup failed ({type(exc).__name__})")
        if ids:
            warnings.warn(f"{len(ids)} {self.backend} screenshot deletions unconfirmed.")

    def reset(self):
        """Clear the conversation immediately. Only delete IDs from our own uploads."""
        self.rejected = False
        self.images.clear()
        self.started.clear()
        self.by_checksum.clear()
        if not self.owned:
            return
        ids, self.owned = self.owned, set()
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            asyncio.run(self._cleanup(ids))
        else:
            task = loop.create_task(self._cleanup(ids))
            self.cleanups.add(task)
            task.add_done_callback(self.cleanups.discard)

    async def close(self):
        self.reset()
        await asyncio.gather(*self.cleanups)
