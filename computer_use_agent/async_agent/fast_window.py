"""Fast's token window. Count model input separately from upload bytes."""

from __future__ import annotations

from math import ceil

from .fast_summary import SUMMARY_LIMIT, Summary, memory

METER = "usage-delta-1"
CONTEXT = 256 * 1024
PREPARE = CONTEXT * 80 // 100
INPUT_LIMIT = CONTEXT * 95 // 100
IMAGE_TOKENS = 1024
IMAGE_LIMIT = 600


def text_cost(text):
    # A conservative bound for new text, replaced by the server's usage on
    # the next call. Do not tokenize data URLs or file IDs as natural text.
    return len(text.encode("utf-8")) + 16


def message_cost(message):
    content = message["content"]
    if isinstance(content, str):
        return text_cost(content)
    return 16 + sum(text_cost(p["text"]) if p["type"] == "text" else IMAGE_TOKENS for p in content)


def growth_tokens(previous_tokens, previous_text, previous_images, delta_text, delta_images):
    """Estimate net growth after deduplication, from this conversation only."""
    # Allow for image tokens in the previous bill without assuming every
    # screenshot is full resolution. Leave 15% headroom on new text.
    ratio = (previous_tokens - previous_images * IMAGE_TOKENS // 2) / max(1, previous_text)
    rate = min(1.0, max(0.30, 1.15 * ratio))
    return ceil(max(0, delta_text) * rate) + max(0, delta_images) * IMAGE_TOKENS, rate


class FastWindow:
    def __init__(self, *, archive_layout=None):
        self.calibrate = archive_layout is None
        self.context = 1_000_000 if archive_layout == "verbatim" else CONTEXT
        self.limit = 950_000 if archive_layout == "verbatim" else INPUT_LIMIT
        self.prepare = self.limit if archive_layout == "verbatim" else PREPARE
        self.scope = None
        self.anchor = None
        self.stats = {}
        self.memo = None
        self.pending = None

    def begin(self, stage, users):
        if self.scope != (stage, users):
            self.anchor = None
            self.memo = self.pending = None
            self.scope = stage, users

    def finish(self, cid, result):
        job = self.pending
        if job is None or job.cid != cid:
            return  # The user or the delegated stage changed in flight.
        job.finished = True
        job.result = result.strip()
        if job.applied:
            self.memo = job.note()
            self.pending = None

    def estimate(self, log, turns, pairs, head, current):
        header = sum(map(message_cost, head))
        latest = message_cost(current)
        missing = set()
        weights = []
        for t, pair in zip(turns, pairs, strict=True):
            image = pair[0]["content"][0]["type"] != "text"
            if not image:
                missing.add(t.cut)
            weights.append(t.size + 80 + (IMAGE_TOKENS if image else 0))
        bound = header + latest + sum(weights)
        images = 1 + len(turns) - len(missing)
        text = bound - images * IMAGE_TOKENS
        rate = 1.0
        billed = None
        if turns and self.anchor:
            cid, count, absent, old_header, old_text = self.anchor
            calls = log.get("calls", ())
            if cid == turns[-1].call and count == len(turns) and 0 <= cid < len(calls):
                usage = calls[cid].get("usage") or {}
                billed = usage.get("prompt_tokens")
                if billed and self.calibrate:
                    old_images = count - len(absent)
                    growth, rate = growth_tokens(
                        billed,
                        old_text,
                        old_images,
                        text - old_text,
                        images - old_images,
                    )
                    bound = billed + growth
                elif billed:
                    # The prior prompt, including its current frame, became
                    # history. New images may appear after a file upload.
                    restored = len(absent - missing)
                    growth = latest + text_cost(turns[-1].output) + restored * IMAGE_TOKENS
                    bound = billed + growth + max(0, header - old_header)
        self.stats = {
            "context": self.context,
            "input_limit": self.limit,
            "previous_prompt_tokens": billed,
            "projected_tokens": bound,
            "before": len(turns),
            "prepare": self.prepare,
        }
        if self.calibrate:
            self.stats["tokens_per_byte"] = round(rate, 4)
            self.stats["text_units"] = text
            weights = [ceil((t.size + 80) * rate) + (0 if t.cut in missing else IMAGE_TOKENS) for t in turns]
        fixed = ceil((header + latest - IMAGE_TOKENS) * rate) + IMAGE_TOKENS
        return bound, weights, missing, fixed

    def project(self, log, call, turns, head, pairs, current):
        estimate, weights, missing, fixed = self.estimate(log, turns, pairs, head + memory(self.memo), current)
        drop = 0
        full = estimate >= self.limit
        job = self.pending
        minimum = 0
        total = sum(weights)
        if full and turns:
            # A large observation can jump both thresholds in one call.
            # Reserve the summary and the full AX base of the retained tail.
            room = max(0, self.limit - fixed - SUMMARY_LIMIT)
            historic = min(total, max(0, estimate - fixed))
            remaining = total
            for t, weight in zip(turns, weights):
                extra = max(0, len(t.full.encode()) - len(t.texts[0].encode()))
                extra = ceil(extra * self.stats.get("tokens_per_byte", 1.0))
                if remaining * historic <= (room - extra) * total:
                    break
                minimum += 1
                remaining -= weight
        if turns and estimate >= self.prepare and (job is None or (full and (job.applied or job.count < minimum))):
            # Freeze a prefix by weight. Keep it in Fast verbatim until the
            # actual pressure threshold, even if High finishes much earlier.
            target = total // 2
            freed = 0
            n = 0
            while n < len(weights) and freed < target:
                freed += weights[n]
                n += 1
            job = self.pending = Summary.prepare(call, max(n, minimum), self.memo, head[1:], turns, pairs, current)
        if full and job and not job.applied:
            drop = job.count
            self.memo = job.note()
            job.applied = True
            if job.finished:
                self.pending = None
            for _ in range(drop):
                missing.discard(turns.popleft().cut)
            if turns:
                turns[0] = turns[0].standalone()
                pairs[drop][0]["content"][-1]["text"] = turns[0].full
        head = head + memory(self.memo)
        header = sum(map(message_cost, head))
        text = header + message_cost(current) - IMAGE_TOKENS + sum(t.size + 80 for t in turns)
        self.anchor = call, len(turns) + 1, missing, header, text
        self.stats.update(
            dropped=drop,
            retained=len(turns),
            summary_through=self.memo and self.memo["through"],
            incomplete=self.memo and self.memo["incomplete"],
            source=job and job.source,
            prepared_through=job and job.through,
            summary_call=job and job.cid,
        )
        return [*head, *(m for pair in pairs[drop:] for m in pair), current]
