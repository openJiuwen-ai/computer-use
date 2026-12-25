"""Experimental Fast dialogue. Only prior completed public replies can enter history."""

from __future__ import annotations

import asyncio
import base64
import json
import re
from collections import deque
from dataclasses import dataclass, replace

import httpx

from . import END_HINT, END_STOP
from .common import pack
from .fast_window import IMAGE_LIMIT, FastWindow
from .images import image_url, mime
from .prompts import historical_tree

LOCATION = "Earlier images can establish what was visible at their own event. The most recent observation is separate from that history. For device actions use only its coordinates and element IDs. "
MIXED_LOCATION = LOCATION.replace("coordinates and element IDs", "coordinates, control names and element IDs")
MODES = ("chat-text", "chat-images")
FILES = "https://api.deepseek.com/files"
# Legacy v2–5 archive replay only.
PAIRS = 12
KEEP_PAIRS = PAIRS // 2
HISTORY_BYTES = 96 * 1024
# Leave room for the message envelope and AX in DeepSeek's 48 MiB body limit.
INLINE_BYTES = 46 * 1024**2
IMAGE_BYTES = 198 * 1024**2


def past_observation(text, *, pictures):
    """Bound a previous turn, without touching the actual decision or journal."""
    if len(text.encode()) <= 4096:
        return text
    state = json.loads(text)
    current = state["current"]
    # The current request already carries the active assignment and latest
    # work notes. A past image needs a short caption, not a second full tree.
    tree = current.get("tree", "")
    limit = 900 if pictures else 3200
    if len(tree) > limit:
        half = limit // 2
        current["tree"] = tree[:half] + "\n[excerpt]\n" + tree[-half:]
    prior = {"current": current, "history": state["history"]}
    return pack(prior)


def history_text(text, previous, *, work_delta=True):
    """Keep evidence and changed guidance. The active prompt stays verbatim."""
    raw = json.loads(text)
    state = {k: raw[k] for k in ("current", "history", "assignment", "work") if k in raw}
    full = pack(state)
    if not previous:
        return full, full
    base = json.loads(previous)
    if state.get("assignment") == base.get("assignment"):
        state.pop("assignment", None)
    old_work = base.get("work", {})
    work = state.pop("work", {})
    changes = {}
    for key in ("complete", "partial"):
        before = old_work.get(key)
        after = work.get(key)
        if before == after:
            continue
        if before and after and before["through"] == after["through"] and (after["text"].startswith(before["text"])):
            after = {"through": before["through"], "append": after["text"][len(before["text"]) :]}
        changes[key] = after
    if not work_delta and work != old_work:  # intermediate v6 wire format
        state["work"] = work
    elif changes:
        state["work_update"] = changes
    old, new = base["current"], state["current"]
    tree = new.get("tree")
    if isinstance(tree, str) and tree and isinstance(old.get("tree"), str):
        delta = historical_tree(tree, old["tree"].splitlines(keepends=True), old["event"])
        if isinstance(delta, dict):
            # historical_tree's original use is reverse chronological.
            # Our base is always the preceding, already visible decision.
            if "priorLines" in delta:
                delta["replaceLines"] = delta.pop("priorLines")
            if "insertPriorText" in delta:
                delta["insertText"] = delta.pop("insertPriorText")
            new["tree"] = delta
    return pack(state), full


@dataclass(frozen=True)
class Turn:
    cut: int
    frame: int
    texts: tuple
    output: str
    size: int
    users: int
    call: int | None
    image: str
    wire_bytes: int
    full: str

    def standalone(self):
        """Restore the base when the previous pair leaves the prompt."""
        texts = (self.full,)
        return replace(
            self,
            texts=texts,
            size=len(self.full.encode()) + len(self.output.encode()),
            wire_bytes=len(pack((texts, self.output)).encode()) + 256,
        )


