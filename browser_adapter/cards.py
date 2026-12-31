# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Convert visible numeric product identifiers into candidates under a host-owned URL template."""

import asyncio
import re
from urllib.parse import urlsplit

from .protocols import Rejected


def check_template(access):
    template = access.card_template
    if template is None:
        if access.shared_cards is not None:
            raise ValueError("Sharing requires an explicit card template.")
        return
    if not access.search or not isinstance(template, str) or template.count("{id}") != 1:
        raise ValueError("Expected an approved search and one numeric card placeholder.")
    parts = urlsplit(template)
    origin = "https://" + parts.netloc
    valid_host = template.startswith(origin + "/") and parts.username is None and origin in access.link_origins
    valid_path = re.fullmatch(r"/[a-zA-Z0-9_./-]*\{id\}[a-zA-Z0-9_.-]*", parts.path)
    if not valid_host or template != origin + parts.path or not valid_path:
        raise ValueError("Card template must stay on an approved destination.")
    if any(x in ("", ".", "..") for x in parts.path.split("/")[1:]):
        raise ValueError("Invalid card path segment.")
    if access.link_paths and not parts.path.startswith(access.link_paths):
        raise ValueError("Card path is outside approved prefixes.")
    if access.shared_cards is not None:
        single_site = access.existing and access.endpoint is None and len(access.pages) == 1
        if not callable(access.shared_cards) or not single_site:
            raise ValueError("Sharing accepts one approved page and a host reader without a browser endpoint.")


def card_links(access, cards):
    if not isinstance(cards, list) or len(cards) > 15:
        raise Rejected("invalid_cards")
    links = {}
    for card in cards:
        if not isinstance(card, dict) or set(card) != {"sku", "title"}:
            raise Rejected("invalid_cards")
        sku, title = card["sku"], card["title"]
        if not isinstance(sku, str) or not re.fullmatch("[0-9]{1,20}", sku):
            raise Rejected("invalid_cards")
        if not isinstance(title, str) or not title.strip():
            raise Rejected("invalid_cards")
        if len(title) > 180 or not title.isprintable():
            raise Rejected("invalid_cards")
        url = access.card_template.replace("{id}", sku)
        if url in links and links[url] != title:
            raise Rejected("conflicting_cards")
        links[url] = title
    return [{"url": url, "title": title, "source": "card_id"} for url, title in links.items()]


async def shared_snapshot(access):
    """One host response, no page control or tab discovery. The caller owns cancellation and timeout."""
    access.claim_share()
    url, = access.pages
    # Host providers can raise arbitrary errors. Keep details outside the model result.
    result, = await asyncio.gather(asyncio.to_thread(access.shared_cards, url), return_exceptions=True)
    if isinstance(result, asyncio.CancelledError):
        raise result
    if isinstance(result, Exception):
        raise Rejected("share_unavailable") from result
    access.check()
    if not isinstance(result, dict) or set(result) != {"url", "cards"} or result["url"] != url:
        raise Rejected("share_page_mismatch")
    links = card_links(access, result["cards"])
    if not links:
        raise Rejected("no_shared_cards")
    return {"url": url, "source": "host_shared_cards", "links": links}
