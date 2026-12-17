# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Synchronous scripts retain owner-loop output and cancellation boundaries."""

import asyncio
import threading
import unittest
from unittest.mock import patch

import pytest
from computer_use.client.host import (
    set_action_handler,
    set_diagnostic_handler,
    set_execution_guard,
    set_observation_handler,
    set_preview_handler,
    set_text_page_handler,
)
from computer_use.session import images
from computer_use.session.operations import operation
from computer_use_mcp.runtime import Runtime


class Probe:
    def __init__(self, runtime):
        self.runtime = runtime
        self.started = asyncio.Event()
        self.cleaned = asyncio.Event()
        self.cleanup_release = asyncio.Event()
        self.release = asyncio.Event()
        self.calls = []

    def perform(self, name):
        return self.runtime.executor.run(lambda: operation(lambda: self._perform(name)))

    async def _perform(self, name):
        self.calls.append((name, threading.get_ident()))
        if name == "wait":
            self.started.set()
            try:
                await self.release.wait()
            finally:
                await self.cleanup_release.wait()
                self.cleaned.set()
        else:
            self.runtime.action({"target": name, "status": "dispatched", "detail": "Sent once."})
        return name


class SyncRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.enterContext(patch.object(images, "_delivery_required", images.image_delivery_required()))
        self.owner = threading.get_ident()
        self.sent = []
        self.output_threads = []

        def send(event):
            self.sent.append(event)
            self.output_threads.append(threading.get_ident())

        self.runtime = Runtime(send)
        self.probe = Probe(self.runtime)
        self.runtime.task_namespace["probe"] = self.probe

    async def asyncTearDown(self):
        self.probe.cleanup_release.set()
        await self.runtime.close()
        for setter in (
            set_action_handler,
            set_diagnostic_handler,
            set_execution_guard,
            set_observation_handler,
            set_preview_handler,
            set_text_page_handler,
        ):
            setter(None)

    async def execute(self, code):
        return await self.runtime.execute(
            {
                "code": code,
                "executionId": 1,
            }
        )

    async def test_sync_statements_wait_for_each_operation_and_emit_on_owner(self):
        result = await self.execute(
            "first = probe.perform('first')\nsecond = probe.perform('second')\nprint(first, second)"
        )
        self.assertFalse(result.get("isError"), result)
        self.assertEqual(self.probe.calls, [("first", self.owner), ("second", self.owner)])
        self.assertTrue(all(thread == self.owner for thread in self.output_threads))
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertIn("first second", text)
        self.assertEqual(text.count("Action [dispatched]"), 2)

    async def test_old_top_level_await_is_a_compile_error_before_any_action(self):
        result = await self.execute("probe.perform('before')\nawait probe.perform('after')")
        self.assertTrue(result.get("isError"), result)
        self.assertEqual(self.probe.calls, [])
        text = "\n".join(block["text"] for block in result["content"])
        self.assertIn("SyntaxError", text)
        self.assertIn("Code execution: not started.", text)

    async def test_cancellation_settles_cleanup_before_return_and_never_runs_suffix(self):
        active = asyncio.create_task(
            self.execute("probe.perform('before')\nprobe.perform('wait')\nprobe.perform('after')")
        )
        await asyncio.wait_for(self.probe.started.wait(), 2)
        active.cancel()
        await asyncio.sleep(0)
        self.assertFalse(active.done(), "Cancellation abandoned native cleanup")
        # A second cancellation must not cut through the pending cleanup.
        active.cancel()
        await asyncio.sleep(0)
        self.assertFalse(active.done())
        self.probe.cleanup_release.set()
        result = await asyncio.wait_for(active, 2)
        self.assertTrue(result.get("isError"), result)
        self.assertTrue(self.probe.cleaned.is_set())
        self.assertEqual([name for name, _ in self.probe.calls], ["before", "wait"])
        text = "\n".join(block["text"] for block in result["content"] if block["type"] == "text")
        self.assertEqual(text.count("Action [dispatched]"), 1)
        self.assertIn("CancelledError", text)
        self.assertIn("before. Sent once.", text)
        self.assertNotIn("Earlier statements may have executed", text)

    async def test_cancellation_interrupts_a_python_loop_and_runtime_close_settles_it(self):
        active = asyncio.create_task(self.execute("print('loop started')\nwhile True:\n    pass"))
        async with asyncio.timeout(2):
            while not any("loop started" in str(item) for item in self.sent):
                await asyncio.sleep(0.001)
        await asyncio.wait_for(self.runtime.close(), 2)
        self.assertTrue(active.done())
        result = await active
        self.assertTrue(result.get("isError"), result)
        self.assertEqual(self.probe.calls, [])
        denied = await self.execute("probe.perform('after close')")
        self.assertTrue(denied.get("isError"), denied)
        self.assertEqual(self.probe.calls, [])

    @pytest.mark.usefixtures("native_read")
    async def test_driver_exit_retires_current_captures_even_if_the_watcher_started_in_an_earlier_script(self):
        from types import SimpleNamespace

        from computer_use.native.connection import Connection
        from computer_use.session.events import observations_invalidated

        from regression.compatibility.test_mcp_default_diff_delivery import fixture

        observe, _ = fixture()
        other, _ = fixture()
        source = observe("scope", publish=False)["source"]
        connection = Connection(lambda: observations_invalidated(source))
        stopped = asyncio.Event()

        async def wait():
            await stopped.wait()
            return 0

        async def connect():
            child = SimpleNamespace(wait=wait, returncode=0, stdin=SimpleNamespace(close=lambda: None))
            connection._child = child
            return connection._track(connection._watch(child))

        async def disconnect(watcher):
            stopped.set()
            await watcher
            await connection.wait_closed()

        self.runtime.task_namespace.update(
            observe=observe,
            other=other,
            connect=lambda: self.runtime.executor.run(connect),
            disconnect=lambda watcher: self.runtime.executor.run(lambda: disconnect(watcher)),
        )
        first = await self.execute("watcher = connect()\nobserve('Before')\nother('Peer')")
        self.assertFalse(first.get("isError"), first)
        interrupted = await self.runtime.execute({
            "executionId": 2,
            "code": (
                "observe('Retired slot', explicit_read=True)\nprobe.perform('sent')\n"
                "other('Peer')\nobserve('Retired pending')\ndisconnect(watcher)"
            ),
        })
        self.assertFalse(interrupted.get("isError"), interrupted)
        meta = interrupted["_meta"]["computer-use"]
        self.assertEqual([item["status"] for item in meta["receipts"]], ["dispatched"])
        self.assertEqual(len(meta["observationBlocks"]), 1)
        self.assertEqual(interrupted["content"][meta["observationBlocks"][0]["index"]]["text"], "Tree: unchanged")
        self.assertNotIn("Retired", str(interrupted["content"]))
        fresh = await self.runtime.execute({"executionId": 3, "code": "observe('Retired pending')"})
        self.assertIn("Unchanged unrelated control", fresh["content"][0]["text"])
        unchanged = await self.runtime.execute({"executionId": 4, "code": "observe('Retired pending')"})
        self.assertEqual(unchanged["content"][0]["text"], "Tree: unchanged")
        observations_invalidated(source)  # The driver can also leave between scripts.
        restarted = await self.runtime.execute({"executionId": 5, "code": "observe('Retired pending')"})
        self.assertIn("Unchanged unrelated control", restarted["content"][0]["text"])

    async def test_suspended_batch_settles_before_the_next_execution_changes_the_window(self):
        await self._suspend_batch("next(pending)")

    async def test_suspended_batch_in_copied_context_settles_before_next_execution(self):
        await self._suspend_batch("copy_context().run(next, pending)")

    async def test_normal_generator_close_settles_the_deferred_read_in_its_original_execution(self):
        await self._suspend_batch("next(pending)\npending.close()")

    async def _suspend_batch(self, advance):
        from contextlib import nullcontext
        from unittest.mock import AsyncMock

        from compat_application_fixtures import setup
        from computer_use.client.execution import execution_scope
        from computer_use.native.contracts import Binding
        from computer_use.session.events import observation_completed
        from computer_use.session.interfaces import WindowIdentity
        from computer_use.session.observation import CapturedTextDocument, lazy_observation
        from computer_use.session.observation_data import retain_observation_data

        with execution_scope(self.runtime.executor):
            controller, app = setup()
        controller.transport.retain_session = lambda _: nullcontext()
        controller.reader.directory.scoped_surfaces = AsyncMock(return_value=app._instance.directory)
        member = WindowIdentity.of(app._instance.members["a"])
        app._instance.refs["1"] = {
            "binding": Binding("session", member.instance, member.window, member.surface, "control"),
            "window_identity": member,
            "scope_kind": "window",
            "container": False,
        }
        calls = []

        def write(*args, **kwargs):
            calls.append("input")
            return {"status": "dispatched", "target": "control", "detail": "Sent once."}

        def read(*args, **kwargs):
            calls.append("read")
            view = lazy_observation(CapturedTextDocument(f"Captured after input {calls.count('input')}"))
            retain_observation_data(view, (), (), directory=app._instance.directory)
            observation_completed(
                {"source": controller, "state": view, "scope": "fixture", "view": "window", "refs": {}, "full": False}
            )
            return view

        controller.interfaces.read = AsyncMock(side_effect=read)
        controller.engine.execute = AsyncMock(side_effect=write)
        self.runtime.task_namespace.update(app=app)
        first = await self.execute(
            "from contextvars import copy_context\n"
            "button = app.element(1)\n"
            "def steps():\n"
            "    with app.batch() as group:\n"
            "        button.click()\n"
            "        yield group\n"
            "pending = steps()\n"
            f"saved = {advance}"
        )
        second = await self.runtime.execute({"executionId": 2, "code": "button.click()\nnext(pending, None)"})
        self.assertEqual(calls, ["input", "read", "input", "read"])
        for number, result in enumerate((first, second), 1):
            self.assertFalse(result.get("isError"), result)
            meta = result["_meta"]["computer-use"]
            self.assertEqual(len(meta["receipts"]), 1)
            (block,) = meta["observationBlocks"]
            self.assertEqual(block["capturedAfterAction"], 1)
            self.assertEqual(result["content"][block["index"]]["text"], f"Captured after input {number}")
        saved = self.runtime.task_namespace["saved"]
        self.assertEqual(saved.last_result.observation.text, "Captured after input 1")

    @pytest.mark.usefixtures("native_read")
    async def test_driver_exit_keeps_only_historical_access_to_the_requested_and_postwrite_views(self):
        from computer_use.session.events import (
            action_completed,
            observation_after_receipt,
            observations_before_write,
            observations_invalidated,
        )
        from computer_use.session.operations import operation_budget

        from regression.compatibility.test_mcp_default_diff_delivery import fixture

        observe, _ = fixture()
        source = observe("scope", publish=False)["source"]

        def save():
            receipt = {"target": "Save", "status": "dispatched", "detail": "Sent once."}
            with operation_budget():
                observations_before_write(source)
                action_completed(receipt)
            with operation_budget(), observation_after_receipt(receipt):
                observe("Saved cargo #7314")

        self.runtime.task_namespace.update(
            save=lambda: self.runtime.executor.call(save),
            observe=observe,
            disconnect=lambda: self.runtime.executor.call(observations_invalidated, source),
        )
        result = await self.execute(
            "save()\nobserve('Status #7314', scope='status', explicit_read=True)\n"
            "disconnect()\nraise ValueError('late script error')"
        )
        text = "\n".join(block["text"] for block in result["content"])
        meta = result["_meta"]["computer-use"]
        self.assertTrue(result["isError"])
        self.assertEqual([receipt["status"] for receipt in meta["receipts"]], ["dispatched"])
        self.assertEqual(meta["observationBlocks"], [])
        self.assertNotIn("#7314", text)
        self.assertIn("late script error", text)
        self.assertIn("Historical capture after Action #1", text)
        self.assertEqual(text.count("Historical capture"), 2)
        self.assertIn("captured_observation_1.read_details()", text)
        self.assertIn("captured_observation_2.read_details()", text)
        self.assertFalse(self.runtime.presenter._baselines.memory)
        details = await self.runtime.execute({
            "executionId": 2,
            "code": "print(captured_observation_1.read_details())\nprint(captured_observation_2.read_details())",
        })
        evidence = "\n".join(block["text"] for block in details["content"])
        self.assertIn("Saved cargo #7314", evidence)
        self.assertIn("Status #7314", evidence)
        self.assertFalse(details["_meta"]["computer-use"]["receipts"])
        self.assertFalse(self.runtime.presenter._baselines.memory)

    @pytest.mark.usefixtures("native_read")
    async def test_retired_explicit_read_history_cannot_be_replaced_by_an_older_automatic_view(self):
        from computer_use.session.events import action_completed, observation_completed, observations_before_write
        from computer_use.session.observation import CapturedTextDocument, lazy_observation
        from computer_use.session.operations import operation_budget

        from regression.background.test_macos_fixed_image_scope import prepared_window_read

        async def save_and_read():
            with pytest.MonkeyPatch.context() as monkeypatch:
                controller, read, _, _ = prepared_window_read(monkeypatch, "unknown")
                with operation_budget():
                    observations_before_write(controller)
                    action_completed({"target": "Save", "status": "dispatched", "detail": "Sent once."})
                    observation_completed({
                        "source": controller, "state": lazy_observation(CapturedTextDocument("Draft")),
                        "scope": "window", "view": "window", "refs": {}, "full": True,
                    })
                with operation_budget():
                    await read()

        self.runtime.task_namespace["save_and_read"] = lambda: self.runtime.executor.run(save_and_read)
        result = await self.execute("save_and_read()")
        text = "\n".join(block["text"] for block in result["content"])
        self.assertTrue(result["isError"])
        self.assertIn("RuntimeError: Native operation cleanup is unconfirmed", text)
        self.assertIn("Historical capture from the explicit read", text)
        self.assertIn("Historical capture after Action #1", text)
        self.assertLess(text.index("explicit read"), text.index("after Action #1"))
        self.assertNotIn("Saved entry 173", text)
        self.assertFalse(result["_meta"]["computer-use"]["observationBlocks"])
        self.assertFalse(self.runtime.presenter._baselines.memory)
        details = await self.runtime.execute({
            "executionId": 2,
            "code": "print(captured_observation_1.read_details())\nprint(captured_observation_2.read_details())",
        })
        seen = "\n".join(block["text"] for block in details["content"])
        self.assertIn("Saved entry 173", seen)
        self.assertNotIn("private", seen)
        self.assertIn("Draft", seen)
        self.assertFalse(details["_meta"]["computer-use"]["receipts"])
        self.assertFalse(self.runtime.presenter._baselines.memory)

        fresh = await self.runtime.execute({
            "executionId": 3,
            "code": (
                "from computer_use.identity import Record\n"
                "from computer_use.session.events import explicit_observation_completed\n"
                "from computer_use.session.observation import CapturedTextDocument, lazy_observation\n"
                "explicit_observation_completed(dict(source=Record(), scope='window', view='window', refs={}, "
                "full=True, state=lazy_observation(CapturedTextDocument('Fresh window'))))"
            ),
        })
        self.assertFalse(fresh.get("isError"))
        self.assertEqual(len(fresh["_meta"]["computer-use"]["observationBlocks"]), 1)
        self.assertEqual(fresh["content"][0]["text"], "Fresh window")

    async def test_hidden_historical_pages_never_evict_an_address_already_shown(self):
        result = await self.execute(
            "from computer_use.identity import Record\n"
            "from computer_use.session.events import observation_completed, observations_invalidated\n"
            "from computer_use.session.observation import CapturedTextDocument, lazy_observation\n"
            "source = Record()\n"
            "for i in range(130):\n"
            "    view = lazy_observation(CapturedTextDocument('Receipt %s' % i))\n"
            "    observation_completed(dict(source=source, state=view, scope='status', view='window',\n"
            "                               refs={}, full=False, explicitRead=True))\n"
            "observations_invalidated(source)"
        )
        self.assertIn("captured_observation_1.read_details()", result["content"][0]["text"])
        original = await self.runtime.execute({"executionId": 2, "code": "print(captured_observation_1.read_details())"})
        self.assertIn("Receipt 0", original["content"][0]["text"])
