import asyncio
import base64
import struct
from unittest.mock import patch

import pytest
from computer_use_mcp.preview import PreviewStream


def test_frame_resource_recovers_after_loopback_listener_is_unavailable(monkeypatch):
    import json

    from computer_use_mcp.preview.resources import FRAME_URI, SOURCE_URI, UI_URI, register
    from mcp import types
    from mcp.server import Server

    async def check():
        demand = []
        stream = PreviewStream(demand.append)
        server = Server("test-preview")
        register(server, stream)

        async def read(uri):
            request = types.ReadResourceRequest(params=types.ReadResourceRequestParams(uri=uri))
            result = await server.request_handlers[types.ReadResourceRequest](request)
            return result.root.contents[0].text

        stream.select("window-a")
        monkeypatch.setenv("COMPUTER_USE_PREVIEW_LOCAL_MEDIA", "1")
        try:
            with patch("asyncio.start_server", side_effect=OSError("listener unavailable")):
                assert "<!doctype html>" in await read(UI_URI)
                assert json.loads(await read(SOURCE_URI)) == {"url": None}
                with pytest.raises(OSError, match="listener unavailable"):
                    await stream.local_url()
                unavailable = json.loads(await read(FRAME_URI))
                assert unavailable["available"] is False and unavailable["image"] is None
                assert json.loads(await read(FRAME_URI)) == unavailable
                assert not demand

            assert json.loads(await read(FRAME_URI)) == unavailable
            (config,) = demand
            assert config["target"] == "window-a"
            stream.changed.clear()
            _, writer = await asyncio.open_connection("127.0.0.1", config["port"])
            try:
                jpeg = b"\xff\xd8recovered\xff\xd9"
                writer.write(config["key"].encode() + b"\n" + base64.b64encode(b"A") + b"\n")
                writer.write(struct.pack(">I", len(jpeg)) + jpeg)
                await writer.drain()
                await asyncio.wait_for(stream.changed.wait(), 2)
                recovered = json.loads(await read(FRAME_URI))
                assert recovered["available"] and recovered["name"] == "A"
                assert base64.b64decode(recovered["image"]) == jpeg
            finally:
                writer.close()
                await writer.wait_closed()
        finally:
            await stream.close()

    asyncio.run(check())


@pytest.mark.parametrize("healthy_seconds", [0, 30])
@pytest.mark.parametrize("application", [False, True])
def test_displayed_producer_reconnects_without_reselecting_window(healthy_seconds, application):
    class Writer:
        def close(self):
            pass

        async def wait_closed(self):
            pass

    async def check():
        demand = []
        stream = PreviewStream(demand.append)
        stream.select("target", application)
        await stream.snapshot()

        async def producer(key, name):
            reader = asyncio.StreamReader()
            reader.feed_data(key.encode() + b"\n" + base64.b64encode(name.encode()) + b"\n")
            jpeg = b"\xff\xd8fixture\xff\xd9"
            reader.feed_data(struct.pack(">I", len(jpeg)) + jpeg)
            connection = asyncio.create_task(stream._receive(reader, Writer()))
            await asyncio.sleep(0)
            return reader, connection

        try:
            initial = demand[-1]
            reader, old_connection = await producer(initial["key"], "first")
            assert (await stream.snapshot())["name"] == "first"
            reader.feed_eof()
            await old_connection
            assert (await stream.snapshot())["available"] is application
            assert len(demand) == 2
            retry = demand[-1]
            assert retry["target"] == initial["target"] and retry["key"] != initial["key"]

            late, late_connection = await producer(initial["key"], "retired")
            late.feed_eof()
            await late_connection
            assert (await stream.snapshot())["available"] is application
            reader, active_connection = await producer(retry["key"], "reconnected")
            assert (await stream.snapshot())["name"] == "reconnected"
            loop = asyncio.get_running_loop()
            now = loop.time
            # An explicit source invalidation also clears a full-app frame before EOF.
            reader.feed_data(struct.pack(">I", 0))
            await asyncio.sleep(0)
            assert not (await stream.snapshot())["available"]
            with patch.object(loop, "time", lambda: now() + healthy_seconds):
                await stream.snapshot()  # The viewer is still consuming this unchanged window.
                reader.feed_eof()
                await active_connection
            assert not (await stream.snapshot())["available"]
            assert len(demand) == (2 if healthy_seconds == 0 else 3)
        finally:
            await stream.close()

    asyncio.run(check())


def test_active_latest_frame_feed_yields_clear_on_shutdown():
    async def check():
        stream = PreviewStream(lambda _: None)
        feed = stream.frames()
        try:
            first = await anext(feed)
            stream.image = "existing frame"
            stream.sequence += 1
            assert (await anext(feed))["available"]
            await stream.close()
            cleared = await anext(feed)
            assert not cleared["available"] and cleared["image"] is None and cleared["sequence"] > first["sequence"]
            assert await anext(feed, None) is None
        finally:
            await feed.aclose()
            if not stream.closed:
                await stream.close()

    asyncio.run(check())


def test_headless_player_draws_retires_and_restores_frames(tmp_path):
    import json
    import re
    import shutil
    import subprocess
    from importlib.resources import files
    from pathlib import Path

    chrome = shutil.which("chromium") or shutil.which("google-chrome") or shutil.which("chrome")
    if not chrome:
        app = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
        if not app.is_file():
            pytest.skip("headless Chrome unavailable")
        chrome = str(app)
    player = files("computer_use_mcp.preview").joinpath("player.js").read_text("utf-8")
    fixture = (Path(__file__).parents[1] / "manual/fixtures/preview_player_delivery.mjs").read_text("utf-8")
    page = tmp_path / "player.html"
    page.write_text(f'<!doctype html><body><script type="module">{player}\n{fixture}</script></body>', encoding="utf-8")
    rendered = subprocess.run(
        [
            chrome,
            "--headless",
            "--disable-gpu",
            "--disable-background-networking",
            "--no-first-run",
            "--use-mock-keychain",
            f"--user-data-dir={tmp_path / 'profile'}",
            "--dump-dom",
            page.as_uri(),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=20,
    )
    output = re.search(r'<pre id="preview-result">([^<]+)</pre>', rendered.stdout)
    assert output is not None, rendered.stderr
    results = json.loads(output.group(1))
    assert results and all(result["pass"] for result in results), results


def test_preview_shutdown_allows_viewer_to_finish_snapshot():
    async def check():
        stream = PreviewStream(lambda _: None)

        class Server:
            def close(self):
                pass

            async def wait_closed(self):
                # Python 3.12+ waits for active clients, including the final snapshot.
                assert not stream.lock.locked()
                assert not (await stream.snapshot())["available"]

        stream.server = Server()
        await stream.close()

    asyncio.run(check())


def test_close_finishes_with_a_connected_viewer():
    async def check():
        stream = PreviewStream(lambda _: None)
        await stream.local_url()
        port = stream.server.sockets[0].getsockname()[1]
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        try:
            writer.write(f"GET /view/{stream.view_key} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n\r\n".encode())
            await writer.drain()
            await reader.readuntil(b"\r\n\r\n")
            await reader.readline()
            await asyncio.wait_for(stream.close(), 2)
            assert b'"available":false' in await asyncio.wait_for(reader.read(), 2)
        finally:
            writer.close()
            await writer.wait_closed()

    asyncio.run(check())
