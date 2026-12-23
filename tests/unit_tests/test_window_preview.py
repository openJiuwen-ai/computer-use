import asyncio
import base64
import struct

import pytest
from computer_use_mcp.preview import PreviewStream


@pytest.mark.parametrize("previous_app,next_app", [(True, True), (False, True), (True, False), (False, False)])
def test_only_full_app_handoffs_hold_the_last_frame_and_reset_drops_it(previous_app, next_app):
    async def check():
        demand = []
        view = PreviewStream(demand.append)
        try:
            await view.snapshot()
            view.select("a", previous_app)
            port, key = demand[-1]["port"], demand[-1]["key"]
            _, old = await asyncio.open_connection("127.0.0.1", port)
            old.write(key.encode() + b"\n" + base64.b64encode(b"Window A") + b"\n")
            frame = b"\xff\xd8test\xff\xd9"
            old.write(struct.pack(">I", len(frame)) + frame)
            await old.drain()
            for _ in range(50):
                if (await view.snapshot())["image"]:
                    break
                await asyncio.sleep(0.01)
            assert (await view.snapshot())["name"] == "Window A"
            previous = await view.snapshot()
            view.select("b", next_app)
            old.write(struct.pack(">I", len(frame)) + frame)
            old.close()
            await old.wait_closed()
            await asyncio.sleep(0.01)
            if previous_app and next_app:
                assert (await view.snapshot()) == previous
                assert not (await view.snapshot(current=True))["available"]
            else:
                assert not (await view.snapshot())["available"]
            assert demand[-1]["key"] != key
            view.select(None)
            assert not (await view.snapshot())["available"]
        finally:
            await view.close()
        assert demand[-1] is None

    asyncio.run(check())


def test_read_only_http_feed_uses_separate_credentials_and_demand():
    async def check():
        demand = []
        view = PreviewStream(demand.append)
        await view.local_url()
        view.select("document")
        assert not demand
        from urllib.parse import urlsplit

        url = urlsplit(await view.local_url())
        reader, writer = await asyncio.open_connection(url.hostname, url.port)
        try:
            writer.write(f"GET {url.path} HTTP/1.1\r\nHost: {url.netloc}\r\n\r\n".encode())
            await writer.drain()
            assert b"200 OK" in await reader.readuntil(b"\r\n\r\n")
            assert b'"available":false' in await reader.readline()
            assert demand[-1]["target"] == "document" and demand[-1]["key"] not in url.path
            view.select(None)
            assert b'"available":false' in await reader.readline()
        finally:
            writer.close()
            await writer.wait_closed()
            await view.close()

    asyncio.run(check())


def test_retired_connection_and_late_subscription_cannot_replace_new_target():
    from computer_use_mcp.preview.targets import PreviewTargets

    class Connection:
        def __init__(self):
            self.outputs = []

        def configure_preview(self, output):
            self.outputs.append(output)

    a, b, changes = Connection(), Connection(), []
    targets = PreviewTargets(lambda token, _: changes.append(token))
    targets.select(a, "first")
    config = {"target": changes[-1], "port": 32100, "key": "a" * 48}
    targets.configure(config)
    targets.select(b, "second")
    targets.retired(a)
    targets.configure(config)
    assert a.outputs[-1] is None and b.outputs == []
    targets.configure({**config, "target": changes[-1]})
    assert b.outputs[-1]["surface"] == "second"
    targets.retired(b)
    assert b.outputs[-1] is None and changes[-1] is None


def test_app_preview_reuses_the_feed_for_siblings_and_switches_for_another_process():
    from computer_use_mcp.preview.targets import PreviewTargets

    class Connection:
        capabilities = ("nativeApplicationPreviewV1",)

        def __init__(self):
            self.outputs = []

        def configure_preview(self, output):
            self.outputs.append(output)

    wire, changes = Connection(), []
    targets = PreviewTargets(lambda token, _: changes.append(token))
    targets.remember(wire, {"kind": "surfaces", "application": "first", "surfaces": [
        {"surface": "document"}, {"surface": "dialog"},
    ]})
    targets.remember(wire, {"kind": "surfaces", "application": "other", "surfaces": [{"surface": "form"}]})
    targets.select(wire, "document")
    first = targets.token
    targets.configure({"target": first, "port": 32100, "key": "a" * 48})
    targets.select(wire, "dialog")
    assert changes == [first]
    assert wire.outputs == [{"application": "first", "port": 32100, "key": "a" * 48}]
    targets.select(wire, "form")
    assert len(changes) == 2 and targets.token != first
    targets.retired(wire)
    assert changes[-1] is None


def test_cacheable_app_document_contains_no_session_viewing_credentials(monkeypatch):
    import json

    from computer_use_mcp.preview.resources import FRAME_URI, SOURCE_URI, UI_MIME, UI_URI, register

    class Resources:
        def list_resources(self):
            return lambda func: func

        def read_resource(self):
            def attach(func):
                self.read = func
                return func

            return attach

    async def check():
        server = Resources()
        stream = PreviewStream(lambda _: None)
        register(server, stream)
        try:
            monkeypatch.delenv("COMPUTER_USE_PREVIEW_LOCAL_MEDIA", raising=False)
            (portable,) = await server.read(UI_URI)
            assert (
                portable.mime_type == UI_MIME and json.loads((await server.read(SOURCE_URI))[0].content)["url"] is None
            )
            monkeypatch.setenv("COMPUTER_USE_PREVIEW_LOCAL_MEDIA", "1")
            (local,) = await server.read(UI_URI)
            url = json.loads((await server.read(SOURCE_URI))[0].content)["url"]
            assert url == await stream.local_url()
            assert local.content == portable.content and stream.view_key not in local.content
            assert local.meta["ui"]["csp"]["connectDomains"] == [url.partition("/view/")[0]]
            assert not json.loads((await server.read(FRAME_URI))[0].content)["available"]
        finally:
            await stream.close()

    asyncio.run(check())
