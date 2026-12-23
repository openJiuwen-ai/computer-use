# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
from contextlib import contextmanager
from types import SimpleNamespace
from uuid import uuid4

import pytest
from computer_use import Computer
from computer_use.client.execution import SessionExecutor, execution_scope
from computer_use.native.contracts import Binding, HostPolicy, Intent
from computer_use.native.transport import ConnectionPort
from computer_use.session.operations import application_activity_scope
from computer_use_mcp.runtime import Runtime
from computer_use_mcp.session import ExecutionSession


def test_real_worker_keeps_turn_across_scripts_and_releases_without_resetting_namespace():
    async def run():
        owner = ExecutionSession()
        first, second = str(uuid4()), str(uuid4())
        try:
            start = await owner.execute(
                "from computer_use.session.operations import application_activity_scope as scope\n"
                "shared = ['original']\nprint(scope.get())", activity_scope=first,
            )
            assert first in start["content"][0]["text"]
            same = await owner.execute("shared.append('second call'); print(scope.get())", activity_scope=first)
            assert first in same["content"][0]["text"]
            last_write = same["_meta"]["computer-use"]["progress"]
            end = await owner.end_activity_scope(first)
            assert end["_meta"]["computer-use"]["activityCleanup"] == []
            assert owner._last_progress == last_write
            assert (await owner.execute("shared.clear()", activity_scope=first))["isError"]
            later = await owner.execute("print(shared, scope.get())", activity_scope=second)
            text = later["content"][0]["text"]
            assert "original" in text and "second call" in text and second in text
            legacy = await owner.execute("print(scope.get())")
            assert "None" in legacy["content"][0]["text"]
        finally:
            await owner.close()

    asyncio.run(run())


class ScopeDriver:
    platform = "macos"
    protocol_version = 6
    capabilities = frozenset({"nativeAppActivityScopesV1"})

    def __init__(self, session):
        self.session_identity = (1, session)
        self.end_requests = []
        self.fail_end = False
        self.closed = 0

    def close(self):
        self.closed += 1
        self.session_identity = None

    @contextmanager
    def retain_session(self, identity):
        assert self.session_identity == identity
        yield

    async def request(self, method, params, options):
        if method == "begin":
            return {"target": params["target"], "operation": "write"}
        assert method == "endActivityScope"
        self.end_requests.append(self.session_identity)
        if self.fail_end:
            raise ConnectionError("lost cleanup acknowledgement")
        return {"releasedApplications": 1, "deactivationsPosted": 1}


async def start_scoped_write(port, scope):
    token = application_activity_scope.set(scope)
    try:
        target = Binding(port.connection.session_identity[1], None, None, None)
        await port.begin(Intent("click"), target, 500)
    finally:
        application_activity_scope.reset(token)


class HandoffDriver(ScopeDriver):
    capabilities = ScopeDriver.capabilities | {"nativeClosedActivityHandoffV1"}

    def __init__(self, name, **members):
        super().__init__(name)
        self.members = {scope: set(groups) for scope, groups in members.items()}
        self.fail_handoff = False

    async def request(self, method, params, options):
        scope = params["activityScope"]
        if method == "compactActivityScope":
            if params["coveredBy"] and self.fail_handoff:
                raise ConnectionError("lost handoff acknowledgement")
            held = self.members[scope]
            covered = held.intersection(params["coveredBy"])
            held.difference_update(covered)
            return {"groups": sorted(held), "complete": not held, "heldByOtherDrivers": len(covered)}
        if method == "endActivityScope":
            self.end_requests.append(scope)
            count = len(self.members.pop(scope))
            return {"releasedApplications": count, "deactivationsPosted": count, "pending": False}
        return await super().request(method, params, options)


