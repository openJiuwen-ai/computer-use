# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep desktop screenshots in the native openJiuwen Responses request."""

from contextlib import aclosing

from openjiuwen.core.foundation.llm import Model, ModelClientConfig


def _visual_parts(content):
    if not isinstance(content, list) or not any(
        isinstance(part, dict) and part.get("type") == "image_url" for part in content
    ):
        return None
    parts = []
    for part in content:
        if isinstance(part, dict) and part.get("type") == "image_url":
            image = part["image_url"]
            if isinstance(image, str):
                image = {"url": image}
            block = {"type": "input_image", "image_url": image["url"]}
            detail = image.get("detail")
            if detail:
                block["detail"] = detail
            parts.append(block)
        else:
            text = part if isinstance(part, str) else part.get("text", part.get("content"))
            if text:
                parts.append({"type": "input_text", "text": str(text)})
    return parts


def _options(messages, kwargs):
    extra = kwargs.get("extra_body") or {}
    if not isinstance(messages, list) or "input" in extra:
        return kwargs
    # The Agent delivers labelled captures as a user message after the tool receipt.
    # Native conversion folds the labels into one string and discards the images.
    visual = []
    for message in messages:
        if isinstance(message, dict):
            if message.get("role", "user") == "user":
                visual.append(_visual_parts(message.get("content")))
        elif message.role == "user":
            visual.append(_visual_parts(message.content))
    if not any(visual):
        return kwargs

    from openjiuwen.core.foundation.llm.utils.responses_utils import convert_messages

    # Match only user turns. System instructions disappear and one assistant
    # turn can produce multiple function calls with distinct item and call IDs.
    _, items = convert_messages(messages)
    users = (item for item in items if item.get("role") == "user")
    for parts, user in zip(visual, users, strict=True):
        if parts:
            user["content"] = parts
    return {**kwargs, "extra_body": {**extra, "input": items}}


class ResponsesModel(Model):
    """Reuse native streaming, tool conversion, credentials and request callbacks."""

    def __init__(self, model_client_config, model_config=None):
        if "api_mode" not in ModelClientConfig.model_fields:
            raise ValueError("请升级 openjiuwen 至支持 Responses API 的版本。")
        super().__init__(model_client_config=model_client_config, model_config=model_config)

    async def invoke(self, messages, **kwargs):
        return await super().invoke(messages, **_options(messages, kwargs))

    async def stream(self, messages, **kwargs):
        async with aclosing(super().stream(messages, **_options(messages, kwargs))) as chunks:
            async for chunk in chunks:
                yield chunk
