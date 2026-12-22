"""MCP Apps resource registration for the current stdio session."""

import json
import logging
import os
from importlib.resources import files
from urllib.parse import parse_qs, urlsplit

from mcp import types
from mcp.server.lowlevel.helper_types import ReadResourceContents

_LOG = logging.getLogger(__name__)

UI_URI = "ui://computer-use/preview.html"
UI_MIME = "text/html;profile=mcp-app"
FRAME_URI = "computer-use-preview://session/frame"
SOURCE_URI = "computer-use-preview://session/source"
CATALOG_URI = "computer-use://experience/catalog"


def register(server, stream, *, experiences=None):
    async def local_media():
        if os.environ.get("COMPUTER_USE_PREVIEW_LOCAL_MEDIA") == "1":
            try:
                return await stream.local_url()
            except OSError:
                _LOG.debug("Local preview media unavailable", exc_info=True)
            except RuntimeError:
                if not stream.closed:
                    raise
        return None

    @server.list_resources()
    async def resources():
        return [types.Resource(uri=UI_URI, name="Window preview", mimeType=UI_MIME)]

    @server.read_resource()
    async def read(uri):
        address = str(uri)
        if experiences is not None and address.partition("?")[0] == CATALOG_URI:
            query = parse_qs(urlsplit(address).query).get("text", [""])[0]
            catalog = json.dumps(experiences.mentioned(query), ensure_ascii=False)
            return [ReadResourceContents(catalog, "application/json")]
        if address == UI_URI:
            package = files(__package__)
            scripts = "\n".join(package.joinpath(name).read_text("utf-8") for name in ("player.js", "app.js"))
            html = (
                '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" '
                'content="width=device-width,initial-scale=1"><style>body{margin:0}</style></head>'
                '<body><script type="module">' + scripts + "</script></body></html>"
            )
            # Hosts may cache this document. The viewing credential belongs
            # only to the current connection and is read after host initialization.
            local = await local_media()
            meta = {"ui": {"csp": {"connectDomains": [local.partition("/view/")[0]]}}} if local else None
            return [ReadResourceContents(html, UI_MIME, meta=meta)]
        if address == SOURCE_URI:
            return [ReadResourceContents(json.dumps({"url": await local_media()}), "application/json")]
        parsed = urlsplit(address)
        if address.partition("?")[0] != FRAME_URI or parsed.fragment:
            raise ValueError("Unknown preview resource")
        current = parsed.query.startswith("current=1&")
        after = parsed.query.removeprefix("current=1&").removeprefix("after=")
        sequence = int(after) if after.isascii() and after.isdigit() and len(after) < 20 else None
        frame = await stream.snapshot(sequence, current=True) if current else await stream.snapshot(sequence)
        return [ReadResourceContents(json.dumps(frame), "application/json")]

    if experiences is not None:
        @server.list_resource_templates()
        async def templates():
            return [
                types.ResourceTemplate(
                    uriTemplate=CATALOG_URI + "{?text}",
                    name="Published methods for named applications",
                    mimeType="application/json",
                )
            ]
