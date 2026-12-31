# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""A site approval can cross documents, never browser tasks or authority boundaries."""

from pathlib import Path

import pytest
from computer_use.browser import BrowserAccess, BrowserSession
from computer_use_browser import access as browser_access

PAGE = "https://shop.example/cart"


@pytest.mark.parametrize("page", [
    "https://shop.example/cart?token=private", "https://shop.example/#token", "http://shop.example/cart",
    "https://user@shop.example/", "file:///tmp/example", "https://shop.example/../write",
    "https://shop.example/\ncart", "https://shop.example\\@evil.example/", "https://shop.example:99999/",
])
def test_approved_pages_have_no_credentials_or_ambiguous_path(page):
    with pytest.raises(ValueError):
        BrowserAccess(pages=(page,))


def test_local_discovery_only_reads_the_approved_product(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(browser_access.sys, "platform", "darwin")
    port = tmp_path / "Library/Application Support/Google/Chrome/DevToolsActivePort"
    port.parent.mkdir(parents=True)
    access = BrowserAccess(pages=(PAGE,))
    with pytest.raises(ValueError, match="debugging_unavailable"):
        access.connection_url()
    port.write_text("12345\n/devtools/browser/example")
    assert access.connection_url() == "ws://127.0.0.1:12345/devtools/browser/example"
    with pytest.raises(ValueError, match="debugging_unavailable"):
        BrowserAccess(browser="msedge", pages=(PAGE,)).connection_url()
    port.write_text("12345\n//evil.example")
    with pytest.raises(ValueError):
        access.connection_url()


def test_grant_rejects_unsupported_modes_and_local_bypass():
    grant = BrowserAccess(pages=(PAGE,))
    for options in ({"backend": "playwright"}, {"chooser_cancel": True}, {"target_id": "other"}, {"headless": True}):
        with pytest.raises(ValueError):
            BrowserSession(access=grant, **{"backend": "cdp", **options})
    with BrowserSession(backend="cdp", access=grant) as task:
        for action in ({"kind": "click"}, {"kind": "snapshot", "mode": "vision"},
                       {"kind": "newPage"}, {"kind": "navigate", "url": PAGE + "/remove"}):
            assert task.perform(action)["status"] == "blocked"
        assert task._adapter is None
        with pytest.raises(ValueError):
            BrowserSession(backend="cdp", access=grant)
        grant.revoke()
        assert task.perform({"kind": "snapshot"})["reason"] == "access_revoked"
    with pytest.raises(ValueError):
        BrowserSession(backend="cdp", access=grant)


def test_expiry_is_absolute(monkeypatch):
    monkeypatch.setattr(browser_access, "monotonic", lambda: 10)
    with BrowserSession(backend="cdp", access=BrowserAccess(pages=(PAGE,), ttl_seconds=1)) as task:
        monkeypatch.setattr(browser_access, "monotonic", lambda: 11)
        assert task.perform({"kind": "tabs"})["reason"] == "access_expired"


@pytest.mark.parametrize("endpoint", [
    "ws://browser.example:8123/devtools/browser/example",
    "ws://127.0.0.1:8123/devtools/page/other",
    "ws://account@localhost:8123/devtools/browser",
    "http://localhost:8123",
])
def test_grant_rejects_remote_or_ambiguous_discovery(endpoint):
    with pytest.raises(ValueError):
        BrowserAccess(pages=(PAGE,), endpoint=endpoint)


def test_default_edge_profile_has_no_chrome_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(browser_access.sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    port = tmp_path / "Microsoft/Edge/User Data/DevToolsActivePort"
    port.parent.mkdir(parents=True)
    port.write_text("8123\n/devtools/browser/edge")
    assert BrowserAccess(browser="msedge", pages=(PAGE,)).connection_url().endswith("/devtools/browser/edge")
    with pytest.raises(ValueError, match="debugging_unavailable"):
        BrowserAccess(pages=(PAGE,)).connection_url()


def test_host_list_cannot_expand_active_consent():
    pages = [PAGE]
    access = BrowserAccess(pages=pages)
    pages.append("https://shop.example/delete")
    with pytest.raises(ValueError, match="page_not_approved"):
        access.allow({"kind": "navigate", "url": pages[-1]})
    assert access.pages == (PAGE,)


def test_site_access_cannot_subscribe_to_private_scene_stream():
    access = BrowserAccess(pages=(PAGE,))
    with BrowserSession(access=access, backend="cdp") as session:
        assert session.subscribe_scene({}, None, False, None) is None