def test_direct_sdk_closes_its_own_driver_when_handoff_is_available(monkeypatch):
    driver = HandoffDriver("direct", main=["A"])
    port = ConnectionPort(driver, HostPolicy())
    controller = SimpleNamespace(port=port, transport=driver)
    monkeypatch.setattr("computer_use.client.factory.session_controller", lambda **_: controller)
    with Computer():
        asyncio.run(start_scoped_write(port, "main"))
    assert driver.closed == 1 and driver.members == {"main": {"A"}} and driver.end_requests == []


def test_early_driver_exit_failure_keeps_the_zero_use_receipt(monkeypatch):
    from unittest.mock import AsyncMock

    async def run():
        driver = HandoffDriver("unused", main=[])
        driver.wait_closed = AsyncMock(side_effect=[OSError("exit unconfirmed"), None])
        port = ConnectionPort(driver, HostPolicy())
        controller = SimpleNamespace(port=port, transport=driver)
        monkeypatch.setattr("computer_use.client.factory.session_controller", lambda **_: controller)
        executor = SessionExecutor(asyncio.get_running_loop())
        try:
            with execution_scope(executor):
                client = Computer()
            await start_scoped_write(port, "main")
            await asyncio.to_thread(client.close)
            assert executor.has_activity_scope("main")
            result = await end_at_runtime(executor, "main")
            before, exit_failure = result["_meta"]["computer-use"]["activityCleanup"]
            assert result["isError"] and before["releasedApplications"] == 0
            assert exit_failure["reason"] == "driverCloseUnconfirmed" and exit_failure["driverSession"] == "unused"
            assert driver.end_requests == ["main"]
        finally:
            await executor.aclose()

    asyncio.run(run())


@pytest.mark.parametrize("disconnect", [False, True])
def test_closed_clients_transfer_only_matching_turn_and_app_and_keep_generation_receipts(monkeypatch, disconnect):
    async def run():
        executor = SessionExecutor(asyncio.get_running_loop())

        async def client_for(driver):
            port = ConnectionPort(driver, HostPolicy())
            controller = SimpleNamespace(port=port, transport=driver)
            monkeypatch.setattr("computer_use.client.factory.session_controller", lambda **_: controller)
            with execution_scope(executor):
                client = Computer()
            for scope in driver.members:
                await start_scoped_write(port, scope)
            return client

        first = HandoffDriver("first", main=["A", "B"], other=["A"])
        second = HandoffDriver("second", main=["A"])
        third = HandoffDriver("third", main=["B"])
        opened = HandoffDriver("still open", main=["A"])
        try:
            live_client = await client_for(opened)
            old_client = await client_for(first)
            await asyncio.to_thread(old_client.close)
            await asyncio.to_thread((await client_for(second)).close)
            assert first.members == {"main": {"B"}, "other": {"A"}} and first.closed == 0
            assert opened.members["main"] == {"A"} and not opened.end_requests
            first.fail_handoff = disconnect
            await asyncio.to_thread((await client_for(third)).close)
            assert first.closed == 0 and first.members["other"] == {"A"}
            if disconnect:
                first.session_identity = (2, "replacement")
            result = await end_at_runtime(executor, "main")
            reports = result["_meta"]["computer-use"]["activityCleanup"]
            assert {r["driverSession"] for r in reports} == {"first", "second", "third", "still open"}
            previous = [r for r in reports if r["driverSession"] == "first"]
            if disconnect:
                assert result["isError"] and {r["reason"] for r in previous} == {"activityHandoffUnconfirmed", "driverSessionEnded"}
                assert next(r for r in previous if r["reason"] == "driverSessionEnded")["heldByOtherDrivers"] == 1
            else:
                assert previous[0]["heldByOtherDrivers"] == 2 and previous[0]["deactivationsPosted"] == 0
            assert first.closed == 0 and second.closed == third.closed == 1 and opened.closed == 0
            await executor.end_activity_scope("other")
            assert first.closed == 1 and first.end_requests == ([] if disconnect else ["main", "other"])
            await asyncio.to_thread(live_client.close)
            assert opened.closed == 1
        finally:
            await executor.aclose()

    asyncio.run(run())


