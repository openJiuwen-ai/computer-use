# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Application-owned logs only. No real model, screen, home directory or SDK logs."""

import asyncio
import base64
import gzip
import json
import os
import time
import zipfile
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from computer_use.errors import ComputerUseError
from computer_use.realtime_interface import Event

from computer_use_agent.async_agent import AsyncAgent
from computer_use_agent.async_agent.common import digest, pack
from computer_use_agent.async_agent.tests.fixtures_async import Screen, stream
from computer_use_agent.cli import desktop_activity as desktop


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setenv("CUA_DEEPSEEK_IMAGES", "inline")


def read_events(path):
    return [json.loads(line) for line in gzip.decompress(path.read_bytes()).splitlines()]


def run_turn(monkeypatch):
    sent, alerts = [], []
    screen = Screen()
    screen.events_since = lambda: (Event(25, time.perf_counter_ns(), "capture_error", 2, detail="NEVER"),)
    activity = desktop.Activity(uuid4().hex, "deepseek", secret="fake-key")

    def answer(req):
        sent.append(req.content)
        return stream("fact read first\nclick 2" if len(sent) == 1 else "done West", reason="SECRET-THOUGHT")

    def connect(provider, key):
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), headers={"Authorization": "Bearer " + key})

    monkeypatch.setattr("computer_use_agent.async_agent.agent.client", connect)

    async def turn():
        agent = AsyncAgent(
            scope="desktop",
            api_key="fake-key",
            runtime_factory=lambda *a, **kw: screen,
            on_event=lambda k, **data: activity.observe(agent, k, data),
            archive_factory=activity.archive,
        )
        activity.start(1)
        activity.frontend("input", source="keyboard", text="NEVER", audio="NEVER")
        result = await agent.run("choose a location")
        assert result["answer"] == "West"
        activity.finish(1, "answered", alerts.append)
        await activity.flush()
        await agent.aclose()

    asyncio.run(turn())
    assert not alerts
    return activity.folder, sent, screen.image.jpeg


def test_failed_observation_keeps_sdk_code_and_effect_without_private_detail():
    activity = desktop.Activity(uuid4().hex, "deepseek")
    exc = RuntimeError("private observation")
    exc.__cause__ = ComputerUseError({
        "code": "stale_target", "effect": "none", "target": "private window", "detail": "private error",
    })
    activity.failed(exc, "device", "capture failed")
    assert activity.failure["cause"]["code"] == "stale_target"
    assert activity.failure["cause"]["effect"] == "none"
    assert "private" not in pack(activity.failure)


def test_public_requests_reconstruct_and_default_export_is_content_free(monkeypatch):
    folder, sent, jpeg = run_turn(monkeypatch)
    summary = json.loads((folder / "1.json").read_bytes())
    assert summary["conversation"] == folder.name and summary["revision"] == 1
    assert summary["calls"][0]["prompt_cache_miss_tokens"] == 76
    assert summary["calls"][0]["cache_derived"] == "miss"
    assert "West" not in pack(summary)
    assert summary["inputs"][0]["status"] == "dispatched"
    events = read_events(folder / "1/trace.jsonl.gz")
    images = list(folder.rglob("*.jpg"))
    (sdk,) = [e for e in events if e["kind"] == "sdk"]
    assert (sdk["seq"], sdk["topic"], sdk["frame"]) == (25, "capture_error", 2)
    assert len(images) == 1 and images[0].read_bytes() == jpeg
    encoded = base64.b64encode(jpeg).decode()
    assert encoded not in pack(events)
    requests = [e for e in events if e["kind"] == "model_request"]
    assert len(requests) == len(sent) == 2
    for event, original in zip(requests, sent, strict=True):
        assert pack(event["body"]).replace("sha256:" + digest(jpeg), encoded).encode() == original
    assert "button West" in pack(events) and "choose a location" in pack(events)
    for value in ("NEVER", "fake-key", "SECRET-THOUGHT"):
        assert value not in pack([summary, events])
    with zipfile.ZipFile(desktop.export_activity(folder)) as z:
        assert z.namelist() == ["1.json"]
        assert "West" not in z.read("1.json").decode()
    with zipfile.ZipFile(desktop.export_activity(folder, detailed=True)) as z:
        assert "1/trace.jsonl.gz" in z.namelist()
        assert z.read(images[0].relative_to(folder).as_posix()) == jpeg


