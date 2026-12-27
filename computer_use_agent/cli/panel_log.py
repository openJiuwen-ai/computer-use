# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Ordered local diagnostics for the developer desktop panel. Never capture new observations."""

import asyncio
import base64
import hashlib
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .journal import Journal


def _parts(blocks):
    """Only public text and fingerprints of the images already prepared for the model."""
    for part in blocks:
        if part.get("type") == "text":
            yield {"type": "text", "text": part["text"]}
        elif part.get("type") == "image_url":
            url = part["image_url"]["url"]
            if url.startswith("data:image/") and ";base64," in url:
                image = base64.b64decode(url.partition(",")[2], validate=True)
                yield {"type": "image", "bytes": len(image), "sha256": hashlib.sha256(image).hexdigest()}
            else:
                yield {"type": "image"}


class PanelLog:
    """One writer per conversation. A failed diagnostic must never change the task or its receipts."""

    def __init__(self, settings, notify):
        self.fields = {}
        self._notify = notify
        self._loop = asyncio.get_running_loop()
        self._failed = False
        self._previous = {}
        self._writer = None
        try:
            root = Path(os.getenv("COMPUTER_USE_LOG_DIR") or Path.home() / ".computer-use/logs")
            secrets = (settings.get("api_key"), (settings.get("model_client_config") or {}).get("api_key"))
            self._journal = Journal(root.absolute() / "panel", secrets=secrets)
            self.fields["tracePath"] = str(self._journal.directory / "events.jsonl")
            self._writer = ThreadPoolExecutor(max_workers=1, thread_name_prefix="panel-log")
        except OSError:
            self.fields["traceError"] = "无法创建本机轨迹，请检查日志目录和磁盘空间。"

    def _inputs(self, messages, number):
        # Ordinary messages are immutable after insertion. Only refer to objects still present
        # after context trimming, and keep at most the last input alive within this task.
        current = {}
        for i, message in enumerate(messages):
            # SystemMessage is rebuilt each round even when its prompt did not change.
            key = message.content if message.role == "system" and isinstance(message.content, str) else id(message)
            if key in self._previous:
                current[key] = self._previous[key]
                yield {"ref": current[key][1]}
                continue
            ref = f"{number}.{i}"
            current[key] = (message, ref)
            content = message.content
            yield {
                "id": ref,
                "role": message.role,
                "content": list(_parts(content)) if isinstance(content, list) else content,
            }
        self._previous = current

    def _report_failure(self):
        self.fields["traceError"] = "本机轨迹写入中断，已有记录可能不完整。"
        self._notify({"type": "trace_log", **self.fields})

    def _fail(self):
        if not self._failed:
            self._failed = True
            self._loop.call_soon_threadsafe(self._report_failure)

    def _write(self, kind, data):
        if self._failed:
            return
        try:
            if kind == "model_input":
                data["messages"] = list(self._inputs(data["messages"], data["round"]))
            elif kind == "observation":
                data["blocks"] = list(_parts(data["blocks"]))
            elif kind == "task_end":
                self._previous.clear()
            self._journal.record(kind, data)
        except Exception:  # noqa: BLE001 - a broken log must not break the panel or expose private exceptions
            self._previous.clear()
            self._fail()

    def record(self, kind, data):
        if self._writer and not self._failed:
            try:
                self._writer.submit(self._write, kind, data)
            except (RuntimeError, OSError):
                self._fail()

    async def close(self):
        if self._writer:
            await asyncio.to_thread(self._writer.shutdown)
            try:
                self._journal.close()
            except OSError:
                self._fail()
