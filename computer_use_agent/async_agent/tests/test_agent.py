"""Check public entry points and the SDK boundary without touching the desktop."""

import asyncio
import json
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, patch

import httpx
from fixtures_async import Local, response, stream, tool

from computer_use_agent.async_agent import AsyncAgent
from computer_use_agent.async_agent.audit import verify
from computer_use_agent.async_agent.commands import configuration, parse
from computer_use_agent.async_agent.common import load, pack
from computer_use_agent.async_agent.coordination import WORK
from computer_use_agent.async_agent.sdk import Device


class Screen(Local):
    sdk_tree = True
    observation = "ax"

    def __init__(self):
        super().__init__()
        self.acquisition = {}


class Entry(IsolatedAsyncioTestCase):
    def test_window_focus_only_with_bound_scope(self):
        for observation in ("ax", "hybrid"):
            config = configuration("window", observation=observation)
            self.assertEqual(parse("focus_window", config), {"op": "focus_window"})
            with self.assertRaises(ValueError):
                parse("focus_window", configuration("desktop", observation=observation))
            with self.assertRaises(ValueError):
                parse("focus_window 2", config)
            with self.assertRaisesRegex(ValueError, "Move facts.actions"):
                parse('{"op":"act","facts":{"actions":[]}}', config)

    def configure(self, answer):
        self.enterContext(patch("computer_use_agent.async_agent.agent.Device", side_effect=lambda **kw: Screen()))
        self.enterContext(
            patch(
                "computer_use_agent.async_agent.agent.client",
                side_effect=lambda key: httpx.AsyncClient(transport=httpx.MockTransport(answer)),
            )
        )

    async def test_followup_stop_and_archive(self):
        started = asyncio.Event()

        async def answer(req):
            body = json.loads(req.content)
            if body["messages"][0]["content"].endswith(WORK):
                return stream("Current evidence")
            if not body.get("tools"):
                return stream("help sync")
            if json.loads(body["messages"][-1]["content"])["owner"] == "fast":
                return tool("get_progress")
            goal = body["messages"][1]["content"]
            if goal == "Hold":
                started.set()
                await asyncio.Event().wait()
            if goal == "Recall":
                self.assertIn("Earlier answer", pack(body))
            return response(text="Earlier answer" if goal == "First" else "Remembered")

        self.configure(answer)
        folder = self.enterContext(TemporaryDirectory())
        agent = AsyncAgent(scope="window", app="Local", title="Notes", observation="ax", log_dir=folder)
        async with asyncio.timeout(4):
            self.assertEqual((await agent.run("First"))["answer"], "Earlier answer")
            self.assertEqual((await agent.run("Recall"))["answer"], "Remembered")
            running = asyncio.create_task(agent.run("Hold"))
            await started.wait()
            with self.assertRaises(RuntimeError):
                await agent.run("Another")
            agent.stop()
            self.assertEqual((await running)["status"], "stopped")
        logs = [load(agent.log_path / str(n) / "session.json.gz") for n in (1, 2, 3)]
        self.assertEqual(verify(logs)["turns"], 3)
        self.assertNotIn("PRIVATE-SENTINEL", pack(logs))
        self.assertEqual(logs[-1]["journal"][-1]["kind"], "stopped")
        self.assertFalse(agent.accepting)
        path = agent.log_path
        agent.reset()
        self.assertNotEqual(path, agent.log_path)
        self.assertEqual(agent.journal.cut, 0)

    async def test_update_and_question(self):
        answered = asyncio.Event()
        events = []

        async def answer(req):
            body = json.loads(req.content)
            state = json.loads(body["messages"][-1]["content"])
            if body["messages"][0]["content"].endswith(WORK):
                return stream("Current evidence")
            self.assertIn("More information", pack(body))
            if state.get("question"):
                self.assertNotIn("tools", body)
                answered.set()
                return stream("Status report")
            if not body.get("tools"):
                return stream("help sync")
            if state["owner"] == "fast":
                return tool("get_progress")
            await answered.wait()
            return response(text="Done")

        self.configure(answer)
        agent = AsyncAgent(scope="desktop", observation="ax", on_event=lambda kind, **kw: events.append((kind, kw)))
        async with asyncio.timeout(4):
            running = asyncio.create_task(agent.run("Initial"))
            await asyncio.sleep(0)
            agent.send("More information")
            agent.send("Status?", question=True)
            self.assertEqual((await running)["status"], "reported")
        self.assertEqual([v["text"] for k, v in events if k == "side_answer"], ["Status report"])
        self.assertEqual(sum(k == "accepted" for k, _ in events), 2)
        self.assertIsNone(agent.log_path)

    async def test_window_input_uses_original_ax_observation(self):
        window = SimpleNamespace(title="Window", app_id=8, window_ref=7, app_is_foreground=True)
        output, reader = Mock(), Mock()
        for port in (output, reader):
            port.list_windows.return_value = SimpleNamespace(windows=[window])
        output.click.return_value = SimpleNamespace(status="dispatched", observation_status="available")
        sdk = SimpleNamespace(Computer=Mock(side_effect=[output, reader]), ClickOption=Mock())
        meta = {"application": "Local", "windows": [{"title": "Window", "ref": 7}], "input_state": "member"}

        def details(*, element=None, length):
            if element is None:
                text = "Captured interface metadata: " + pack(meta)
            else:
                box = {"space": "macos:screen", "x": 15, "y": 30, "width": 40, "height": 30}
                fields = {"role": "window" if element == 0 else "button", "name": "OK", "geometry.bounds": box}
                text = "Details\nSource: {}\n" + "\n".join(f'\t"{k}": {pack(v)}' for k, v in fields.items())
            return SimpleNamespace(text=text, next=None)

        observation = SimpleNamespace(text="0 window Window\n\t1 button OK", read_details=details)
        reader.app.return_value.read.return_value = observation
        with patch.dict(sys.modules, computer_use=sdk):
            async with Device("window", app="Local", title="Window", observation="ax") as device:
                view = await device.read()
                target = view.locate("OK")
                result, _, _ = await device.issue({"op": "click"}, target, lambda: True)
        self.assertEqual(result["point"], (35, 45))
        self.assertEqual(output.click.call_args.kwargs["at"], (35, 45))
        self.assertEqual(sdk.Computer.call_count, 2)
        reader.app.return_value.read.assert_called_once()
        for port in (output, reader):
            port.close.assert_called_once()
