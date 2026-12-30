# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""DeepAgent assembly using the standard openJiuwen tools and context engine."""

from contextlib import asynccontextmanager, nullcontext
from pathlib import Path

from openjiuwen.core.context_engine.processor.forked.compressor.dialogue_compressor import DialogueCompressorConfig
from openjiuwen.core.context_engine.schema.config import ContextEngineConfig
from openjiuwen.core.foundation.llm import Model
from openjiuwen.core.single_agent import AgentCard
from openjiuwen.harness import DeepAgent
from openjiuwen.harness.factory import apply_deep_agent_parts, resolve_deep_agent_parts
from openjiuwen.harness.rails.context_engineer.context_processor_rail import ContextProcessorRail

from .config import AgentConfig
from .live.observation import RequestImages, observe
from .rails import ComputerUseRail
from .realtime_adapter import RealtimeAdapter
from .realtime_context import Session
from .toolkit import ComputerUseToolkit


class ComputerUseAgent(DeepAgent):
    """A DeepAgent with a conversation-scoped Computer Use toolkit.

    Each invocation owns background application use until its native cleanup boundary.
    Use an async context manager or call close when the conversation ends.
    """

    def __init__(
        self,
        model: Model,
        *,
        config: AgentConfig | None = None,
        card: AgentCard | None = None,
        rails=None,
        realtime: Session | None = None,
        provider_managed_history: bool = False,
        include_desktop_tools: bool = True,
        output_instructions: str = "",
        on_event=None,
        tool_adapter=None,
        stderr=None,
        **kwargs,
    ):
        # The Harness ignores unknown configuration fields. Never silently broaden the caller's requested scope.
        if "window_scope" in kwargs:
            raise TypeError("ComputerUseAgent got an unexpected keyword argument 'window_scope'")
        config = config or AgentConfig()
        card = card or AgentCard(
            name="computer_use_agent",
            description=(
                "Operate a browser session using structured and visual observations."
                if config.browser else "Operate desktop applications and managed web pages." if config.mixed_browser
                else "Operate desktop applications using UI observations."
            ),
        )
        super().__init__(card)
        self.toolkit = ComputerUseToolkit(config, on_event=on_event, stderr=stderr)
        local = config.continuous_observation and config.mcp is None and not config.browser
        self.request_images = RequestImages() if local and realtime is None and not provider_managed_history else None
        if realtime is not None:
            self.toolkit.realtime = RealtimeAdapter(realtime, self.toolkit.emit)
            rails = [*(rails or []), self.toolkit.realtime]
        # Keep tool-pair repair and task-state hooks. Preset compressors would
        # consume the next decision on a provider-owned realtime connection.
        if provider_managed_history:
            context = ContextProcessorRail(preset=False)
        else:
            context = ContextProcessorRail(
                preset=True,
                processors=[
                    (
                        "DialogueCompressor",
                        DialogueCompressorConfig(
                            model=model.model_config,
                            model_client=model.model_client_config,
                        ),
                    )
                ],
            )
        desktop_tools = self.toolkit.tools if include_desktop_tools else []
        if tool_adapter is not None:
            desktop_tools = [tool_adapter(tool) for tool in desktop_tools]
        self.desktop_prompt = (
            self.toolkit.system_prompt if include_desktop_tools else "Use only the authorized host tools."
        )
        if output_instructions:
            self.desktop_prompt += "\n" + output_instructions
        options = {
            "card": card,
            "tools": [*desktop_tools, *(kwargs.pop("tools", None) or [])],
            "system_prompt": self.desktop_prompt,
            "rails": [context, ComputerUseRail(self.toolkit, images=self.request_images), *(rails or [])],
            "workspace": config.workspace or str(Path.home() / ".computer-use" / "agent" / "workspace"),
            "max_iterations": config.max_iterations,
            "context_engine_config": ContextEngineConfig(context_window_tokens=config.context_window),
            "prompt_mode": "minimal",
            "enable_sys_operation": False,
            "auto_create_workspace": False,
            "enable_read_image_multimodal": True,
            **kwargs,
            "parallel_tool_calls": False,
            "enable_tool_resilience_rail": False,
            "enable_model_anomaly_detection_rail": False,
        }
        apply_deep_agent_parts(self, resolve_deep_agent_parts(model, **options))

    @asynccontextmanager
    async def _observe(self):
        toolkit = self.toolkit
        toolkit.recovery.reset()
        enabled = toolkit.config.continuous_observation and toolkit.config.mcp is None
        context = toolkit.realtime.turn(self.react_agent.context_engine) if toolkit.realtime else nullcontext()
        with context:
            async with observe(toolkit.connection if enabled else None, toolkit.emit):
                yield

    async def invoke(self, inputs, session=None):
        async with self.toolkit.connection.activity_turn() as turn, self._observe():
            return await turn.run(super().invoke(inputs, session))

    async def stream(self, inputs, session=None, stream_modes=None):
        exhausted = object()
        async with self.toolkit.connection.activity_turn() as turn, self._observe():
            chunks = super().stream(inputs, session, stream_modes)
            try:
                while True:
                    chunk = await turn.run(anext(chunks, exhausted))
                    if chunk is exhausted:
                        break
                    yield chunk
            finally:
                await turn.run(chunks.aclose())

    async def compact(self, session=None, *, conversation_id: str | None = None):
        await self.ensure_initialized()
        return await self.react_agent.context_engine.compress_context(session=session, session_id=conversation_id)

    async def close(self):
        await self.toolkit.close()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        await self.toolkit.__aexit__(exc_type, exc_value, traceback)


def create_agent(
    model: Model, *, realtime: Session | None = None, include_desktop_tools: bool = True, **kwargs
) -> ComputerUseAgent:
    """Optionally project a host-owned realtime session into each model request.

    A realtime agent runs one turn at a time. The caller owns the session lifetime.
    For a host exposing only its own scoped tools, set include_desktop_tools=False.
    This controls the model tool list. The host remains responsible for enforcing access.
    """
    return ComputerUseAgent(model, realtime=realtime, include_desktop_tools=include_desktop_tools, **kwargs)
