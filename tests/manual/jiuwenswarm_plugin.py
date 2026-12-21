# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Install a ZIP in a temporary WorkSwarm home and drive its real Runner with a local scripted model."""

import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
import tempfile
import traceback
import urllib.request
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

PACKAGE = "openjiuwen.computer-use"


def _frame(url):
    with urllib.request.urlopen(url, timeout=6) as response:
        for line in response:
            frame = json.loads(line)
            if frame["available"]:
                return frame["name"], len(frame["image"])
    return None


class Viewer:
    def __init__(self):
        self.readers = []
        self.clears = 0

    async def send_push(self, message):
        data = message["payload"]
        if data.get("target", {}).get("slot_id") == "conversation.panel.right":
            if data.get("root"):
                document = data["root"]["props"]["srcDoc"]
                url = re.search(r"http://127[.]0[.]0[.]1:\d+/view/[-\w]+", document)[0]
                self.readers.append(asyncio.create_task(asyncio.to_thread(_frame, url)))
            else:
                self.clears += 1
        return True


async def settings(ui):
    from jiuwenswarm.extensions_v2.webui.models import RenderTarget, UiActionInput

    address = RenderTarget(
        "", "application.settings", PACKAGE, "computer-use.enabled", scope="application", connection_id="isolated"
    )
    request = UiActionInput("ui.ready", address)
    for value in (True, False, True):
        assert (await ui.dispatch(request)).accepted
        current = ui.registry.get(address)
        single = current.root.component == "Switch"
        switch = current.root if single else current.root.children[0]
        assert switch.props["checked"] is value
        request = UiActionInput(
            "ui.change",
            address,
            {
                "node_key": "0" if single else "0.0",
                "revision": current.revision,
                "action_id": "toggle",
                "args": {},
                "data": {"checked": not value},
            },
        )


def parent():
    from jiuwenswarm.agents.harness.common.rails.browser_task_prompt_rail import BrowserTaskPromptRail
    from openjiuwen.core.foundation.llm import ModelClientConfig, ModelRequestConfig
    from openjiuwen.core.foundation.llm.model import Model
    from openjiuwen.core.single_agent import AgentCard
    from openjiuwen.harness.deep_agent import DeepAgent
    from openjiuwen.harness.schema.config import DeepAgentConfig, SubAgentConfig

    model = Model(
        model_client_config=ModelClientConfig(
            client_provider="OpenAI", api_key="local-unused", api_base="http://127.0.0.1:1/v1"
        ),
        model_config=ModelRequestConfig(model="isolated"),
    )
    card = AgentCard(id="jiuwenswarm", name="JiuwenSwarm", description="isolated host")
    old = SubAgentConfig(
        agent_card=AgentCard(name="cua_agent", description="old desktop entry"),
        system_prompt="old",
        model=model,
        factory_kwargs={"jiuwenswarm_hosted_repl": True},
    )
    other = SubAgentConfig(
        agent_card=AgentCard(name="general", description="other child"), system_prompt="peer", model=model
    )
    return DeepAgent(card).configure(
        DeepAgentConfig(
            model=model,
            card=card,
            subagents=[old, other],
            rails=[BrowserTaskPromptRail(cua_agent_enabled=True)],
            tool_owner_id="test-owner",
            language="cn",
            enable_read_image_multimodal=True,
        )
    )


