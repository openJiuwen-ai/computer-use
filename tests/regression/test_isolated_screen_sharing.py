# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
import sys
from unittest.mock import AsyncMock

import pytest
from computer_use.native import isolated_screen_sharing as sharing


def test_explicit_attach_only_does_not_issue_connector_commands(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_DESKTOP_CONNECTOR", "")
    monkeypatch.setattr(sharing, "_other_uid", lambda _: 502)
    command = AsyncMock()
    monkeypatch.setattr(sharing, "_command", command)
    assert asyncio.run(sharing.ensure("agent")) is None
    asyncio.run(sharing.stop("agent"))
    command.assert_not_awaited()


@pytest.mark.skipif(sys.platform != "darwin", reason="Darwin process exit notification")
def test_two_observers_share_one_owner_and_only_explicit_stop_disconnects(monkeypatch):
    async def run():
        monkeypatch.setattr(sharing, "_other_uid", lambda _: 502)
        monkeypatch.setattr(sharing, "_client", lambda: "/test/connector")
        owner = await asyncio.create_subprocess_exec(sys.executable, "-c", "import time; time.sleep(60)")
        identifier = "38C5C094-B8C5-48F2-8273-56367D8EEFFE"
        info = {"state": "disconnected"}
        calls = []

        async def request(client, *args):
            nonlocal info
            calls.append(args)
            if args[0] == "connect":
                info = {"state":"connected", "account":"agent", "connectionID":identifier, "pid":owner.pid}
            if args[0] == "disconnect":
                assert args[1].upper() == identifier
                owner.terminate()
            return dict(info)

        monkeypatch.setattr(sharing, "_command", request)
        try:
            first = await sharing.ensure("agent")
            second = await sharing.ensure("agent")
            try:
                first.close()
                sharing.verify("agent", second)
                assert calls.count(("connect", "agent")) == 1
                assert all(call[0] != "disconnect" for call in calls)
                watcher = asyncio.create_task(sharing.wait_lost("agent", second))
                await asyncio.sleep(0)
                await sharing.stop("agent", second)
                await asyncio.wait_for(watcher, 2)
                assert not sharing.is_current("agent", second)
                info["connectionID"] = "55555555-5555-4555-8555-555555555555"
                await sharing.stop("agent", second)
                assert sum(call[0] == "disconnect" for call in calls) == 1
            finally:
                second.close()
        finally:
            if owner.returncode is None:
                try:
                    owner.terminate()
                except ProcessLookupError:
                    pass
            await owner.wait()

    asyncio.run(run())


def test_stop_ignores_other_accounts(monkeypatch):
    monkeypatch.setattr(sharing, "_client", lambda: "/test/connector")
    command = AsyncMock(return_value={"state": "connected", "account": "different", "connectionID": "another"})
    monkeypatch.setattr(sharing, "_command", command)
    asyncio.run(sharing.stop("agent"))
    command.assert_awaited_once_with("/test/connector", "status")


def test_explicit_connector_path_must_be_executable(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_DESKTOP_CONNECTOR", str(tmp_path / "missing"))
    with pytest.raises(ValueError, match="DesktopConnector"):
        sharing._client()