async def end_at_host(scope, *ports):
    executor = SessionExecutor(asyncio.get_running_loop())
    for port in ports:
        executor.register(SimpleNamespace(port=port, transport=None))
    try:
        return await end_at_runtime(executor, scope)
    finally:
        await executor.aclose()


async def end_at_runtime(executor, scope):
    replies = []
    host = SimpleNamespace(closed=False, executor=executor, send=replies.append)
    result = await Runtime.execute(host, {"code": None, "activityScope": scope})
    assert replies == [result]
    return result


@pytest.mark.parametrize("replacement", [None, (2, "new")])
def test_lost_driver_cleanup_is_reported_without_sending_to_its_replacement(replacement):
    async def run():
        driver = ScopeDriver("old")
        port = ConnectionPort(driver, HostPolicy())
        await start_scoped_write(port, "turn")
        driver.session_identity = replacement
        result = await end_at_host("turn", port)
        assert result["isError"]
        lost, = result["_meta"]["computer-use"]["activityCleanup"]
        assert (lost["driverSession"], lost["cleanup"], lost["reason"]) == ("old", "unconfirmed", "driverSessionEnded")
        assert driver.end_requests == []

    asyncio.run(run())


def test_later_generation_and_other_connections_keep_their_individual_cleanup_receipts():
    async def run():
        driver = ScopeDriver("old")
        port = ConnectionPort(driver, HostPolicy())
        await start_scoped_write(port, "turn")
        driver.session_identity = (2, "current")
        await start_scoped_write(port, "turn")
        await start_scoped_write(port, "turn")
        failed = ScopeDriver("unacknowledged")
        failed.fail_end = True
        failed_port = ConnectionPort(failed, HostPolicy())
        await start_scoped_write(failed_port, "turn")

        result = await end_at_host("turn", port, failed_port)
        assert result["isError"]
        reports = {item["driverSession"]: item for item in result["_meta"]["computer-use"]["activityCleanup"]}
        assert reports["old"]["reason"] == "driverSessionEnded"
        assert reports["current"]["deactivationsPosted"] == 1
        assert reports["unacknowledged"]["cleanup"] == "unconfirmed"
        assert "deactivationsPosted" not in reports["unacknowledged"]
        await end_at_host("turn", port, failed_port)
        assert driver.end_requests == [(2, "current")]
        assert failed.end_requests == [(1, "unacknowledged")]

    asyncio.run(run())


@pytest.mark.parametrize("disconnect", [False, True])
def test_explicit_close_preserves_turn_ownership_and_reports_until_last_scope(monkeypatch, disconnect):
    async def run():
        driver = ScopeDriver("original")
        port = ConnectionPort(driver, HostPolicy())
        controller = SimpleNamespace(port=port, transport=driver)
        monkeypatch.setattr("computer_use.client.factory.session_controller", lambda **_: controller)
        executor = SessionExecutor(asyncio.get_running_loop())
        try:
            with execution_scope(executor):
                client = Computer()
            await start_scoped_write(port, "first")
            await start_scoped_write(port, "second")
            if disconnect:
                driver.session_identity = None
            await asyncio.to_thread(client.close)
            with pytest.raises(RuntimeError, match="closed"):
                await asyncio.to_thread(client.app, "test")
            if not disconnect:
                assert driver.closed == 0
            for scope in ("first", "second"):
                result = await end_at_runtime(executor, scope)
                report, = result["_meta"]["computer-use"]["activityCleanup"]
                assert report["driverSession"] == "original"
                if disconnect:
                    assert report["cleanup"] == "unconfirmed" and result["isError"]
                else:
                    assert report["releasedApplications"] == 1 and not result.get("isError")
                    assert driver.closed == (scope == "second")
            assert len(driver.end_requests) == (0 if disconnect else 2)
        finally:
            await executor.aclose()
        assert driver.closed == 1

    asyncio.run(run())


