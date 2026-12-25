# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Observe MCP changes and project authorized images into individual model requests."""

import asyncio
import json
from contextlib import asynccontextmanager
from time import monotonic

from computer_use.frames.observation import FrameUnavailable
from computer_use.frames.output import image_version
from pydantic import AnyUrl

from ..realtime_context import Config, Frame, Observation, Scope, now_ms, open_session
from .vision import DeliveryCursor, FrameSampler, WindowSource


async def _watch(connection, emit, interval):
    cursor = DeliveryCursor()
    session = None
    after = 0
    while True:
        if connection.session is not None and connection.info is not None:
            if session is not connection.session:
                session = connection.session
                capabilities = connection.info.capabilities.experimental or {}
                preview = capabilities.get("computer-use-preview", {})
                if preview.get("version") != 2:
                    return
                cursor, after = DeliveryCursor(), 0
                suffix = "&metadata=1" if preview.get("metadata") is True else ""
            uri = AnyUrl(f"computer-use-preview://session/frame?current=1&after={after}{suffix}")
            try:
                async with asyncio.timeout(1):
                    response = await session.read_resource(uri)
                frame = json.loads(response.contents[0].text)
                if session is not connection.session:
                    continue
                after = frame["sequence"]
                if not frame["available"]:
                    cursor = DeliveryCursor()
                else:
                    version = frame.get("contentVersion")
                    if not suffix and frame.get("image"):
                        version = image_version(frame["image"].encode("ascii"))
                    identity = frame["generation"], version
                    if version is not None and cursor.offer(identity):
                        previous = cursor.delivered
                        emit(
                            "preview_changed",
                            {
                                "generation": identity[0],
                                "sequence": after,
                                "received": monotonic(),
                                "same_target": previous is not None and previous[0] == identity[0],
                            },
                        )
                        cursor.sent(identity)
            except Exception as exc:  # noqa: BLE001 - optional resource, ordinary SDK observations remain authoritative
                emit("preview_unavailable", {"reason": type(exc).__name__})
                return
        await asyncio.sleep(interval)


@asynccontextmanager
async def observe(connection, emit, *, interval=0.125):
    if connection is None:
        yield
        return
    reader = asyncio.create_task(_watch(connection, emit, interval))
    try:
        yield
    finally:
        reader.cancel()
        await asyncio.gather(reader, return_exceptions=True)


class RequestProjection:
    """Reuse a transient message when the context engine rebuilds the same request for usage reporting."""

    def __init__(self):
        self._engine = self._message = self._context = None
        self.projected = False

    def attach(self, engine):
        if self._engine is not engine:
            # Compose with existing provider checks. Never replace other window mutators.
            engine.register_window_mutator(self._project)
            self._engine = engine

    def clear(self):
        self._message = self._context = None
        self.projected = False

    def set(self, context, parts):
        from openjiuwen.core.foundation.llm import UserMessage

        self._message = UserMessage(content=parts)
        self._context = context
        self.projected = False

    async def _project(self, context, window):
        if self._message is not None and self._context is context:
            window.context_messages = [*window.context_messages, self._message.model_copy(deep=True)]
            self.projected = True
        return window


class RequestImages:
    """Attach a selected image to this ordinary model request, outside durable history."""

    def __init__(self):
        self._projection = RequestProjection()
        self._sampler = self._scope = self._report = self._label = None
        self._unavailable = self._after_tool = False
        self._sequence = 0

    @asynccontextmanager
    async def observe(self, engine, revision, target, report):
        """Selection grants one invocation read access. The SDK produces frames until release."""
        from computer_use import Computer

        app, title, identity = target
        if not identity:
            raise ValueError("Missing selected window identity")
        self._projection.attach(engine)
        self._scope = Scope("panel", title, revision)
        self._report = report
        self._label = f"App: {app}. Selected window title at start: {title}"
        self._unavailable = self._after_tool = False
        source = computer = None
        try:
            try:
                computer = Computer(allow_global_input=False)
                source = WindowSource(computer, app, title, native_identity=identity)
                self._sampler = FrameSampler(source, fps=2)
            except Exception:  # noqa: BLE001 - optional sharing cannot disable ordinary tools
                self._notify("未能启动窗口共享，普通工具仍可使用。")
            yield
        finally:
            self._projection.clear()
            self._sampler = self._report = self._scope = self._label = None
            try:
                if source:
                    await source.close()
            finally:
                if computer:
                    await asyncio.to_thread(computer.close)

    def _notify(self, text, *, sent=False):
        self._report({"type": "window", "id": str(self._scope.generation), "text": text, "sent": sent})

    def after_tool(self):
        if self._sampler:
            self._after_tool = True

    async def _refresh(self):
        retry = self._sampler.cursor.staged is not None
        self._sampler.cursor.discard()
        try:
            return await self._sampler.sample(force=retry, final=self._after_tool)
        except FrameUnavailable:
            if self._unavailable:
                raise
            await asyncio.sleep(self._sampler.interval)
            return await self._sampler.sample(final=True)

    def _content(self, sample):
        # Use the existing instruction text only for the lifetime of this request.
        session = open_session("panel", scope=self._scope, config=Config(frames=1))
        try:
            session.publish(Observation(self._scope, now_ms(), self._label))
            session.publish(Frame.from_rendered(self._scope, f"W{self._sequence}", sample))
            return session.snapshot().content()
        finally:
            session.close()

    async def prepare(self, context):
        if not self._sampler:
            return
        self._projection.clear()
        try:
            sample = await self._refresh()
        except FrameUnavailable:
            if not self._unavailable:
                self._notify("暂时看不到所选窗口。窗口恢复可见后继续采样。")
            self._unavailable = True
            return
        except Exception:  # noqa: BLE001 - never expose native diagnostics or other window titles
            self._sampler = None
            self._notify("窗口共享已中断，普通工具仍可使用。")
            return
        self._unavailable = self._after_tool = False
        if sample is not None:
            self._sequence += 1
            self._projection.set(context, await asyncio.to_thread(self._content, sample))

    def sent(self):
        if self._projection.projected:
            self._sampler.cursor.sent(self._sampler.cursor.staged)
            self._notify("已发送所选窗口的新画面", sent=True)
        self._projection.clear()
