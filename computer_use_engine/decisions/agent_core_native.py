# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Run a System One question set through Agent Core's native Jev client."""

from json import JSONDecodeError
from urllib.parse import urlsplit

from openjiuwen.core.common.exception.errors import BaseError
from openjiuwen.core.foundation.llm.system_one import JevSystemOneClient
from pydantic import ValidationError

from .model import InvalidChoice


class _SystemOneCall(JevSystemOneClient):
    """Keep optional assets and the wire reply local to one concurrent question set."""

    def __init__(self, *, assets, **kwargs):
        super().__init__(**kwargs)
        self.assets = assets
        self.response = None

    async def _post_with_retry(self, url, *, json, headers, request_timeout):
        # Agent Core 0.1.21 builds typed state/questions but has no top-level
        # assets argument. Extend its serialized body at its existing send boundary.
        if self.assets:
            json = {**json, "assets": self.assets}
            headers = {**headers, "TypeSafe-Danger-Zone-Images": "true"}
        self.response = await super()._post_with_retry(url, json=json, headers=headers, request_timeout=request_timeout)
        return self.response


def system_one_invoker(config, http_client):
    """Yield a native evaluation function using the session's HTTP client."""
    endpoint = urlsplit(config.endpoint)
    origin = f"{endpoint.scheme}://{endpoint.netloc}"

    async def invoke(payload):
        async with _SystemOneCall(
            assets=payload.get("assets"),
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