@pytest.mark.parametrize("platform,scoped", [("windows", True), ("linux", True), ("macos", False)])
def test_ineligible_driver_closes_immediately_inside_a_turn(monkeypatch, platform, scoped):
    async def run():
        driver = ScopeDriver("original")
        driver.platform = platform
        if not scoped:
            driver.capabilities = frozenset()
        port = ConnectionPort(driver, HostPolicy())
        controller = SimpleNamespace(port=port, transport=driver)
        monkeypatch.setattr("computer_use.client.factory.session_controller", lambda **_: controller)
        executor = SessionExecutor(asyncio.get_running_loop())
        try:
            with execution_scope(executor):
                client = Computer()
            await start_scoped_write(port, "turn")
            await asyncio.to_thread(client.close)
            assert driver.closed == 1
            assert (await end_at_runtime(executor, "turn"))["_meta"]["computer-use"]["activityCleanup"] == []
            assert driver.end_requests == []
        finally:
            await executor.aclose()

    asyncio.run(run())


def test_failed_transport_retirement_keeps_native_end_acknowledgements(monkeypatch):
    from unittest.mock import AsyncMock

    async def run():
        executor = SessionExecutor(asyncio.get_running_loop())
        first, other = ScopeDriver("first"), ScopeDriver("other")
        first.wait_closed = AsyncMock(side_effect=[OSError("exit was not observed"), None])
        try:
            for driver in (first, other):
                port = ConnectionPort(driver, HostPolicy())
                controller = SimpleNamespace(port=port, transport=driver)
                monkeypatch.setattr("computer_use.client.factory.session_controller", lambda controller=controller, **_: controller)
                with execution_scope(executor):
                    client = Computer()
                await start_scoped_write(port, "turn")
                await asyncio.to_thread(client.close)
            result = await end_at_runtime(executor, "turn")
            reports = result["_meta"]["computer-use"]["activityCleanup"]
            assert result["isError"]
            assert {report["driverSession"] for report in reports if report.get("releasedApplications") == 1} == {"first", "other"}
            assert any(report.get("reason") == "driverCloseUnconfirmed" for report in reports)
            assert other.closed == 1
        finally:
            await executor.aclose()

    asyncio.run(run())


def test_worker_replacement_preserves_the_prior_turn_cleanup_uncertainty():
    async def run():
        session = ExecutionSession()
        scope, unused = str(uuid4()), str(uuid4())
        try:
            script = (
                "from types import SimpleNamespace\n"
                "from computer_use.client.execution import session_executor\n"
                "from computer_use.session.operations import application_activity_scope as scope\n"
                "executor = session_executor()\n"
                "port = SimpleNamespace(activity_scopes={scope.get()})\n"
                "executor.call(executor.register, SimpleNamespace(port=port, transport=None))"
            )
            assert not (await session.execute(script, activity_scope=scope)).get("isError")
            assert not (await session.execute("print('read only')", activity_scope=unused)).get("isError")
            await session.reset()
            assert not (await session.execute("print('new')", activity_scope=scope)).get("isError")
            end = await session.end_activity_scope(scope)
            assert end["isError"]
            report, = end["_meta"]["computer-use"]["activityCleanup"]
            assert report["cleanup"] == "unconfirmed" and report["reason"] == "workerSessionEnded"
            assert not (await session.end_activity_scope(unused)).get("isError")
        finally:
            await session.close()

    asyncio.run(run())


