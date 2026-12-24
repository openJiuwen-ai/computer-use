# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Realtime limits are optional, cover actual dispatches, and survive the panel configuration path."""

import asyncio

import pytest

from computer_use_agent.cli import realtime, realtime_ui
from computer_use_agent.cli.models import ModelCatalog, SelectionError
from computer_use_agent.cli.realtime_config import ProfileError, load_profile, profile_from_settings


def test_default_and_explicit_cli_and_panel_limits(tmp_path):
    args = ["--task", "核对清单", "--mode", "execute"]
    assert realtime.parse_args(args).max_calls is None
    path = tmp_path / "profile.yaml"
    path.write_text("protocol: realtime\nmodel: voice\nmax_calls: 12\n")
    using_profile = [*args, "--config", str(path)]
    assert realtime.parse_args(using_profile).max_calls == 12
    assert realtime.parse_args([*using_profile, "--max-calls", "51"]).max_calls == 51
    request = {"kind": "voice", "execute": True, "max_calls": 999}
    assert realtime_ui.options(request, profile=load_profile(unified=path)).max_calls == 12
    with pytest.raises(SystemExit):
        realtime.parse_args([*using_profile, "--max-calls", "0"])


def test_limits_belong_to_the_selected_realtime_model():
    catalog = ModelCatalog.parse(
        {
            "models": {
                "one": {"protocol": "realtime", "model": "one", "max_calls": 2},
                "two": {"protocol": "realtime", "model": "two"},
                "text": {"model": "normal"},
            },
            "max_iterations": 31,
        }
    )
    assert profile_from_settings(catalog.realtime("one")).max_calls == 2
    assert profile_from_settings(catalog.realtime("two")).max_calls is None
    assert catalog.ordinary("text") == {"model": "normal", "max_iterations": 31}
    with pytest.raises(SelectionError):
        ModelCatalog.parse({"models": {"text": {"model": "normal", "max_calls": 5}}})


@pytest.mark.parametrize("value", [0, -1, 0.5, True, False, "10", None])
def test_realtime_config_requires_a_positive_integer_if_present(value):
    with pytest.raises(ProfileError, match="max_calls"):
        profile_from_settings({"max_calls": value})


def test_unbounded_budget_also_accepts_a_single_batch_over_forty(monkeypatch):
    from test_task import desktop, finish, result, simulate

    calls = tuple(desktop(str(i), f"read({i})") for i in range(42))
    replies = [calls, (finish("completed", "核对完成", "末条已读"),)]
    session, final = simulate(monkeypatch, replies, [result("末条已读") for _ in calls])
    assert session.call.await_count == final["calls"] == len(calls)
    assert list(session.sent) == [*(call.call_id for call in calls), "final"]
    assert final["outcome"] == "completed"


@pytest.mark.parametrize(
    "limit, requested, expected", [(None, 42, "completed"), (2, 2, "completed"), (2, 3, "unverified")]
)
def test_real_harness_does_not_stop_unbounded_realtime_at_forty(monkeypatch, limit, requested, expected):
    pytest.importorskip("openjiuwen")
    from test_incremental import Peer
    from test_task import result

    from computer_use_agent import ComputerUseToolkit

    async def run():
        peer = Peer(monkeypatch)
        events = []
        dispatches = []
        settings = {}
        if limit is not None:
            settings["max_calls"] = limit
        stream = realtime_ui.Stream(events.append, profile=profile_from_settings(settings))

        async def call(self, name, inputs, *, before_dispatch):
            assert before_dispatch()
            dispatches.append(inputs["code"])
            return result("核对通过")

        send = peer.send

        async def respond(data):
            await send(data)
            if peer.requests.empty():
                return
            peer.requests.get_nowait()
            i = len(dispatches)
            if i < requested:
                peer.complete(("computer_use", str(i), {"code": f"read({i})"}))
            else:
                peer.complete(
                    ("finish_task", "done", {"status": "completed", "message": "完成", "evidence": "核对通过"})
                )

        monkeypatch.setattr(ComputerUseToolkit, "call", call)
        monkeypatch.setattr(peer, "send", respond)
        async with asyncio.timeout(18):
            await stream.receive({"action": "start", "id": "test", "kind": "text", "text": "核对清单", "execute": True})
            await stream.job
        assert events[-1]["calls"] == len(dispatches) == min(requested, limit or requested)
        assert events[-1]["outcome"] == expected
        assert peer.connect.await_count == 1 and peer.closed

    asyncio.run(run())


def test_one_refused_call_does_not_consume_the_only_dispatch(monkeypatch):
    pytest.importorskip("openjiuwen")
    from test_incremental import Peer
    from test_task import result

    from computer_use_agent import ComputerUseToolkit

    async def run():
        peer = Peer(monkeypatch)
        events, sent = [], []
        profile = profile_from_settings({"max_calls": 1})
        stream = realtime_ui.Stream(events.append, profile=profile)

        async def call(self, name, inputs, *, before_dispatch):
            if inputs["code"] == "stale()":
                refused = result("未派发", read=False, success=False)
                refused.data["script_dispatched"] = False
                return refused
            assert before_dispatch()
            sent.append(inputs["code"])
            return result("核对通过")

        monkeypatch.setattr(ComputerUseToolkit, "call", call)
        async with asyncio.timeout(8):
            await stream.receive({"action": "start", "id": "test", "kind": "text", "text": "核对清单", "execute": True})
            for key in ("stale", "read"):
                await peer.requests.get()
                peer.complete(("computer_use", key, {"code": f"{key}()"}))
            await peer.requests.get()
            peer.complete(("finish_task", "done", {"status": "completed", "message": "完成", "evidence": "核对通过"}))
            await stream.job
        assert peer.outputs()["stale"]["dispatched"] is False
        assert sent == ["read()"] and events[-1]["calls"] == 1
        assert events[-1]["outcome"] == "completed"

    asyncio.run(run())
