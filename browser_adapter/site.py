# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Host-approved site interaction. Never authorize a URL supplied by a document or an agent."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from .protocols import Rejected

SITE_ACTIONS = {
    "navigate": ("url",), "snapshot": ("cursor", "targetId"), "tabs": (), "switch": ("targetId",),
    "click": ("target", "targetId", "documentId"), "type": ("target", "text", "targetId", "documentId"),
}


def validate_scope(access):
    if type(access.interactive) is not bool or not isinstance(access.site_domain, str):
        raise ValueError("Invalid site scope.")
    if not access.interactive:
        if access.site_domain:
            raise ValueError("Domain scope requires interactive consent.")
        return
    domain = access.site_domain
    if not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", domain):
        raise ValueError("Expected a host-verified registrable domain.")
    read_grants = (access.search, access.shared_cards, access.link_origins, access.link_paths,
                   access.landing_keys, access.card_template)
    if len(access.pages) != 1 or any(read_grants):
        raise ValueError("Site control cannot be combined with reading or template grants.")
    home, = access.pages
    if home not in ("https://" + domain + "/", "https://www." + domain + "/"):
        raise ValueError("Approve the HTTPS home page, not a search result.")


def site_path(domain, raw):
    """Only release an in-scope HTTPS path. Never expose query parameters or fragments."""
    if not isinstance(raw, str) or not raw.startswith("https://"):
        raise Rejected("page_left_scope")
    if "\\" in raw or not raw.isprintable():
        raise Rejected("page_left_scope")
    try:
        url = urlsplit(raw)
        host = url.hostname
        port = url.port
    except ValueError:
        raise Rejected("page_left_scope") from None
    if not host or url.username is not None or port not in (None, 443):
        raise Rejected("page_left_scope")
    if not host.isascii() or not re.fullmatch(r"[a-z0-9.-]+", host) or ".." in host:
        raise Rejected("page_left_scope")
    if host != domain and not host.endswith("." + domain):
        raise Rejected("page_left_scope")
    return "https://" + host + (url.path or "/")


def approved_action(access, action):
    kind = action["kind"]
    if kind not in SITE_ACTIONS or action.keys() - {"kind", "actionId", *SITE_ACTIONS[kind]}:
        raise Rejected("invalid_action")
    if kind == "navigate":
        access.allow_page(action.get("url"))
    if kind not in {"click", "type"}:
        return
    target = action.get("target")
    if not isinstance(target, dict):
        raise Rejected("invalid_target")
    is_ref = target.get("by") == "ref" and set(target) == {"by", "ref", "snapshotId"}
    is_text = kind == "click" and target.get("by") == "text" and set(target) == {"by", "query"}
    if not is_ref and not is_text:
        raise Rejected("invalid_target")
    if kind == "type":
        text = action.get("text")
        if not isinstance(text, str) or not text.isprintable() or not 1 <= len(text) <= 256:
            raise Rejected("invalid_text")
