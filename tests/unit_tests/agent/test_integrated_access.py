# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio

import pytest
from computer_use.browser import BrowserAccess

from computer_use_agent import AgentConfig, ComputerUseToolkit


def site(**params):
    return BrowserAccess(pages=("https://www.example.org/",), interactive=True, site_domain="example.org", **params)


def test_one_task_has_both_tools_without_weakening_read_only_mode():
    async def run():
        config = AgentConfig(browser=True, browser_backend="cdp", browser_with_desktop=True, allow_global_input=False)
        async with ComputerUseToolkit(config, access=site(existing=False)) as toolkit:
            names = {tool.card.name for tool in toolkit.tools}
            assert {"computer_use", "browser_action"} <= names
            assert "browser_action only" not in toolkit.system_prompt
            assert "computer_use" in toolkit.system_prompt
        with pytest.raises(ValueError):
            ComputerUseToolkit(config, access=BrowserAccess(pages=("https://example.org/",)))
    asyncio.run(run())


def test_extension_uses_only_an_explicit_interactive_profile():
    assert site(extension="chrome").extension == "chrome"
    for bad in [{"extension": "unknown"}, {"extension": "chrome", "existing": False},
                {"extension": "chrome", "endpoint": "ws://127.0.0.1:9000/devtools/browser"}]:
        with pytest.raises(ValueError):
            site(**bad)
    with pytest.raises(ValueError):
        BrowserAccess(pages=("https://example.org/",), extension="chrome")


@pytest.mark.parametrize("domain", ["com.cn", "co.uk", "github.io", "www.example.com"])
def test_no_registry_wide_or_ambiguous_permissions(domain):
    with pytest.raises(ValueError, match="registrable"):
        BrowserAccess(pages=(f"https://{domain}/",), site_domain=domain, interactive=True, extension="chrome")


@pytest.mark.parametrize("reason", ["extension_denied", "extension_unavailable", "access_revoked", "session_lost"])
def test_refusal_does_not_grant_a_desktop_retry(reason):
    from unittest.mock import AsyncMock


    async def run():
        config = AgentConfig(browser=True, browser_backend="cdp", browser_with_desktop=True, allow_global_input=False)
        async with ComputerUseToolkit(config, access=site(extension="chrome")) as tools:
            worker = tools.connection._browser_worker
            worker.call = AsyncMock(return_value={
                "status": "blocked", "reason": reason, "attempts": [], "terminal": True,
            })
            await tools.call("browser_action", {"kind": "snapshot"})
            assert not await tools.resume()
            for name, args in (("computer_use", {"code": "print(1)"}), ("browser_action", {"kind": "snapshot"})):
                reply = await tools.call(name, args)
                assert not reply.success and not reply.data["script_dispatched"]
                assert reply.data["receipt"]["reason"] == reason
            worker.call.assert_awaited_once()
    asyncio.run(run())


def test_site_policy_never_switches_to_a_clean_profile_for_a_signed_in_task(monkeypatch):
    from computer_use_browser import extension
    home = "https://www.example.org/"
    monkeypatch.setattr(extension, "connected", lambda channel: False)
    assert not BrowserAccess.for_site(home).existing
    assert BrowserAccess.for_site(home, require_existing=True).existing
    monkeypatch.setattr(extension, "connected", lambda channel: True)
    access = BrowserAccess.for_site(home)
    assert access.existing and access.extension == "chrome" and access.site_domain == "example.org"
    for url in ("https://org/", "https://github.io", "https://foo.example.org/", "https://example.org/q"):
        with pytest.raises(ValueError):
            BrowserAccess.for_site(url)


def test_disconnect_feedback_does_not_invent_a_login_or_permission_failure():
    from computer_use_agent.browser_handoff import _message

    status = _message("session_lost")
    assert "未核实" in status and "不会自动重试" in status
    assert "登录" not in status and "授权" not in status
    assert "拒绝" in _message("extension_denied")