async def check(home, package, title):
    from jiuwenswarm.common.config import CONFIG_YAML_PATH
    from jiuwenswarm.extensions_v2 import assembly, bootstrap
    from jiuwenswarm.extensions_v2.management.registry import ExtensionManager
    from openjiuwen.core.common.constants.constant import INTERACTION
    from openjiuwen.core.events import ExtensionEventBus
    from openjiuwen.core.foundation.llm.model import Model
    from openjiuwen.core.foundation.llm.schema.message import AssistantMessage
    from openjiuwen.core.foundation.llm.schema.message_chunk import AssistantMessageChunk
    from openjiuwen.core.foundation.llm.schema.tool_call import ToolCall
    from openjiuwen.core.runner import Runner
    from openjiuwen.core.session import InteractiveInput

    if Path(CONFIG_YAML_PATH).resolve() != (home / ".jiuwenswarm/config/config.yaml").resolve():
        raise RuntimeError("WorkSwarm is not using the isolated config")
    manager = ExtensionManager(home / "extensions", report_path=home / "reports/state.yaml", dependency_timeout=4)
    bus, viewer = ExtensionEventBus(), Viewer()
    ui = assembly.WebUIRuntime(
        bus=bus,
        transport=assembly.RenderTransport(push=viewer),
        catalog=assembly.WebUICatalogService(manager.active_packages),
        workspace_locator=None,
    )
    await manager.init(
        bus,
        host_event_types=lambda b: bootstrap.register_event_types(b, ui),
        host_handlers=lambda b: bootstrap.register_handlers(b, ui),
    )
    await manager.install([package])
    await Runner.start()
    Runner.set_extension_bus(bus)
    agent = parent()
    queue, approvals, outputs = [], [], []

    runtimes = {}

    async def response(messages, tools):
        if not tools:
            return {"content": "OK"}
        cards = {tool.name: tool for tool in tools}
        assert "computer_use_reset" in cards and "class Computer" in cards["computer_use"].description
        assert "桌面任务直接调用 computer_use" in str(messages)
        if not queue:
            outputs.append(str(messages[-1]))
            if "data:image/" in outputs[-1]:
                assert await asyncio.wait_for(viewer.readers[-1], 6)
            return {"content": "Done"}
        code = queue.pop(0)
        call = ToolCall(
            id=uuid4().hex,
            type="function",
            name="computer_use" if code else "computer_use_reset",
            arguments=json.dumps({"code": code} if code else {}),
        )
        return {"content": "", "tool_calls": [call]}

    async def invoke(self, messages, **kwargs):
        return AssistantMessage(**await response(messages, kwargs.get("tools")))

    async def stream(self, messages, **kwargs):
        yield AssistantMessageChunk(**await response(messages, kwargs.get("tools")))

    async def turn(sid, *actions, allow=True):
        queue[:] = actions
        query = "测试桌面工具"
        for _ in range(4):
            request = None
            inputs = {"query": query, "conversation_id": sid}
            async for chunk in Runner.run_agent_streaming(agent=agent, inputs=inputs):
                if chunk.type == INTERACTION:
                    request = chunk.payload
            if not request:
                break
            approvals.append(sid)
            card = agent.ability_manager.get("computer_use")
            runtimes[sid] = Runner.resource_mgr.get_tool(card.id).runtime
            query = InteractiveInput()
            query.update(request.id, {"approved": allow, "auto_confirm": allow, "persist_allow": False})
        assert not request and not queue and not agent.ability_manager.get("computer_use")
        return outputs[-1]

    try:
        await settings(ui)
        await agent.ensure_initialized()
        with (
            patch.object(Model, "invoke", invoke),
            patch.object(Model, "stream", stream),
            patch.object(assembly, "get_webui_runtime", return_value=ui),
        ):
            assert "RESULT42" not in await turn("deny", "print('RESULT'+str(6*7))", allow=False)
            assert "RESULT42" in await turn("chat", "item=6*7", "print('RESULT'+str(item))")
            assert "SAVED 42" in await turn("chat", "print('SAVED', item)")
            assert "ISOLATED False" in await turn("other", "print('ISOLATED', 'item' in globals())")
            if title:
                read = 'app.read(window=row.window_ref,view="both")'
                assert "data:image/" in await turn(
                    "chat",
                    'rows=computer.list_windows(app_name="IntentWorkflowProbe").windows\n'
                    f"row=next(w for w in rows if w.title=={title + ' target'!r})\n"
                    "app=computer.app(row.app_id)\n" + read + '\nfield=app.element("A1",window=row.window_ref)',
                )
                assert "data:image/" in await turn(
                    "chat", 'field.click()\nfield.type_text("proof84", replace=True)\n' + read
                )
                frames = await asyncio.gather(*viewer.readers)
                assert sum(1 for f in frames if f and f[0] == "IntentWorkflowProbe" and f[1] > 1000) == 2
            assert "RESET False" in await turn("chat", None, "print('RESET', 'item' in globals())")
            assert approvals == ["deny", "chat", "other"]
            assert viewer.clears == len(viewer.readers) > 0
            assert runtimes["deny"].session is None
            assert not runtimes["chat"].closing
            await manager.uninstall(PACKAGE)
            async with asyncio.timeout(8):
                for runtime in runtimes.values():
                    while runtime.close_task is None:
                        await asyncio.sleep(0.02)
                    await runtime.close_task
    finally:
        await agent.aclose()
        Runner.set_extension_bus(None)
        await manager.shutdown()
        await Runner.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", type=Path)
    parser.add_argument("plugin", type=Path)
    parser.add_argument("--macos", action="store_true", help="Use a temporary AppKit fixture for two real turns.")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        home = Path(folder).resolve()
        config = home / ".jiuwenswarm/config"
        config.mkdir(parents=True)
        (config / "config.yaml").write_text("{}", encoding="utf-8")
        env = dict(
            os.environ,
            HOME=str(home),
            USERPROFILE=str(home),
            LOCALAPPDATA=str(home),
            JIUWENSWARM_HOME=str(home),
            WORKSWARM_HOME=str(home),
            JIUWENSWARM_CONFIG_DIR=str(config),
        )
        title = ""
        fixture = None
        if args.macos:
            from background_keyboard_workflow import build_fixture

            title = "WorkSwarm " + uuid4().hex[:8]
            bundle = build_fixture(home, "IntentWorkflowProbe", f"local.jiuwenswarm.test.{uuid4().hex}")
            fixture = subprocess.Popen(["open", "-Wgn", bundle, "--args", home, title, "--observe-foreground"])
        try:
            subprocess.run(
                [args.host.resolve(), Path(__file__).resolve(), "--in-host", home, args.plugin.resolve(), title],
                env=env,
                cwd=home,
                timeout=110,
                check=True,
            )
            if title:
                state = json.loads((home / "state.json").read_bytes())
                assert state["target"]["events"] == ["A1=proof84"] and not state["target"]["B2"]
                assert not state["sibling"]["events"] and not state["foregroundSeen"]
        finally:
            if fixture is not None:
                (home / "stop").touch()
                assert fixture.wait(timeout=8) == 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--in-host"]:
        try:
            asyncio.run(check(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]))
        except Exception:  # noqa: BLE001 - report uncaught failures to the frozen launcher.
            traceback.print_exc()
            sys.exit(1)
    else:
        main()