class FastChat:
    def __init__(self, protocol, *, archive_layout=None):
        self.protocol = protocol
        self.turns = deque()
        self.archive_layout = archive_layout
        self.window = FastWindow(archive_layout=archive_layout)

    @property
    def last_cut(self):
        return self.turns[-1].cut if self.turns else 0

    def remember(self, decision, output, call=None):
        if decision.actor != "fast" or not decision.frame.image or not output.strip():
            return
        texts = tuple(p["text"] for p in decision.messages[-1]["content"] if p["type"] == "text")
        # T adds its delimiter only to the current request. History stays identical to A.
        if decision.stop == (END_STOP,):
            texts = (*texts[:-1], texts[-1].removesuffix(END_HINT))
        full = ""
        if decision.version >= 6 and self.archive_layout != "verbatim":
            prev = self.turns[-1].full if self.turns else None
            text, full = history_text(texts[0], prev, work_delta=self.archive_layout != "whole_work")
            texts = (text,)
        elif 4 <= decision.version <= 5:
            texts = (
                past_observation(texts[0], pictures=self.protocol == "chat-images"),
                *texts[1:],
            )
        size = sum(len(s.encode()) for s in (*texts, output))
        users = sum(m["role"] == "user" and isinstance(m["content"], str) for m in decision.messages)
        if decision.version == 5:
            # Evict a block before appending. Between compactions the oldest
            # history prefix stays byte-stable, even after the window filled.
            if len(self.turns) == PAIRS:
                while len(self.turns) > KEEP_PAIRS:
                    self.turns.popleft()
            total = size + sum(t.size for t in self.turns)
            if total > HISTORY_BYTES:
                while self.turns and total > HISTORY_BYTES // 2:
                    total -= self.turns.popleft().size
        elif decision.version < 5 and len(self.turns) == PAIRS:
            self.turns.popleft()
        self.turns.append(
            Turn(
                decision.cut,
                decision.frame.seq,
                texts,
                output,
                size,
                users,
                call,
                decision.frame.image,
                len(pack((texts, output)).encode()) + 256,
                full,
            )
        )

    def apply(self, d, log, boundary, call):
        if d.actor != "fast" or self.protocol not in MODES or not d.frame.image:
            return d
        system, *users, last = d.messages
        metered = d.version >= 6
        if metered:
            self.window.begin(boundary, len(users))
        if d.version >= 5:
            # Old stages must not consume the next stage's compaction budget.
            while self.turns and (self.turns[0].cut < boundary or self.turns[0].users != len(users)):
                self.turns.popleft()
        selected = []
        room = float("inf") if metered else HISTORY_BYTES
        for t in reversed(self.turns):
            if t.cut < boundary or t.users != len(users):
                break
            if t.size > room:
                if not selected and d.version >= 4:
                    # A single large receipt must not erase the latest pair.
                    # Keep the exact receipt in current.history instead.
                    obs = json.loads(t.texts[0])["current"]
                    caption = pack(
                        {
                            "current": {
                                "event": t.frame,
                                "observed_ms": obs["observed_ms"],
                            },
                            "history": [],
                        }
                    )
                    selected.append(replace(t, texts=(caption,)))
                break
            selected.append(t)
            room -= t.size
        intro = system["content"].replace(
            "Earlier observations retain text only.",
            "Each earlier user observation and assistant reply is historical. "
            + (MIXED_LOCATION if d.mixed_targets else LOCATION)
            + "Past replies are proposals, not receipts. Read actual effects from history.",
        )
        if not selected and not metered:
            return replace(d, messages=[dict(system, content=intro), *users, last])
        parts = last["content"]
        state = json.loads(parts[1]["text"])
        # A receipt can precede completion of the assistant stream. Use its
        # input cut, never response time, to include every intervening event.
        if metered:
            if selected:
                state["history"] = [e for e in state["history"] if e["seq"] > selected[0].cut]
        elif d.version >= 4:
            # Match actual covered event IDs. Retain an omitted receipt or
            # earlier cross-stage fact even when an oversized turn was elided.
            covered = {e["seq"] for t in selected for e in json.loads(t.texts[0])["history"]}
            state["history"] = [
                e
                for e in state["history"]
                if e["seq"] not in covered
                and (
                    e["seq"] > selected[-1].cut
                    or e["kind"] == "fact"
                    or (len(selected) == 1 and selected[0].size > HISTORY_BYTES)
                )
            ]
        else:
            state["history"] = [
                e
                for e in state["history"]
                if e["seq"] > selected[0].cut or (e["kind"] == "fact" and e["seq"] <= selected[-1].cut)
            ]
            existing_facts = {
                e["seq"] for t in selected for e in json.loads(t.texts[0])["history"] if e["kind"] == "fact"
            }
            state["history"] = [e for e in state["history"] if e["seq"] not in existing_facts]
        current = [parts[0], dict(parts[1], text=pack(state)), *parts[2:]]
        # Keep the actual failed requests, effects and errors in the user data.
        # Do not teach a rejected batch twice by also presenting it as a reply.
        receipts = {}
        for event in reversed(log.get("journal", ()) if selected else ()):
            if event["seq"] <= selected[-1].cut:
                break
            if event["seq"] <= d.cut and event["actor"] == "fast" and event["kind"] == "receipt":
                row = event["data"]
                receipts.setdefault(row["call"], []).append(row)
        history = []
        budget = INLINE_BYTES - len(d.frame.image) - len(pack([system, *users, *current[1:]]).encode())
        remaining = IMAGE_BYTES - len(d.frame.image) * 3 // 4
        images = IMAGE_LIMIT - 1
        if metered:
            # Include actual escaped history text and message envelopes in
            # the 48 MiB request-body budget, independent of the token meter.
            budget -= sum(t.wire_bytes for t in selected)
        for t in selected:
            content = [{"type": "text", "text": s} for s in t.texts]
            if self.protocol == "chat-images":
                key = log["frame_images"][str(t.frame)]["checksum"]
                image = t.image
                entry = log.get("fast_uploads", {}).get(key, {})
                size = len(image) * 3 // 4
                # A terminal failure must not force the same bitmap onto
                # every later request. Retain the latest pair and older text.
                unavailable = entry.get("failed_from", call + 1) <= call or entry.get("expired_from", call + 1) <= call
                if size <= remaining and (not metered or images > 0):
                    if entry.get("id") and entry["ready_from"] <= call < entry.get("expired_from", call + 1):
                        content.insert(0, {"type": "file", "file_id": entry["id"]})
                        remaining -= size
                        images -= 1
                    elif len(image) <= budget and (d.version < 5 or t is selected[0] or not unavailable):
                        content.insert(
                            0,
                            {
                                "type": "image_url",
                                "image_url": {"url": image_url(image)},
                            },
                        )
                        budget -= len(image)
                        remaining -= size
                        images -= 1
            pair = [{"role": "user", "content": content}]
            rows = receipts.get(t.call)
            if not rows or not all(
                row["status"] in {"error", "not sent"} and row.get("effect") == "none" for row in rows
            ):
                pair.append({"role": "assistant", "content": t.output})
            history.append(pair)
        if metered:
            messages = self.window.project(
                log,
                call,
                self.turns,
                [dict(system, content=intro), *users],
                list(reversed(history)),
                dict(last, content=current),
            )
            return replace(d, messages=messages)
        return replace(
            d,
            messages=[
                dict(system, content=intro),
                *users,
                *(m for pair in reversed(history) for m in pair),
                dict(last, content=current),
            ],
        )


