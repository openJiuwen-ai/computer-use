# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A host-selected remote tab grants access to one HTTP(S) document only."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit

from ...protocols import Rejected


def _origin(url: str, *, explicit=False) -> tuple[str, str, int]:
    if not isinstance(url, str) or not url:
        raise Rejected("invalid_origin")
    if url != url.strip() or "\\" in url:
        raise Rejected("invalid_origin")
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None:
            raise Rejected("invalid_origin")
        has_suffix = parts.path not in ("", "/") or "?" in url or "#" in url
        if explicit and has_suffix:
            raise Rejected("invalid_origin")
        port = parts.port
        default = 443 if parts.scheme == "https" else 80
        return parts.scheme, parts.hostname, default if port is None else port
    except ValueError as exc:
        raise Rejected("invalid_origin") from exc


def check_grant(endpoint, expected_document, expected_origin):
    """Host assertions are paired. Legacy callers bind the document present at attach time."""
    if expected_document is None and expected_origin is None:
        return
    if not endpoint or not isinstance(expected_document, str) or not expected_document.strip():
        raise Rejected("invalid_page_grant")
    _origin(expected_origin, explicit=True)


@dataclass(frozen=True)
class PageGrant:
    target: str
    context: str
    frame: str
    document: str
    origin: tuple[str, str, int]

    @classmethod
    def capture(cls, info, frame, target, expected_document, expected_origin):
        grant = cls(
            target,
            info.get("browserContextId"),
            frame.get("id"),
            expected_document or frame.get("loaderId"),
            _origin(expected_origin or info.get("url"), explicit=expected_origin is not None),
        )
        if not all((grant.context, grant.frame, grant.document)):
            raise Rejected("incomplete_identity")
        grant.verify(info, frame)
        return grant

    def verify(self, info, frame):
        if info.get("targetId") != self.target or info.get("type") != "page" or info.get("subtype"):
            raise Rejected("target_changed")
        if info.get("browserContextId") != self.context:
            raise Rejected("context_changed")
        if frame.get("id") != self.frame or frame.get("loaderId") != self.document:
            raise Rejected("document_changed")
        for url in (info.get("url"), frame.get("url"), frame.get("securityOrigin")):
            if _origin(url) != self.origin:
                raise Rejected("origin_changed")

    def allow(self, action):
        kind = action["kind"]
        if kind == "closePage":
            raise Rejected("no_owned_return_page")
        if kind not in {"snapshot", "locate", "waitFor", "click", "type", "inspectImage"}:
            raise Rejected("tab_scope_restricted")
        if action.get("targetId", self.target) != self.target:
            raise Rejected("target_changed")
        if action.get("documentId", self.document) != self.document:
            raise Rejected("document_changed")
