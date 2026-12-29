"""Conversation-local screenshot storage. The transcript retains the original pixels."""

import asyncio
import base64
import os
import re
import warnings
from dataclasses import dataclass, replace
from time import time

import httpx

from .common import PROVIDERS, client, digest

FILES = "https://api.deepseek.com/files"
TTL = 3600


@dataclass
class Screenshot:
    checksum: str
    file_id: str | None = None
    expires: int = 0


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
            if part["type"] == "file":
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
        self.enabled = provider == PROVIDERS["deepseek"] and os.getenv("CUA_DEEPSEEK_IMAGES", "file") == "file"
        # URL keys reuse strings already held by history. Only the small
        # checksum -> receipt index needs to survive compaction.
        self.images = {}
        self.by_checksum = {}
        self.owned = set()
        self.tasks = set()
        self.started = set()
        self.cleanups = set()
        self.limit = None

    def begin(self, trace):
        active = self.enabled and trace.provider == self.provider
        trace.screen_files = self if active else None
        trace.log["fast_storage"] = "file" if active else "inline"
        self.limit = asyncio.Semaphore(2)

    async def _post(self, trace, raw, shot, attempt):
        response = await trace.http.post(
            FILES,
            data={"purpose": "user_data", "expires_after[anchor]": "created_at", "expires_after[seconds]": str(TTL)},
            files={"file": ("screen.jpeg", raw, "image/jpeg")},
            timeout=10,
        )
        attempt["status"] = response.status_code
        length = response.request.headers.get("Content-Length")
        if length:
            attempt["request_bytes"] = int(length)
        response.raise_for_status()
        info = response.json()
        fid = info["id"]
        if not re.fullmatch(r"file-api-[A-Za-z0-9_-]+", fid) or fid in self.owned:
            raise ValueError("Unexpected file identifier")
        # Even if metadata is incomplete, clean up our own acknowledged upload.
        self.owned.add(fid)
        for key in ("bytes", "purpose", "created_at", "expires_at"):
            attempt[key] = info.get(key)
        if info.get("purpose") != "user_data" or info.get("bytes") != len(raw):
            raise ValueError("Unconfirmed screenshot metadata")
        if info["expires_at"] - info["created_at"] != TTL or info["expires_at"] <= time() + 60:
            raise ValueError("Unconfirmed screenshot metadata")
        shot.file_id, shot.expires = fid, info["expires_at"]
        self._record(trace, shot)

    async def _upload(self, trace, url, shot):
        start, attempts, error = trace.now(), [], None
        try:
            raw = base64.b64decode(url.split(",", 1)[1], validate=True)
            if digest(raw) != shot.checksum:
                raise ValueError("Screenshot checksum mismatch")
            for delay in (0, 0.1, 0.25):
                if delay:
                    await asyncio.sleep(delay)
                async with self.limit:
                    await trace.fast_sent.wait()
                    attempt = {"start": trace.now()}
                    attempts.append(attempt)
                    try:
                        await self._post(trace, raw, shot, attempt)
                        return
                    except (httpx.HTTPError, OSError, ValueError, TypeError, KeyError) as exc:
                        attempt["error"] = type(exc).__name__
                        # A lost acknowledgement may already have created a file.
                        connect = isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout))
                        if not connect and attempt.get("status") not in (502, 503, 504):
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
                background=True,
                attempts=attempts,
                **info,
            )

    @staticmethod
    def _record(trace, shot):
        trace.log.setdefault("screen_files", {})[shot.file_id] = {"checksum": shot.checksum, "expires_at": shot.expires}

    def request(self, trace, view):
        """Project a snapshot for this request only. Never wait for storage."""
        messages = list(view.messages)
        now = time()
        for i, message in enumerate(messages):
            url = image_part(message)
            if not url:
                continue
            current = i == len(messages) - 1 and view.actor != "summary"
            shot = self.images.get(url)
            if shot is None:
                if not current:
                    continue
                key = trace.log["frame_images"][str(view.frame.seq)]["checksum"]
                shot = self.images[url] = self.by_checksum.setdefault(key, Screenshot(key))
            if shot.file_id and shot.expires <= now + 60:
                trace.event("screen_expired", previous=shot.file_id, checksum=shot.checksum)
                shot.file_id = None
                self.started.discard(shot.checksum)
            if not shot.file_id:
                if shot.checksum not in self.started:
                    self.started.add(shot.checksum)
                    task = asyncio.create_task(self._upload(trace, url, shot))
                    self.tasks.add(task)
                    task.add_done_callback(self.tasks.discard)
                if current:
                    trace.event("screen_direct", frame=view.frame.seq, checksum=shot.checksum)
                continue
            self._record(trace, shot)
            parts = list(message["content"])
            parts[-2] = {"type": "file", "file_id": shot.file_id}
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
                    response = await http.delete(f"{FILES}/{fid}", timeout=3)
                    if response.is_success and response.json().get("deleted") is True:
                        ids.discard(fid)
                except (httpx.HTTPError, ValueError, AttributeError):
                    pass  # Unconfirmed files still have the requested one-hour TTL.

        try:
            async with asyncio.timeout(4), client(self.provider, self.api_key) as http:
                await asyncio.gather(*(delete(http, fid) for fid in ids))
        except (httpx.HTTPError, OSError, ValueError) as exc:
            warnings.warn(f"Screenshot cleanup failed ({type(exc).__name__})")
        if ids:
            warnings.warn(f"{len(ids)} screenshot deletions unconfirmed. Requested 1h expiry.")

    def reset(self):
        """Clear the conversation immediately. Only delete IDs from our own uploads."""
        self.images.clear()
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
