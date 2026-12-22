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
                assert "subagent:cua_agent" in data["open_when"]
                assert data["target"]["session_id"] in ("chat", "other")
                document = data["root"]["props"]["srcDoc"]
                url = re.search(r"http://127[.]0[.]0[.]1:\d+/view/[-\w]+", document)[0]
                self.readers.append(asyncio.create_task(asyncio.to_thread(_frame, url)))
            else:
                self.clears += 1
        return True


async def setting(ui, item, *, checked=None):
    from jiuwenswarm.extensions_v2.webui.models import RenderTarget, UiActionInput

    address = RenderTarget(
        "", "application.settings", PACKAGE, f"computer-use.{item}", scope="application", connection_id="isolated"
    )
    assert (await ui.dispatch(UiActionInput("ui.ready", address))).accepted
    current = ui.registry.get(address)
    button = item == "permissions"
    if checked is None and not button:
        return current.root.props["checked"]
    payload = {
        "node_key": "0",
        "revision": current.revision,
        "action_id": "check" if button else "toggle",
        "args": {},
        "data": {} if button else {"checked": checked},
    }
    response = await ui.dispatch(UiActionInput("ui.click" if button else "ui.change", address, payload))
    assert response.accepted, response
    root = ui.registry.get(address).root
    if button:
        assert root.children[0].component == "Button"
        result = root.children[1].props["value"]
        assert result["en"] and "检查失败" not in result["zh"], result
        sys.stdout.write(f"Permission check {result['zh']}\n")
        return None
    assert root.props["checked"] is checked
    return checked


async def check_compile(ui, turn):
    # Publish only in the isolated host's temporary library.
    create = r"""
import json
from pathlib import Path
from computer_use.compile.__main__ import main
key = "local.jiuwenswarm.test"
source = Path(main(["path", key]))
assert source.is_relative_to(Path.home().resolve())
output = source.with_name("number.txt")
check = source.with_name("check.py")
source.write_text("from pathlib import Path\nfrom computer_use import App\nclass Sample(App):\n"
                  "    def save(self, n):\n"
                  f"        Path({str(output)!r}).write_text(str(n))\n        return n\n")
check.write_text("def check(app, result, args, *, output):\n    assert int(output) == result == args['n']\n")
proof = main(["verify", key, "save", "--args", json.dumps({"n": 42}), "--check", str(check), "--output", str(output)])
print(main(["publish", key, json.loads(proof)["revision"]]))
"""
    result = await turn("chat", create)
    assert "save(n)" in result, result[-450:]
    run = 'app=computer.app("local.jiuwenswarm.test")\nprint("SAVED", app.save(73))'
    assert "SAVED 73" in await turn("chat", None, run)
    await setting(ui, "compile", checked=False)
    assert "BOUND False" in await turn(
        "chat", 'print("BOUND", hasattr(computer.app("local.jiuwenswarm.test"), "save"))'
    )
    await setting(ui, "compile", checked=True)
    assert "SAVED 73" in await turn("chat", run)


