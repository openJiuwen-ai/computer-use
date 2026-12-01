# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check the preview link and HTML delivered to real stdio clients."""

import asyncio
import os
import sys

import pytest
from computer_use_mcp.preview.resources import UI_MIME, UI_URI
from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client


@pytest.mark.parametrize("supports_apps", [True, False], ids=["apps-host", "plain-client"])
def test_host_discovers_the_preview_from_the_computer_use_tool(supports_apps):
    async def inspect():
        server = StdioServerParameters(
            command=sys.executable, args=["-m", "computer_use_mcp.server"], env=dict(os.environ)
        )
        async with stdio_client(server) as streams, ClientSession(*streams) as client:
            extensions = {"io.modelcontextprotocol/ui": {"mimeTypes": [UI_MIME]}} if supports_apps else {}
            params = types.InitializeRequestParams(
                protocolVersion=types.LATEST_PROTOCOL_VERSION,
                capabilities=types.ClientCapabilities(extensions=extensions),
                clientInfo=types.Implementation(name="preview-test-host", version="1"),
            )
            await client.send_request(types.ClientRequest(types.InitializeRequest(params=params)), types.InitializeResult)
            await client.send_notification(types.ClientNotification(types.InitializedNotification()))
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            assert "ui" not in (tools["computer_use_reset"].meta or {})
            metadata = tools["computer_use"].meta or {}
            if supports_apps:
                uri = metadata["ui"]["resourceUri"]
                assert uri == UI_URI
                resources = (await client.list_resources()).resources
                assert any(str(resource.uri) == uri and resource.mimeType == UI_MIME for resource in resources)
                document, = (await client.read_resource(uri)).contents
                assert document.mimeType == UI_MIME
                assert "ui/initialize" in document.text and "ui/request-display-mode" in document.text
            else:
                assert "ui" not in metadata

    asyncio.run(asyncio.wait_for(inspect(), 15))