@pytest.mark.parametrize("still_active", [False, True])
def test_completed_handoff_receipts_survive_worker_replacement(still_active):
    async def run():
        session = ExecutionSession()
        scope = str(uuid4())
        known = {"driverSession": "original", "driverGeneration": 0, "heldByOtherDrivers": 1,
                 "releasedApplications": 1, "deactivationsPosted": 0, "pending": False}
        try:
            script = (
                "from types import SimpleNamespace\n"
                "from computer_use.client.execution import session_executor\n"
                "executor = session_executor()\n"
                f"executor.call(executor._early_activity_reports.update, {{{scope!r}: [{known!r}]}})\n"
            )
            if still_active:
                script += f"executor.call(executor.register, SimpleNamespace(port=SimpleNamespace(activity_scopes={{{scope!r}}}), transport=None))"
            result = await session.execute(script, activity_scope=scope)
            assert not result.get("isError")
            generation = session._generation
            await session.reset()
            end = await session.end_activity_scope(scope)
            expected = [known]
            if still_active:
                expected.append({"workerGeneration": generation, "cleanup": "unconfirmed", "reason": "workerSessionEnded"})
            assert end["_meta"]["computer-use"]["activityCleanup"] == expected
            assert bool(end.get("isError")) is still_active
            assert await session.end_activity_scope(scope) == end
        finally:
            await session.close()

    asyncio.run(run())


@pytest.mark.parametrize("prior_worker", [False, True])
def test_worker_exiting_during_end_keeps_its_missing_ack(prior_worker, tmp_path):
    async def run():
        session = ExecutionSession()
        scope = str(uuid4())
        marker = tmp_path / "end-calls"
        use = (
            "import os\nfrom pathlib import Path\nfrom types import SimpleNamespace\n"
            "from computer_use.client.execution import session_executor\n"
            "from computer_use.session.operations import application_activity_scope\n"
            "class Port:\n"
            "    activity_scopes = {application_activity_scope.get()}\n"
            "    async def end_activity_scope(self, scope):\n"
            f"        with Path({str(marker)!r}).open('a') as log: log.write(scope + '\\n')\n"
            "        os._exit(23)\n"
            "executor = session_executor()\n"
            "executor.call(executor.register, SimpleNamespace(port=Port(), transport=None))"
        )
        expected = []
        try:
            if prior_worker:
                assert not (await session.execute(use, activity_scope=scope)).get("isError")
                expected.append({"workerGeneration": session._generation, "cleanup": "unconfirmed",
                                 "reason": "workerSessionEnded"})
                await session.reset()
            assert not (await session.execute(use, activity_scope=scope)).get("isError")
            expected.append({"workerGeneration": session._generation, "cleanup": "unconfirmed",
                             "reason": "workerCleanupUnconfirmed"})
            end = await session.end_activity_scope(scope)
            assert end["isError"] and end["_meta"]["computer-use"]["activityCleanup"] == expected
            assert "exited" in end["content"][0]["text"]
            assert not (await session.execute("print('replacement worker')")).get("isError")
            assert await session.end_activity_scope(scope) == end
            assert marker.read_text().splitlines() == [scope]
        finally:
            await session.close()

    asyncio.run(run())


@pytest.mark.parametrize("disconnect", [False, True])
def test_reference_turn_retains_missing_ack_without_sending_end_to_a_new_mcp_session(disconnect):
    from unittest.mock import AsyncMock

    from mcp.types import CallToolResult

    from computer_use_agent import McpConfig
    from computer_use_agent.connection import McpConnection

    async def run():
        connection = McpConnection(McpConfig(command="unused"))
        original = SimpleNamespace(call_tool=AsyncMock(return_value=CallToolResult(content=[])))
        replacement = SimpleNamespace(call_tool=AsyncMock())
        connection.session, connection.start = original, AsyncMock()
        connection.info = SimpleNamespace(capabilities=SimpleNamespace(experimental={"computer-use-activity-scope": {"version": 1}}))
        async with connection.activity_turn() as turn:
            await turn.run(connection.call("computer_use", {"code": "pass"}))
            if disconnect:
                connection.session = replacement
            else:
                original.call_tool.side_effect = ConnectionError("end acknowledgement lost")
        assert turn.cleanup.isError
        report, = turn.cleanup.meta["computer-use"]["activityCleanup"]
        assert report["cleanup"] == "unconfirmed"
        assert report["reason"] == ("hostSessionEnded" if disconnect else "cleanupRequestFailed")
        replacement.call_tool.assert_not_awaited()

    asyncio.run(run())


