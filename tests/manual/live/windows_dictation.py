# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise the developer panel locally, with no Agent, model credentials or desktop actions."""

import asyncio
from contextlib import asynccontextmanager

from computer_use_agent.cli import live
from computer_use_agent.cli.models import ModelCatalog
from computer_use_agent.cli.panel_session import Session


class DictationPreview(Session):
    """Use the ordinary submission and follow-up path, displaying the accepted phrases locally."""

    def __init__(self, send):
        self.phrases = []
        super().__init__(None, self.publish_status, report=send)
        self.send = send

    def publish_status(self, text, busy):
        self.send({"type": "status", "id": str(self.revision), "busy": busy, "text": text})

    def submit(self, text):
        self.phrases = [text] if text else []
        super().submit(text)

    async def receive(self, event):
        previous = len(self._updates)
        await super().receive(event)
        self.phrases.extend(self._updates[previous:])

    async def run(self, text, revision):
        await asyncio.sleep(0)
        return "本机听写预览 · 仅显示文字\n" + "\n".join(self.phrases)


@asynccontextmanager
async def preview(send, key):
    session = DictationPreview(send)
    try:
        yield session
    finally:
        await session.close()


async def main(*, dev=True):
    catalog = ModelCatalog.parse({"models": {"local": {"model": "本机听写预览"}}})
    async with live._panel_channel(dev=dev) as (reader, write):
        await live.serve(reader, write, normal=preview, catalog=catalog, dev=dev)


if __name__ == "__main__":
    asyncio.run(main())
