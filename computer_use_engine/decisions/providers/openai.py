# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""OpenAI protocol resources used by Agent Core, scoped to one Decisions session."""

from openai import omit
from openjiuwen.core.foundation.llm.utils.request_encoding import create_encoding_aware_openai_client


def create_invoker(config, http_client):
    # The supplied HTTP client owns the connection and binds the configured endpoint and auth.
    # An explicit key also prevents the resource client from loading an unrelated OPENAI_API_KEY.
    client = create_encoding_aware_openai_client(
        api_key=config.api_key or "unused",
        base_url=config.endpoint,
        organization="",
        project="",
        timeout=config.timeout_ms / 1000,
        max_retries=0,
        http_client=http_client,
    )
    if config.provider == "chat":
        resource = client.chat.completions
    elif config.provider == "responses":
        resource = client.responses
    elif config.provider == "decisions":
        resource = client.decisions
    else:
        raise ValueError(f"Unsupported OpenAI protocol: {config.provider}")

    # OpenAI merges OPENAI_CUSTOM_HEADERS into its client defaults even when
    # given an explicit API key. This endpoint has its own authentication.
    headers = dict.fromkeys((name.lower() for name in client.default_headers), omit)
    headers.update(
        {
            "authorization": f"Bearer {config.api_key}" if config.api_key else omit,
            "content-type": "application/json",
            "accept": "application/json",
        }
    )

    async def invoke(payload):
        response = await resource.with_raw_response.create(**payload, extra_headers=headers)
        # Provider-specific usage, explicit refusals and absent fields feed the Decisions contract.
        return response.http_response.json()

    return invoke