@pytest.mark.parametrize("disable_scope_capability", [False, True])
def test_reference_turns_reject_an_inherited_first_call_after_exit_at_the_real_worker(tmp_path, disable_scope_capability):
    from computer_use_agent import AgentConfig, McpConfig
    from computer_use_agent.connection import McpConnection

    async def run():
        config = AgentConfig().mcp_config()
        connection = McpConnection(McpConfig(command=config.command, args=config.args, env={"COMPUTER_USE_LOG_DIR": str(tmp_path)}))
        release = asyncio.Event()

        async def child():
            await release.wait()
            return await connection.call("computer_use", {"code": "marks = ['late']"})

        async def spawn():
            return asyncio.create_task(child())

        try:
            async with connection.activity_turn() as old:
                pending = await old.run(spawn())
            release.set()
            rejected = await pending
            started_by_late_call = connection._task is not None
            if disable_scope_capability:
                await connection.start()
                connection.info.capabilities.experimental.pop("computer-use-activity-scope", None)
            async with connection.activity_turn() as fresh:
                reply = await fresh.run(connection.call("computer_use", {
                    "code": (
                        "from computer_use.session.operations import application_activity_scope\n"
                        "marks = globals().get('marks', []); marks.append('fresh'); print(marks)\n"
                        "print(application_activity_scope.get())"
                    ),
                }))
            scoped = connection.info.capabilities.experimental.get("computer-use-activity-scope") == {"version": 1}
            assert not reply.isError and reply.content[0].text.splitlines() == ["['fresh']", fresh.id if scoped else "None"]
            assert rejected.isError and "has ended" in rejected.content[0].text
            assert not started_by_late_call and old.cleanup is None
            if scoped:
                assert fresh.cleanup.meta["computer-use"]["activityCleanup"] == []
            else:
                assert fresh.session is None and fresh.cleanup is None
        finally:
            await connection.close()

    asyncio.run(run())


@pytest.mark.parametrize("boundary", ["lock", "connect", "reset", "dispatched"])
def test_reference_turn_closes_queued_calls_and_finishes_dispatched_work(boundary):
    from mcp.types import CallToolResult

    from computer_use_agent import McpConfig
    from computer_use_agent.connection import McpConnection

    async def run():
        connection = McpConnection(McpConfig(command="unused"))
        entered, release = asyncio.Event(), asyncio.Event()
        sent = []

        async def start():
            if boundary == "connect" and not release.is_set():
                entered.set()
                await release.wait()

        async def call_tool(name, *, arguments, meta=None):
            scope = (meta or {}).get("computer-use-activity-scope", {})
            if name == "computer_use_reset":
                sent.append("reset")
                if boundary == "reset":
                    entered.set()
                    await release.wait()
            elif scope.get("end"):
                sent.append(("end", scope["id"]))
            else:
                sent.append((arguments["code"], scope["id"]))
                if boundary == "dispatched" and arguments["code"] == "old":
                    entered.set()
                    await release.wait()
            return CallToolResult(content=[])

        connection.start = start
        connection.session = SimpleNamespace(call_tool=call_tool)
        connection.info = SimpleNamespace(capabilities=SimpleNamespace(experimental={"computer-use-activity-scope": {"version": 1}}))
        connection._needs_reset = boundary != "dispatched"

        async def child():
            if boundary == "lock":
                entered.set()
            return await connection.call("computer_use", {"code": "old"})

        async def spawn():
            return asyncio.create_task(child())

        if boundary == "lock":
            await connection._lock.acquire()
        async with connection.activity_turn() as old:
            pending = await old.run(spawn())
            await entered.wait()
            if boundary == "dispatched":
                asyncio.get_running_loop().call_soon(release.set)
        if boundary == "lock":
            connection._lock.release()
        release.set()
        result = await pending

        if boundary == "dispatched":
            assert not result.isError and not old.cleanup.isError
            assert sent == [("old", old.id), ("end", old.id)]
        else:
            assert sent == (["reset"] if boundary == "reset" else [])
            assert result.isError and "has ended" in result.content[0].text and old.cleanup is None
            assert all("reset failed" not in block.text.lower() for block in result.content)
            assert connection._needs_reset == (boundary != "reset")
        async with connection.activity_turn() as fresh:
            result = await fresh.run(connection.call("computer_use", {"code": "fresh"}))
        assert not result.isError and sent[-2:] == [("fresh", fresh.id), ("end", fresh.id)]
        assert sent.count("reset") == (0 if boundary == "dispatched" else 1)

    asyncio.run(run())