def test_local_maintenance_respects_age_ownership_and_pins(monkeypatch, tmp_path):
    folder, _, _ = run_turn(monkeypatch)
    root = desktop.activity_root()
    exported = desktop.export_activity(folder, detailed=True)
    foreign = root / uuid4().hex / "1.json"
    foreign.parent.mkdir()
    foreign.write_text("unmanaged")
    (folder / "1/foreign.txt").write_text("other")
    (folder / "1/trace.jsonl.gz.partial").write_text("in use")
    (root / uuid4().hex).symlink_to(tmp_path)
    stats = desktop.log_stats()
    assert all(stats[k] > 0 for k in ("summary_bytes", "detail_bytes", "image_bytes"))
    assert stats["expired_bytes"] == stats["removed_bytes"] == 0
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + 4 * 86400)
    assert desktop.clean_logs()["removed_bytes"] == stats["image_bytes"]
    assert (folder / "1/trace.jsonl.gz").exists()
    monkeypatch.setattr(time, "time", lambda: now + 9 * 86400)
    assert desktop.clean_logs()["removed_bytes"] == stats["detail_bytes"]
    (folder / ".keep").touch()
    monkeypatch.setattr(time, "time", lambda: now + 31 * 86400)
    assert desktop.clean_logs()["removed_bytes"] == 0
    (folder / ".keep").unlink()
    assert desktop.clean_logs()["removed_bytes"] > 0
    assert not (folder / "1.json").exists()
    assert exported.exists() and foreign.exists()
    assert (folder / "1/foreign.txt").exists() and (folder / "1/trace.jsonl.gz.partial").exists()


def test_background_sdk_only_manages_known_completed_files(tmp_path, monkeypatch):
    key = uuid4().hex
    sdk = desktop.sdk_log_root() / key
    sdk.mkdir(parents=True)
    name = f"2026-12-29T01-20-31-000Z-{uuid4()}.jsonl"
    owned = sdk / name
    owned.write_text('{"kind":"session","sdkVersion":"0.0.1"}\n')
    unrelated = sdk / "other.jsonl"
    unrelated.write_text("other")
    linked = sdk / f"2026-12-29T01-20-32-000Z-{uuid4()}.jsonl"
    linked.symlink_to(unrelated)
    outside = tmp_path / name
    outside.write_text("other SDK")
    assert not desktop.clean_logs()["removed_bytes"]
    desktop.complete_sdk_logs(key)
    assert desktop.log_stats()["sdk_bytes"] == owned.stat().st_size
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + 10 * 86400)
    desktop.clean_logs()
    assert not owned.exists()
    assert outside.exists() and unrelated.exists() and linked.is_symlink()


def test_background_and_crash_markers_have_no_credential_fields():
    activity = desktop.BackgroundActivity(
        uuid4().hex, "custom", secret="demo-secret", model="lab", protocol="responses"
    )
    alerts = []

    async def work():
        activity.start(3, goal="look")
        activity.event({"kind": "model_start", "round": 1, "atMs": 1})
        activity.event({"kind": "output", "round": 1, "atMs": 6, "tokens": 7, "text": "demo-secret public"})
        activity.event({"kind": "tool_start", "round": 1, "atMs": 8, "name": "read", "callId": "abc"})
        activity.event({"kind": "error", "round": 1, "atMs": 9, "text": "NEVER", "callId": "abc"})
        pending = activity.folder / "3/trace.jsonl.gz.partial"
        async with asyncio.timeout(3):
            while not pending.exists() or b"tool_start" not in gzip.decompress(pending.read_bytes()):
                await asyncio.sleep(0.01)
        assert desktop.export_activity(activity.folder, detailed=True) is None
        activity.finish(3, "error", alerts.append)
        await activity.flush()

    asyncio.run(work())
    assert not alerts
    content = pack(read_events(activity.folder / "3/trace.jsonl.gz"))
    assert "NEVER" not in content and "demo-secret" not in content and "public" in content
    assert os.stat(activity.folder / "3/trace.jsonl.gz").st_mode & 0o077 == 0
    summary = json.loads((activity.folder / "3.json").read_bytes())
    assert summary["model"] == "lab" and summary["protocol"] == "responses"


def test_file_retry_and_upload_cost_are_not_lost():
    activity = desktop.Activity(uuid4().hex, "deepseek")
    first = {"messages": [{"role": "user", "content": [{"type": "file", "file_id": "file-123"}]}]}
    fallback = {"messages": [{"role": "user", "content": "inline replay"}]}
    alerts = []

    async def work():
        activity.start(7)
        meta = {
            "actor": "think",
            "id": 0,
            "frame": 2,
            "request": digest(pack(first)),
            "image_usage": {"current_files": 1},
        }
        trace = activity.archive(
            {
                "calls": [meta],
                "fast_storage": "file",
                "image_backend": "deepseek",
                "events": [
                    {
                        "kind": "screen_upload",
                        "ms": 300,
                        "backend": "deepseek",
                        "attempts": [{"ms": 100, "error": "ConnectError"}, {"ms": 200, "status": 200}],
                    }
                ],
            }
        )
        trace.request(meta, pack(first).encode())
        meta.update(
            file_rejected={"at": 123, "status": 400, "request": meta["request"]},
            request=digest(pack(fallback)),
            image_usage={"current_bytes": 100},
            header_retry="ConnectError",
        )
        trace.request(meta, pack(fallback).encode())
        trace.seal(meta, pack(fallback).encode())
        await trace.close({"status": "reported"})
        activity.finish(8, "answered", alerts.append)
        await activity.flush()

    asyncio.run(work())
    assert not alerts
    events = read_events(activity.folder / "7/trace.jsonl.gz")
    assert [e["body"] for e in events if e["kind"] == "model_request"] == [first, fallback]
    summary = json.loads((activity.folder / "7.json").read_bytes())
    assert summary["revision"] == 8 and summary["start_revision"] == 7
    (call,) = summary["calls"]
    assert call["header_retry"] == "ConnectError" and call["file_rejected"]["status"] == 400
    (upload,) = summary["events"]
    assert upload["backend"] == summary["image_backend"] == "deepseek"
    assert [i["ms"] for i in upload["attempts"]] == [100, 200]