def parent(*, builtin=True):
    from jiuwenswarm.agents.harness.common.rails.browser_task_prompt_rail import BrowserTaskPromptRail
    from jiuwenswarm.agents.harness.common.rails.cua_delegation_approval_rail import CuaDelegationApprovalRail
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
    rails = [BrowserTaskPromptRail(cua_agent_enabled=builtin)]
    if builtin:
        rails.append(CuaDelegationApprovalRail("cn"))
    return DeepAgent(card).configure(
        DeepAgentConfig(
            model=model,
            card=card,
            subagents=[old, other] if builtin else [other],
            rails=rails,
            tool_owner_id=uuid4().hex,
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
    standalone = parent(builtin=False)
    queue, approvals, outputs, replies = [], [], [], []
    runtimes, registered = {}, []
    delegated = False
    desktop_tools = {"cua_repl", "computer_use_reset"}

    async def response(messages, tools):
        nonlocal delegated
        if not tools:
            return {"content": "OK"}
        cards = {tool.name: tool for tool in tools}
        if "cua_repl" in cards:
            assert delegated and cards.keys() == desktop_tools, list(cards)
            description = cards["cua_repl"].description
            assert "class Computer" in description
            assert ("ExperienceLibrary" in description) == registered[0].runtime.compile_enabled
            assert "computer-use://experience" not in description
            if not queue:
                outputs.append(str(messages[-1]))
                if "data:image/" in outputs[-1]:
                    assert await asyncio.wait_for(viewer.readers[-1], 6)
                return {"content": "DELEGATED_RESULT"}
            code = queue.pop(0)
            name = "cua_repl" if code else "computer_use_reset"
            args = {"code": code, "title": "测试桌面"} if code else {}
        else:
            assert cards.keys().isdisjoint(desktop_tools | {"computer_use"}), list(cards)
            assert "task_tool" in cards and "cua_agent" in str(messages)
            assert "class Computer" not in str(messages)
            if delegated:
                replies.append(str(messages[-1]))
                return {"content": "Done"}
            (child,) = (spec for spec in current.deep_config.subagents if spec.agent_card.name == "cua_agent")
            registered[:] = child.tools
            assert ("Compile" in child.agent_card.description) == registered[0].runtime.compile_enabled
            delegated = True
            name = "task_tool"
            args = {"subagent_type": "cua_agent", "task_description": "独立桌面任务"}
        call = ToolCall(id=uuid4().hex, type="function", name=name, arguments=json.dumps(args))
        return {"content": "", "tool_calls": [call]}

    async def invoke(self, messages, **kwargs):
        return AssistantMessage(**await response(messages, kwargs.get("tools")))

    async def stream(self, messages, **kwargs):
        yield AssistantMessageChunk(**await response(messages, kwargs.get("tools")))

    current = agent

    async def turn(sid, *actions, allow=True, host=agent):
        nonlocal delegated, current
        current = host
        delegated = False
        previous = list(host.deep_config.subagents)
        start = len(outputs)
        replies.clear()
        queue[:] = actions
        query = "测试桌面工具"
        for _ in range(4):
            request = None
            inputs = {"query": query, "conversation_id": sid}
            async for chunk in Runner.run_agent_streaming(agent=host, inputs=inputs):
                if chunk.type == INTERACTION:
                    request = chunk.payload
            if not request:
                break
            approvals.append(sid)
            assert "独立桌面任务" in str(request)
            runtimes[sid] = registered[0].runtime
            query = InteractiveInput()
            query.update(request.id, {"approved": allow, "auto_confirm": allow, "persist_allow": False})
        assert not request and delegated and replies, (request, delegated)
        assert all(a is b for a, b in zip(host.deep_config.subagents, previous, strict=True))
        assert all(not host.ability_manager.get(name) for name in desktop_tools)
        if not allow:
            assert len(outputs) == start and queue == list(actions)
            return replies[-1]
        assert "DELEGATED_RESULT" in replies[-1] and "cua_result" in replies[-1], replies[-1][:600]
        assert "data:image/" not in replies[-1]
        assert all(Runner.resource_mgr.get_tool(tool.card.id) is None for tool in registered), "leaked desktop tools"
        assert not queue and len(outputs) == start + 1
        return outputs[-1]

    async def check_roster(*, custom=False):
        original = list(agent.deep_config.subagents)
        called = False

        async def inspect(self, messages, **kwargs):
            nonlocal called
            names = [spec.agent_card.name for spec in agent.deep_config.subagents]
            assert "general" in names
            if custom:
                assert agent.deep_config.subagents[0] is original[0]
            else:
                assert "cua_agent" not in names
            assert desktop_tools.isdisjoint(t.name for t in kwargs["tools"])
            called = True
            yield AssistantMessageChunk(content="OK")

        inputs = {"query": "其他任务", "conversation_id": "custom" if custom else "disabled"}
        with patch.object(Model, "stream", inspect):
            async for chunk in Runner.run_agent_streaming(agent=agent, inputs=inputs):
                assert chunk.type != INTERACTION
        assert called and agent.deep_config.subagents == original

    try:
        await agent.ensure_initialized()
        await standalone.ensure_initialized()
        assert await setting(ui, "enabled") and await setting(ui, "compile")
        await setting(ui, "enabled", checked=False)
        await check_roster()
        await setting(ui, "permissions")
        assert not await setting(ui, "enabled")
        await setting(ui, "enabled", checked=True)
        await setting(ui, "permissions")
        stock = agent.deep_config.subagents[0]
        with patch.object(stock, "factory_kwargs", {}):
            await check_roster(custom=True)
        with (
            patch.object(Model, "invoke", invoke),
            patch.object(Model, "stream", stream),
            patch.object(assembly, "get_webui_runtime", return_value=ui),
        ):
            assert "RESULT42" not in await turn("deny", "print('RESULT'+str(6*7))", allow=False)
            assert "RESULT42" in await turn("chat", "item=6*7", "print('RESULT'+str(item))")
            assert "FAILED_TEST" in await turn("chat", "raise ValueError('FAILED_TEST')")
            assert "partial" in replies[-1] and "FAILED_TEST" in replies[-1]
            assert "SAVED 42" in await turn("chat", "print('SAVED', item)")
            assert "ISOLATED False" in await turn("other", "print('ISOLATED', 'item' in globals())", host=standalone)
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
            old = runtimes["chat"]
            await check_compile(ui, turn)
            assert old.closing
            runtimes["chat"] = registered[0].runtime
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
        await standalone.aclose()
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
            COMPUTER_USE_EXPERIENCE_DIR=str(home / "experiences"),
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
