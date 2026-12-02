# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""DeepAgent assembly using the standard openJiuwen tools and context engine."""

from pathlib import Path

from openjiuwen.core.context_engine.processor.forked.compressor.dialogue_compressor import DialogueCompressorConfig
from openjiuwen.core.context_engine.schema.config import ContextEngineConfig
from openjiuwen.core.foundation.llm import Model
from openjiuwen.core.single_agent import AgentCard
from openjiuwen.harness import DeepAgent
from openjiuwen.harness.factory import apply_deep_agent_parts, resolve_deep_agent_parts
from openjiuwen.harness.rails.context_engineer.context_processor_rail import ContextProcessorRail

from .config import AgentConfig
from .rails import ComputerUseRail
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
        on_event=None,
        stderr=None,
        **kwargs,
    ):
        config = config or AgentConfig()
        card = card or AgentCard(
            name="computer_use_agent", description="Operate desktop applications using UI observations."
        )
        super().__init__(card)
        self._compile_model = model
        self.toolkit = ComputerUseToolkit(config, on_event=on_event, stderr=stderr, compile_task=self.compile_task)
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
        options = {
            "card": card,
            "tools": [*self.toolkit.tools, *(kwargs.pop("tools", None) or [])],
            "system_prompt": self.toolkit.system_prompt,
            "rails": [context, ComputerUseRail(self.toolkit), *(rails or [])],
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

    async def invoke(self, inputs, session=None):
        async with self.toolkit.connection.activity_turn() as turn:
            return await turn.run(super().invoke(inputs, session))

    async def stream(self, inputs, session=None, stream_modes=None):
        exhausted = object()
        async with self.toolkit.connection.activity_turn() as turn:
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

    @property
    def last_task_id(self):
        compiler = self.toolkit.compiler
        return compiler.last_task_id if compiler is not None else None

    async def compile_task(
        self, task_id=None, *, conversation_id=None, parameters=None, program_id=None, instruction=None
    ):
        compiler = self.toolkit.compiler
        if compiler is None:
            raise RuntimeError("Compile is disabled")
        result = await compiler.compile_task(
            self._compile_model,
            task_id,
            conversation_id=conversation_id,
            parameters=parameters,
            program_id=program_id,
            instruction=instruction,
        )
        compiler.history.discuss(conversation_id, result.get("draft_id") or result.get("id"), result.get("version"))
        return result

    async def run_program(self, program_id, parameters, *, version=None):
        return await self.toolkit.run_program(program_id, parameters, version=version)

    async def close(self):
        await self.toolkit.close()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        await self.toolkit.__aexit__(exc_type, exc_value, traceback)


def create_agent(model: Model, **kwargs) -> ComputerUseAgent:
    """Create a ComputerUseAgent with standard DeepAgent invocation semantics."""
    return ComputerUseAgent(model, **kwargs)
