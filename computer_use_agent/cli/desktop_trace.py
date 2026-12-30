# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Checkpoint the public desktop transcript independently of panel and device scheduling."""

import base64
import gzip
import json
import re
from concurrent.futures import ThreadPoolExecutor

from computer_use_agent.async_agent.archive import Archive
from computer_use_agent.async_agent.common import digest, pack

from .desktop_logs import ensure_conversation, private_file

# A writer waits on its queue throughout a turn. Never occupy the SDK's executor while idle.
ARCHIVE_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="desktop-log")
_PRIVATE = {
    "authorization",
    "apikey",
    "xapikey",
    "xgoogapikey",
    "headers",
    "audio",
    "inputaudio",
    "outputaudio",
    "reasoningcontent",
    "reasoningtext",
    "thoughtsignature",
    "signature",
    "accesstoken",
    "password",
}
_AUTH = re.compile(
    r'(?i)\b(?:(?:x-goog-api-key|x-api-key|api[_-]?key|authorization)["\x27]?\s*[:=]\s*["\x27]?'
    r'(?:(?:basic|bearer)\s+)?|bearer\s+)[^\s,;"\x27]+'
)
_IMAGE = "data:image/jpeg;base64,"


def scrub(value, secret):
    if isinstance(value, dict):
        return {
            key: scrub(item, secret)
            for key, item in value.items()
            if re.sub("[-_]", "", str(key).lower()) not in _PRIVATE or isinstance(item, (int, float))
        }
    if isinstance(value, (list, tuple)):
        return [scrub(item, secret) for item in value]
    if isinstance(value, str):
        if secret:
            value = value.replace(secret, "[redacted]")
        return _AUTH.sub("[redacted]", value)
    return value


def metrics(data, keys):
    return {k: data[k] for k in keys.split() if isinstance(data.get(k), (int, float))}


def labels(data, keys):
    return {
        k: data[k]
        for k in keys.split()
        if isinstance(data.get(k), str) and re.fullmatch(r"[A-Za-z0-9_ .:-]{1,64}", data[k])
    }


def call_info(c, *, output=True):
    return {
        **labels(c, "actor error finish timeout_phase header_retry cache_derived request code"),
        **(
            {"file_rejected": dict(metrics(c["file_rejected"], "status at"), **labels(c["file_rejected"], "request"))}
            if "file_rejected" in c
            else {}
        ),
        **({"raw_output": c.get("text", "")} if output else {}),
        "image_usage": metrics(
            c.get("image_usage", {}), "current_bytes current_files history_files history_inline history_inline_bytes"
        ),
        **metrics(
            c,
            "id frame through observed_ms status start body_start body_sent headers end ttft_ms headers_ms "
            "first_sse_ms first_text_ms first_reason_ms last_delta_ms stream_ms tail_ms usage_ms request_ms "
            "request_bytes timeout_seconds prompt_tokens prompt_cache_hit_tokens prompt_cache_miss_tokens "
            "completion_tokens reasoning_tokens total_tokens reasoning_chunks text_chunks sse_comments",
        ),
    }


def timing_events(log):
    for event in log.get("events", ()):
        kind = event.get("kind", "")
        if kind in {"published", "target_evidence", "history_correction", "window_binding"}:
            continue
        record = {
            "kind": kind,
            **metrics(
                event,
                "at frame call ms start dispatch end read_ms prepare_ms hybrid status observed_ms "
                "estimated pairs retained through sdk_frame delay_ms request_bytes bytes background reused",
            ),
            **labels(event, "op error trigger decision checksum code backend"),
        }
        if "attempts" in event:
            record["attempts"] = [
                dict(metrics(row, "start ms status request_bytes bytes created_at expires_at"), **labels(row, "error"))
                for row in event["attempts"]
                if isinstance(row, dict)
            ]
        failure = event.get("failure")
        if isinstance(failure, dict):
            record["failure"] = labels(failure, "code effect type stage")
        yield record


