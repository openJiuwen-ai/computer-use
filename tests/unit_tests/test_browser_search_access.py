# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Read-only search grants preserve query scope and constrain the links returned to the host."""

import pytest
from computer_use.browser import BrowserAccess

SEARCH = "https://shop.example/search?keyword=gift&enc=utf-8"


def test_search_approves_one_exact_query_only():
    with pytest.raises(ValueError):
        BrowserAccess(pages=(SEARCH,))
    grant = BrowserAccess(pages=(SEARCH,), search=True, landing_keys=("site_tag",))
    landing = SEARCH + "&site_tag=opaque"
    assert grant.landing(landing) == SEARCH
    for url in (landing, SEARCH.replace("gift", "other"), SEARCH.replace("shop.", "new.")):
        with pytest.raises(ValueError):
            grant.allow({"kind": "navigate", "url": url})
    for suffix in ("&site_tag=1&site_tag=2", "&keyword=again", "&site_tag=1&action=post", "#alias", "&next=/"):
        with pytest.raises(ValueError):
            grant.landing(SEARCH + suffix)


@pytest.mark.parametrize("query", [
    "ss=Iceland&token=transient", "keyword=%00", "q=a&q=b", "q=b&action=send", "q=%zz", "q=a#anchor"
])
def test_search_rejects_ambiguous_or_private_urls(query):
    with pytest.raises(ValueError):
        BrowserAccess(pages=("https://shop.example/search?" + query,), search=True)


def test_isolated_session_never_discovers_existing_socket():
    grant = BrowserAccess(pages=(SEARCH,), existing=False, search=True)
    with pytest.raises(ValueError, match="isolated_browser_only"):
        grant.connection_url()
    with pytest.raises(ValueError):
        BrowserAccess(pages=(SEARCH,), existing=False, search=True, endpoint="ws://127.0.0.1:8177/devtools/browser/x")


def test_result_origins_are_not_navigation_grants():
    grant = BrowserAccess(pages=(SEARCH,), link_origins=("https://details.example",), search=True)
    with pytest.raises(ValueError):
        grant.allow({"kind": "navigate", "url": "https://details.example/42"})
    with pytest.raises(ValueError):
        BrowserAccess(pages=(SEARCH,), search=True, link_origins=("https://details.example/private",))


def _share(reader, template="https://details.example/{id}.html"):
    return BrowserAccess(
        pages=(SEARCH,), search=True, link_origins=("https://details.example",),
        card_template=template, shared_cards=reader,
    )


@pytest.mark.parametrize("template", [
    "http://details.example/{id}", "https://details.example.fake/{id}", "https://details.example/../{id}",
    "https://details.example/?q={id}", "https://{id}.example/path", "https://details.example/{id}/{id}",
])
def test_card_template_never_extends_scope(template):
    with pytest.raises(ValueError):
        _share(lambda url: None, template)


def test_shared_cards_are_one_read_without_connection_or_navigation():
    from computer_use.browser import BrowserSession
    seen = []

    def share(url):
        seen.append(url)
        return {"url": url, "cards": [{"sku": "147", "title": "Brown bear"}]}

    access = _share(share)
    with pytest.raises(ValueError, match="shared_cards_only"):
        access.connection_url()
    with BrowserSession(access=access, backend="cdp") as session:
        assert session.perform({"kind": "navigate", "url": SEARCH})["reason"] == "shared_cards_only"
        assert not seen
        result = session.perform({"kind": "snapshot"})
        assert result["value"]["links"] == [
            {"url": "https://details.example/147.html", "title": "Brown bear", "source": "card_id"},
        ]
        assert result["attempts"][0]["dispatch"] == "notDispatched"
        assert session.perform({"kind": "snapshot"})["reason"] == "share_consumed"
        assert seen == [SEARCH]


@pytest.mark.parametrize("response,reason", [
    ({"url": SEARCH + "x", "cards": []}, "share_page_mismatch"),
    ({"url": SEARCH, "cards": [{"sku": "../bad", "title": "Bear"}]}, "invalid_cards"),
    ({"url": SEARCH, "cards": [{"sku": "11", "title": "Bear", "raw": "extra"}]}, "invalid_cards"),
    ({"url": SEARCH, "cards": [{"sku": "1", "title": "A"}, {"sku": "1", "title": "B"}]}, "conflicting_cards"),
    ({"url": SEARCH, "cards": []}, "no_shared_cards"),
])
def test_share_provider_must_return_bounded_cards(response, reason):
    from computer_use.browser import BrowserSession

    with BrowserSession(access=_share(lambda _: response), backend="cdp") as session:
        result = session.perform({"kind": "snapshot"})
        assert result["reason"] == reason
        assert "value" not in result
