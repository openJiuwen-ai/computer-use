# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Use Agent Core's Messages request builder and the native Anthropic resource."""

from anthropic import AsyncAnthropic, omit
from openjiuwen.core.foundation.llm.model_clients.anthropic_model_client import AnthropicModelClient
from openjiuwen.core.foundation.llm.schema.config import ModelClientConfig, ModelRequestConfig, ReasoningConfig


class _ChoiceModel(AnthropicModelClient):
    # This local request builder must not register as the host's global Anthropic provider.
    __client_name__ = None

    def prepare(self, messages):
        # Core owns system blocks, image conversion, cache breakpoints, output limits and thinking dialects.
        return self._build_anthropic_params(
            messages=messages,
            tools=None,
            temperature=None,
            top_p=None,
            model=self.model_config.model_name,
            stop=None,
            max_tokens=None,
            stream=False,
        )


def create_invoker(config, http_client):
    """Borrow the session's SDK-compatible HTTP client for the complete conversation."""
    key = config.api_key or "unused"
    effort = (config.reasoning_effort or "").strip().lower()
    reasoning = None
    if effort:
        reasoning = ReasoningConfig(mode="disabled") if effort in {"off", "none"} else ReasoningConfig(effort=effort)
    model = _ChoiceModel(
        ModelRequestConfig(model=config.model, reasoning=reasoning),
        ModelClientConfig(client_provider="Anthropic", api_base=config.endpoint, api_key=key),
    )
    sdk = AsyncAnthropic(
        api_key=key,
        base_url=config.endpoint,
        timeout=config.timeout_ms / 1000,
        max_retries=0,
        http_client=http_client,
    )
    # Keep host Anthropic credentials and gateway headers out of this independent endpoint.
    required_headers = {
        "X-Api-Key": config.api_key or omit,
        "Authorization": omit,
        "Content-Type": "application/json",
        "Accept": "application/json",
        "anthropic-version": "2023-06-01",
    }
    # SDK 0.x merges most header names case-sensitively; clear each inherited
    # spelling before applying the session headers, which also works on 2.x.
    headers = {name: omit for name in sdk.default_headers if name not in required_headers}
    headers.update(required_headers)

    async def invoke(payload):
        # Use the raw reply to retain explicit refusals, truncation and provider cache counts.
        response = await sdk.messages.with_raw_response.create(
            **model.prepare(payload["messages"]), extra_headers=headers
        )
        return response.http_response.json()

    return invoke