@pytest.mark.parametrize("cancel_first", [False, True])
def test_overlapping_end_requests_share_one_cleanup_and_its_actual_receipt(cancel_first):
    async def run():
        session = ExecutionSession()
        scope = str(uuid4())
        session._worker = SimpleNamespace(failed=False)
        session._activity_workers[scope] = {session._generation}
        begun, release = asyncio.Event(), asyncio.Event()
        calls = []
        report = {"cleanup": "unconfirmed", "reason": "nativeCleanupFailed"}
        reply = {"isError": True, "content": [], "_meta": {"computer-use": {"activityCleanup": [report]}}}

        async def execute(code, *, activity_scope):
            calls.append((code, activity_scope))
            begun.set()
            await release.wait()
            return reply

        session.execute = execute
        first = asyncio.create_task(session.end_activity_scope(scope))
        await begun.wait()
        if cancel_first:
            first.cancel()
            with pytest.raises(asyncio.CancelledError):
                await first
        second = asyncio.create_task(session.end_activity_scope(scope))
        await asyncio.sleep(0)
        release.set()
        assert (await second) == reply
        if not cancel_first:
            assert (await first) == reply
        assert calls == [(None, scope)]
    asyncio.run(run())


def test_ending_unused_scope_does_not_wait_for_another_turns_script():
    async def run():
        session = ExecutionSession()
        try:
            other = session.execute("import time; time.sleep(0.4)", activity_scope=str(uuid4()))
            ended = asyncio.create_task(session.end_activity_scope(str(uuid4())))
            done, _ = await asyncio.wait([ended, other], return_when=asyncio.FIRST_COMPLETED)
            assert ended in done and not other.done()
            assert (await ended)["_meta"]["computer-use"]["activityCleanup"] == []
            assert not (await other).get("isError")
        finally:
            await session.close()
    asyncio.run(run())


def test_end_received_before_first_script_closes_only_that_scope(tmp_path):
    from computer_use_mcp.server import ComputerUseServer
    from mcp.shared.memory import create_connected_server_and_client_session

    async def run():
        host = ComputerUseServer()
        marker = tmp_path / "late-write"
        scope = str(uuid4())
        key = "computer-use-activity-scope"
        try:
            async with create_connected_server_and_client_session(host.server) as client:
                ended = await client.call_tool("computer_use", {}, meta={key: {"id": scope, "end": True}})
                assert not ended.isError
                late = await client.call_tool("computer_use", {
                    "code": f"from pathlib import Path\nPath({str(marker)!r}).touch()",
                }, meta={key: {"id": scope}})
                assert late.isError and not marker.exists()
                fresh = await client.call_tool("computer_use", {"code": "print('ready')"}, meta={key: {"id": str(uuid4())}})
                assert not fresh.isError and fresh.content[0].text == "ready"
        finally:
            await host.close()
    asyncio.run(run())


