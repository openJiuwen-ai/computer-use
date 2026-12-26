# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Adapt a desktop choice session to Agent Core's native OpenAI Decisions client."""


def create_invoker(config, http_client):
    try:
        from openjiuwen.core.foundation.llm.decisions import OpenAIDecisionsClient
    except ModuleNotFoundError as exc:
        if exc.name != "openjiuwen.core.foundation.llm.decisions":
            raise
        raise RuntimeError("Native OpenAI Decisions requires an Agent Core build with OpenAIDecisionsClient.") from exc

    client = OpenAIDecisionsClient(
        api_key=config.api_key,
        api_base=config.endpoint,
        timeout=config.timeout_ms / 1000,
        max_retries=0,
        http_client=http_client,
    )

    async def invoke(payload):
        return await client.create_raw(**payload)

    return invoke