def test_space_cap_and_edited_artifacts(monkeypatch):
    from computer_use_agent.cli import desktop_logs

    folder, _, _ = run_turn(monkeypatch)
    detail = folder / "1/trace.jsonl.gz"
    detail.write_bytes(b"replaced")
    stats = desktop.log_stats()
    monkeypatch.setattr(desktop_logs, "_LIMIT", stats["summary_bytes"])
    removed = desktop.clean_logs()
    assert removed["removed_bytes"] == stats["image_bytes"]
    assert (folder / "1.json").is_file() and detail.read_bytes() == b"replaced"


def test_wire_metadata_and_errors_are_redacted():
    activity = desktop.Activity(uuid4().hex, "custom")
    alerts = []

    async def work():
        activity.start(1)
        trace = activity.archive(
            {
                "events": [
                    {"kind": "sdk_error", "failure": {"code": "permission_required", "detail": "NEVER"}},
                ]
            }
        )
        body = {
            "headers": {"Authorization": "NEVER"},
            "audio": "NEVER",
            "reasoning_content": "NEVER",
            "messages": [{"role": "user", "content": "Authorization: Bearer NEVER"}],
        }
        call = {
            "actor": "think",
            "id": 0,
            "usage": {"extra": "NEVER"},
            "text": "Authorization: Bearer NEVER",
            "reasoning_content": "NEVER",
        }
        trace.request(call, pack(body).encode())
        trace.seal(call, pack(body).encode())
        await trace.close({"status": "error", "reason": "NEVER"})
        activity.failed(RuntimeError("NEVER"), "internal", "failed")
        activity.finish(1, "error", alerts.append)
        await activity.flush()

    asyncio.run(work())
    assert not alerts
    assert "NEVER" not in (activity.folder / "1.json").read_text()
    assert "NEVER" not in pack(read_events(activity.folder / "1/trace.jsonl.gz"))


def test_slow_archive_does_not_take_the_last_device_worker(monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from computer_use_agent.cli.desktop_trace import DesktopTrace

    writing = threading.Event()
    release = threading.Event()
    original = DesktopTrace._write

    def slow_write(writer):
        writing.set()
        release.wait(timeout=3)
        original(writer)

    async def run():
        loop = asyncio.get_running_loop()
        loop.set_default_executor(ThreadPoolExecutor(max_workers=1))
        activity = desktop.Activity(uuid4().hex, "offline")
        activity.start(1)
        activity.archive({})
        try:
            async with asyncio.timeout(1):
                while not writing.is_set():
                    await asyncio.sleep(0.01)
                assert await asyncio.to_thread(lambda: "device ready") == "device ready"
        finally:
            release.set()
            activity.finish(1, "answered", lambda _: None)
            await activity.flush()

    monkeypatch.setattr(DesktopTrace, "_write", slow_write)
    asyncio.run(run())


@pytest.mark.parametrize("fail", [False, True])
def test_panel_default_log_and_disk_failure_preserve_the_answer(monkeypatch, fail):
    from computer_use_agent.cli import desktop_trace
    from computer_use_agent.cli.async_session import AsyncSession

    screen, events = Screen(), []

    def model(request):
        assert request.headers["Authorization"] == "Bearer private-key"
        return stream("done public-result" if screen.sent else "fact check\nclick 2", reason="never-store")

    def connect(provider, key):
        return httpx.AsyncClient(transport=httpx.MockTransport(model), headers={"Authorization": "Bearer " + key})

    def disk_full(path):
        raise OSError("never-store")

    monkeypatch.delenv("COMPUTER_USE_MACOS_PASSIVE_WINDOW", raising=False)
    monkeypatch.delenv("COMPUTER_USE_WINDOWS_PASSIVE_WINDOW", raising=False)
    monkeypatch.setattr("computer_use_agent.async_agent.agent.client", connect)
    if fail:
        monkeypatch.setattr(desktop_trace, "private_file", disk_full)

    async def run():
        session = AsyncSession(events.append, "deepseek", "private-key")
        session.agent._runtime = lambda *a, **kw: screen
        session.submit("ordinary user input")
        await session.worker
        await session.activity_logs("export")
        await session.close()
        return session.activity.folder

    folder = asyncio.run(run())
    assert screen.sent == ["click 2"]
    assert "public-result" in [event.get("text") for event in events if event.get("outcome") == "answered"]
    assert any(event.get("incomplete") for event in events) == fail
    assert "never-store" not in pack(events)
    assert (folder / "1/trace.jsonl.gz").exists() != fail
    (export,) = [event["file"] for event in events if event.get("file")]
    with zipfile.ZipFile(export) as archive:
        assert archive.namelist() == ["1.json"]
        summary = archive.read("1.json").decode()
        for private in ("ordinary user input", "public-result", "private-key", "never-store"):
            assert private not in summary