class DesktopTrace(Archive):
    """One queue per turn. Each complete gzip member remains readable after a process crash."""

    def __init__(self, folder, log, secret):
        self.secret = secret
        self.files = []
        self.image_refs = {}
        self.finished = False
        super().__init__(folder, log, executor=ARCHIVE_POOL)

    def checkpoint(self, kind, **data):
        if not self.finished and not self.worker.done():
            self.pending.put(("event", {"kind": kind, **data}, None))

    def request(self, meta, body):
        if not self.worker.done():
            self.pending.put(("request", meta.copy(), body))

    def runtime(self, events, zero):
        if not self.worker.done():
            self.pending.put(("sdk", events, zero))

    async def close(self, result):
        # The host drains the writer after delivering the visible answer, or before export/exit.
        self.end(result)

    def end(self, result):
        if not self.finished:
            self.checkpoint(
                "result", **{k: v for k, v in result.items() if k in ("status", "issued", "answer", "elapsed")}
            )
            self.finished = True
            self.pending.put(None)

    def _image(self, encoded):
        encoded_id = digest(encoded)
        if encoded_id in self.image_refs:
            return self.image_refs[encoded_id]
        raw = base64.b64decode(encoded, validate=True)
        key = digest(raw)
        path = self.folder / f"{key}.jpg"
        with private_file(path) as stream:
            stream.write(raw)
        self.files.append(path)
        self.image_refs[encoded_id] = "sha256:" + key
        return self.image_refs[encoded_id]

    def _body(self, node):
        if isinstance(node, list):
            for part in node:
                self._body(part)
        elif isinstance(node, dict):
            for name, value in node.items():
                if isinstance(value, str) and value.startswith(_IMAGE):
                    node[name] = _IMAGE + self._image(value.removeprefix(_IMAGE))
                elif (
                    name == "data"
                    and node.get("media_type", node.get("mimeType", node.get("mime_type"))) == "image/jpeg"
                ):
                    node[name] = self._image(value)
                else:
                    self._body(value)
        return node

    def _write(self):
        ensure_conversation(self.folder.parent)
        self.folder.mkdir(mode=0o700)
        path = self.folder / "trace.jsonl.gz"
        partial = path.with_suffix(".gz.partial")
        with private_file(partial) as stream:

            def append(row):
                raw = pack(scrub(row, self.secret)).encode() + b"\n"
                stream.write(gzip.compress(raw, compresslevel=1))
                stream.flush()

            for kind, meta, body in iter(self.pending.get, None):
                if kind == "screen":
                    self._image(body)
                elif kind == "event":
                    append(meta)
                elif kind == "sdk":
                    for event in meta:
                        append(_sdk_event(event, body))
                elif kind == "request":
                    append(
                        {"kind": "model_request", **call_info(meta, output=False), "body": self._body(json.loads(body))}
                    )
                else:
                    append({"kind": "model_response", **call_info(meta)})
            for event in self.log.get("journal", ()):
                if event["kind"] in {"error", "observation_error"}:
                    event = dict(event, data=labels(event["data"], "code status"))
                append({"kind": "journal", "event": event})
            for event in self.log.get("events", ()):
                if event["kind"] in {"target_evidence", "history_correction", "window_binding", "dispatch"}:
                    append({"kind": "evidence", "event": event})
            append(
                {
                    "kind": "images",
                    "frames": self.log.get("frame_images", {}),
                    "files": self.log.get("screen_files", {}),
                }
            )
        partial.rename(path)
        self.files.append(path)


def _sdk_event(event, zero):
    """Runtime timestamps share the model trace's perf_counter epoch. Exclude exception and request text."""
    row = {
        "kind": "sdk",
        "topic": event.kind,
        "seq": event.seq,
        "frame": event.frame_id,
        "at": round((event.at_ns - zero) / 1e6, 3),
    }
    if event.started_ns is not None:
        row["read_ms"] = round((event.at_ns - event.started_ns) / 1e6, 3)
    receipt = event.receipt
    if receipt:
        row.update(status=receipt.status, code=receipt.code, effect=receipt.effect)
        row["ms"] = round((receipt.finished_ns - receipt.started_ns) / 1e6, 3)
        if receipt.dispatch_ns is not None:
            row["dispatch"] = round((receipt.dispatch_ns - zero) / 1e6, 3)
    return row
