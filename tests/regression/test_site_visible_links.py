# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Verify read-only link evidence on a temporary document, without visiting the destinations."""

import asyncio
import json
import os
from types import SimpleNamespace

import pytest
from computer_use_browser.backends.cdp.driver import DirectDriver
from computer_use_browser.backends.cdp.site_evidence import _visible_links, enrich
from computer_use_browser.chrome import chrome_binary

_PAGE = """
    <h3><a href="https://example.org/landing?private=abc">First result</a></h3>
    <a href="https://example.org/landing?map=yes">Show on map</a>
    <a href="https://example.org/landing?score=yes">See reviews</a>
    <h3><a href="https://example.net/outside">Other site</a></h3>
    <a href="https://example.org/second-result"><h2>Second result</h2></a>
    <a href="https://example.org/first?private=abc#more">First card</a>
    <a href="https://img.example.org/second"><img alt="Second card" width="90" height="20"></a>
    <article><a href="https://example.org/third"></a><h3>Third card</h3></article>
    <article><a href="https://example.org/book"></a><span title="Book title">Book title</span></article>
    <a href="https://example.org/download" download>Download</a>
    <article><a href="https://example.org/x"></a><a href="https://example.org/y"></a><h3>Ambiguous</h3></article>
    <h3>Unrelated</h3><a href="https://example.org/unknown"></a>
    <div hidden><a href="https://example.org/hidden">Hidden</a></div>
    <a href="https://example.org/missing" style="display:none">Missing</a>
    <a href="https://example.org/opacity" style="opacity:0">Transparent</a>
    <a href="https://example.org.evil.test/external">Other origin</a>
    <a href="https://me@example.org/credential">Credentials</a>
    <a href="https://example.org:444/port">Other port</a>
    <a href="http://example.org/insecure">Insecure</a>
    <a href="https://example.org/options?id=1">Choice one</a>
    <a href="https://example.org/options?id=2">Choice two</a>
"""


def test_visible_link_paths_are_same_site_unambiguous_and_bounded():
    rows = [
        {"title": "One", "href": "https://example.org/1?secret=123"},
        {"title": "One", "href": "https://example.org/1#more"},
        {"title": "Other", "href": "https://elsewhere.test/other"},
        {"title": "Two", "href": "https://example.org/detail?id=2"},
        {"title": "Three", "href": "https://example.org/detail?id=3"},
        {"title": "", "href": "https://example.org/no-title"},
    ]
    assert _visible_links("example.org", rows) == [{"title": "One", "path": "https://example.org/1"}]
    rows = [{"title": str(i), "href": f"https://example.org/{i}"} for i in range(80)]
    assert len(_visible_links("example.org", rows)) == 40


def test_visible_links_bind_to_real_card_markup_before_long_ax_text():
    pytest.importorskip("websockets", minversion="15")
    try:
        executable = chrome_binary(os.environ.get("CUA_TEST_CHROMIUM"))
    except FileNotFoundError:
        pytest.skip("Chrome not available")
    asyncio.run(_exercise(executable))


async def _exercise(executable):
    driver = DirectDriver()
    await driver.start(headless=True, executable=executable)
    try:
        tab = driver._tab
        tab.access = SimpleNamespace(site_domain="example.org")
        await tab.session.send("Runtime.evaluate", {
            "expression": f"document.body.innerHTML = {json.dumps(_PAGE)}; void 0",
        })
        snapshot = {"documentId": (await tab.frame())["loaderId"], "text": "x" * 20000}
        await enrich(tab, snapshot)
        assert list(snapshot).index("visibleLinks") < list(snapshot).index("text")
        assert snapshot["headingLinks"] == [
            {"title": "First result", "path": "https://example.org/landing"},
            {"title": "Second result", "path": "https://example.org/second-result"},
        ]
        assert snapshot["visibleLinks"] == [
            {"title": "First card", "path": "https://example.org/first"},
            {"title": "Second card", "path": "https://img.example.org/second"},
            {"title": "Third card", "path": "https://example.org/third"},
            {"title": "Book title", "path": "https://example.org/book"},
        ]
        assert (await tab.frame())["url"] == "about:blank"
    finally:
        await driver.close()