class Uploads:
    """Upload only Fast decision frames. Never await storage before a decision."""

    def __init__(self, trace):
        self.trace = trace
        self.tasks = set()
        self.limit = asyncio.Semaphore(2)
        self.entries = trace.log.setdefault("fast_uploads", {})

    def submit(self, frame):
        if not frame.image:
            return
        key = self.trace.log["frame_images"][str(frame.seq)]["checksum"]
        if key in self.entries:
            return
        entry = self.entries[key] = {"frame": frame.seq, "queued": self.trace.now()}
        task = asyncio.create_task(self._post(entry, frame.image))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def expire(self):
        for entry in self.entries.values():
            if entry.get("id") and self.trace.now() - entry["start"] > 3500_000:
                entry.setdefault("expired_from", len(self.trace.log["calls"]))

    async def _post(self, entry, image):
        attempts = entry["attempts"] = []
        # Retry storage only. A lost acknowledgement may already have created
        # a file, so never retry an ambiguous read/write timeout.
        for delay in (0, 0.1, 0.25):
            if delay:
                await asyncio.sleep(delay)
            async with self.limit:
                if gate := getattr(self.trace, "fast_sent", None):
                    await gate.wait()
                attempt = {"start": self.trace.now()}
                attempts.append(attempt)
                entry.setdefault("start", attempt["start"])
                try:
                    media = mime(image)
                    raw = base64.b64decode(image, validate=True)
                    r = await self.trace.http.post(
                        FILES,
                        data={
                            "purpose": "user_data",
                            "expires_after[anchor]": "created_at",
                            "expires_after[seconds]": "3600",
                        },
                        files={"file": ("screen." + media.split("/")[1], raw, media)},
                        timeout=10,
                    )
                    attempt["status"] = r.status_code
                    r.raise_for_status()
                    fid = r.json()["id"]
                    if not re.fullmatch(r"file-api-[A-Za-z0-9_-]+", fid):
                        raise ValueError("Unexpected file identifier")
                    entry.update(
                        id=fid,
                        status=r.status_code,
                        ready_from=len(self.trace.log["calls"]),
                        ready=self.trace.now(),
                    )
                    return
                except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
                    attempt["error"] = type(exc).__name__
                    connection_failed = isinstance(
                        exc,
                        (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout),
                    )
                    if not connection_failed and attempt.get("status") not in (
                        502,
                        503,
                        504,
                    ):
                        break
                finally:
                    now = self.trace.now()
                    attempt["ms"] = now - attempt["start"]
                    entry["ms"] = now - entry["start"]
        entry.update(
            error=attempt["error"],
            status=attempt.get("status"),
            failed_from=len(self.trace.log["calls"]),
        )

    async def _delete(self, entry):
        async with self.limit:
            try:
                r = await self.trace.http.delete(FILES + "/" + entry["id"], timeout=3)
                entry["deleted"] = r.is_success and r.json().get("deleted") is True
                entry["delete_status"] = r.status_code
            except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
                entry["delete_error"] = type(exc).__name__

    async def close(self):
        # Unacknowledged uploads also expire automatically. Storage work must
        # not hold up cancellation or leave a task using the closed client.
        if self.tasks:
            _, pending = await asyncio.wait(tuple(self.tasks), timeout=0.6)
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
        try:
            async with asyncio.timeout(4):
                await asyncio.gather(*(self._delete(e) for e in self.entries.values() if e.get("id")))
        except TimeoutError:
            self.trace.event("fast_file_expiry_fallback")
