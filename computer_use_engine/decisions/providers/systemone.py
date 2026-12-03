# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Run a System One question set through Agent Core's native Jev client."""

import re
from json import JSONDecodeError, dumps
from urllib.parse import urlsplit

from openjiuwen.core.common.exception.errors import BaseError
from openjiuwen.core.foundation.llm.system_one import JevSystemOneClient
from pydantic import ValidationError

from ..model import InvalidChoice


def _attach_screenshot(body, image):
    # Jev expands references even inside longer strings. Inspect the finalized
    # state and questions before adding the one intended reference.
    content = dumps((body["state"], body["questions"]), ensure_ascii=False)
    occupied = set(re.findall(r"cua-screen-([0-9]+):", content))
    index = 0
    while str(index) in occupied:
        index += 1
    reference = f"cua-screen-{index}:"
    return {
        **body,
        "state": {**body["state"], "screenshot": reference},
        "assets": {reference: {"type": "image", "format": "png", "data_base64": image}},
    }


class _SystemOneCall(JevSystemOneClient):
    """Keep optional assets and the wire reply local to one concurrent question set."""

    def __init__(self, *, screenshot, **kwargs):
        super().__init__(**kwargs)
        self.screenshot = screenshot
        self.response = None

    async def _post_with_retry(self, url, *, json, headers, request_timeout):
        # Agent Core 0.1.21 builds typed state/questions but has no top-level
        # assets argument. Extend its serialized body at its existing send boundary.
        if self.screenshot:
            json = _attach_screenshot(json, self.screenshot)
            headers = {**headers, "TypeSafe-Danger-Zone-Images": "true"}
        self.response = await super()._post_with_retry(url, json=json, headers=headers, request_timeout=request_timeout)
        return self.response


def create_invoker(config, http_client):
    """Yield a native evaluation function using the session's HTTP client."""
    endpoint = urlsplit(config.endpoint)
    origin = f"{endpoint.scheme}://{endpoint.netloc}"

    async def invoke(payload):
        async with _SystemOneCall(
            screenshot=payload.get("screenshot"),
            model_name=config.model,
            api_key=config.api_key or "unused",
            api_base=origin,
            timeout=config.timeout_ms / 1000,
            max_retries=0,
            http_client=http_client,
        ) as client:
            try:
                await client.system_one(state=payload["state"], questions=payload["questions"], model=payload["model"])
            except BaseError as error:
                # A refusal or a compact gateway answer need not include Jev's
                # confidence distribution. Only the successful wire response may
                # proceed to the session's answer validation, without a replay.
                if client.response is None or not client.response.is_success:
                    raise
                if isinstance(error.__cause__, (JSONDecodeError, UnicodeDecodeError)):
                    raise InvalidChoice("Invalid JSON in System One response") from error
                if not isinstance(error.__cause__, ValidationError):
                    raise
            raw = client.response.json()
            if not isinstance(raw, dict):
                raise InvalidChoice("Expected a JSON object in System One response")
            return raw

    return invoke