def test_cancelled_mcp_caller_can_retrieve_cleanup_after_the_worker_finished(monkeypatch):
    from computer_use_mcp.server import ComputerUseServer
    from mcp import types
    from mcp.shared.memory import create_connected_server_and_client_session
    from mcp.shared.session import RequestResponder

    async def run():
        host = ComputerUseServer()
        host.session = ExecutionSession()
        scope = str(uuid4())
        report = {"cleanup": "unconfirmed", "reason": "nativeCleanupFailed"}
        host.session._completed_activity[scope] = [report]
        metadata = {"computer-use-activity-scope": {"id": scope, "end": True}}
        ready, release = asyncio.Event(), asyncio.Event()
        respond = RequestResponder.respond

        async def delay_first_reply(responder, response):
            result = getattr(response, "root", None)
            if isinstance(result, types.CallToolResult) and not ready.is_set():
                assert result.isError and result.meta["computer-use"]["activityCleanup"] == [report]
                ready.set()
                await release.wait()
            await respond(responder, response)

        monkeypatch.setattr(RequestResponder, "respond", delay_first_reply)
        try:
            async with create_connected_server_and_client_session(host.server) as client:
                first = asyncio.create_task(client.call_tool("computer_use", {}, meta=metadata))
                try:
                    await asyncio.wait_for(ready.wait(), 5)
                    first.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await first
                    retried = await client.call_tool("computer_use", {}, meta=metadata)
                    assert retried.isError and retried.meta["computer-use"]["activityCleanup"] == [report]
                finally:
                    release.set()
        finally:
            await host.close()

    asyncio.run(run())


@pytest.mark.parametrize("session_state", ["connected", "closed", "replaced"])
def test_cancelling_turn_exit_keeps_cleanup_bound_to_its_original_connection(session_state, tmp_path):
    from unittest.mock import AsyncMock

    from computer_use_agent import AgentConfig, McpConfig
    from computer_use_agent.connection import McpConnection

    async def run():
        config = AgentConfig().mcp_config()
        connection = McpConnection(McpConfig(command=config.command, args=config.args, env={"COMPUTER_USE_LOG_DIR": str(tmp_path)}))
        replacement = SimpleNamespace(call_tool=AsyncMock())
        try:
            await connection.start()
            # Exercise the scoped client contract with the real stdio host and the scope-aware port below.
            connection.info.capabilities.experimental["computer-use-activity-scope"] = {"version": 1}
            activity = connection.activity_turn()
            turn = await activity.__aenter__()
            result = await turn.run(connection.call("computer_use", {"code": (
                "from types import SimpleNamespace\n"
                "from computer_use.client.execution import session_executor\n"
                "from computer_use.session.operations import application_activity_scope\n"
                "class Port:\n"
                "    activity_scopes = {application_activity_scope.get()}\n"
                "    async def end_activity_scope(self, scope):\n"
                "        self.activity_scopes.remove(scope)\n"
                "        return [{'cleanup': 'complete', 'scope': scope}]\n"
                "executor = session_executor()\n"
                "executor.call(executor.register, SimpleNamespace(port=Port(), transport=None))"
            )}))
            assert not result.isError and turn.session is connection.session
            async with connection._lock:
                exiting = asyncio.create_task(activity.__aexit__(None, None, None))
                await asyncio.sleep(0)
                assert turn.ended
                exiting.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await exiting
                if session_state == "closed":
                    await connection.close()
                elif session_state == "replaced":
                    connection.session = replacement
            # Queue behind cleanup at the same connection boundary before inspecting its receipt.
            async with connection._lock:
                assert turn.cleanup is not None
                reports = turn.cleanup.meta["computer-use"]["activityCleanup"]
            if session_state == "connected":
                late = await connection.session.call_tool("computer_use", {"code": "print('late')"},
                    meta={"computer-use-activity-scope": {"id": turn.id}})
                assert late.isError and "ended" in late.content[0].text
                assert not turn.cleanup.isError and reports == [{"cleanup": "complete", "scope": turn.id}]
            else:
                assert turn.cleanup.isError and reports == [{"cleanup": "unconfirmed", "reason": "hostSessionEnded"}]
            replacement.call_tool.assert_not_awaited()
        finally:
            await connection.close()

    asyncio.run(run())
