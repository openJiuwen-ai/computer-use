# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""In-process, single-task consent. Only trusted host code constructs this object."""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event, Lock
from time import monotonic
from urllib.parse import parse_qsl, urlsplit

from .cards import check_template
from .chrome import check_local_endpoint
from .protocols import Rejected
from .site import approved_action, site_path, validate_scope

READ_ACTIONS = ("navigate", "newPage", "switch", "tabs", "snapshot")


def _profile(browser: str) -> Path:
    edge = browser == "msedge"
    if sys.platform == "darwin":
        product = "Microsoft Edge" if edge else "Google/Chrome"
        return Path.home() / "Library/Application Support" / product
    if sys.platform == "win32":
        product = "Microsoft/Edge" if edge else "Google/Chrome"
        root = os.getenv("LOCALAPPDATA")
        if not root or not Path(root).is_absolute():
            raise Rejected("debugging_unavailable")
        return Path(root) / product / "User Data"
    root = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(root) / ("microsoft-edge" if edge else "google-chrome")


def _discover(browser: str) -> str:
    # Read only the selected product's port advertisement. Never scan ports or
    # enumerate profiles, cookies, browser history or open tabs.
    try:
        with (_profile(browser) / "DevToolsActivePort").open(encoding="ascii") as source:
            port, path = source.read(512).splitlines()
        if not port.isdecimal() or not 0 < int(port) <= 65535:
            raise ValueError("Invalid debugging advertisement.")
        if not re.fullmatch(r"/devtools/browser(?:/[a-zA-Z0-9-]+)?", path):
            raise ValueError("Invalid debugging advertisement.")
    except (OSError, ValueError) as error:
        raise Rejected("debugging_unavailable") from error
    return f"ws://127.0.0.1:{port}{path}"


def _search_page(url: str) -> str:
    """Validate an exact host-provided public search URL. Never allow arbitrary parameters."""
    if not isinstance(url, str) or len(url) > 2048:
        raise Rejected("invalid_access_page")
    path, delim, query = url.partition("?")
    base = _page(path)
    if not delim:
        return base
    if not re.fullmatch(r"(?:[A-Za-z0-9_.~+&=-]|%[A-Fa-f0-9]{2})+", query):
        raise Rejected("invalid_search_query")
    pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True, max_num_fields=16, errors="strict")
    keys = {key for key, _ in pairs}
    permitted = {"q", "keyword", "enc", "ss", "checkin", "checkout", "group_adults", "group_children", "no_rooms"}
    if not keys <= permitted or len(keys) != len(pairs) or len(keys & {"q", "keyword", "ss"}) != 1:
        raise Rejected("invalid_search_query")
    if any(not value.strip() or not value.isprintable() or len(value) > 256 for _, value in pairs):
        raise Rejected("invalid_search_query")
    return base + "?" + query


def _page(url: str) -> str:
    # Exact public navigation destinations, not a domain suffix match. There
    # are no signed links or credentials in the model-visible permission list.
    if not isinstance(url, str) or not url.isascii() or any(ord(c) <= 32 or ord(c) == 127 for c in url):
        raise Rejected("invalid_access_page")
    parts = urlsplit(url)
    local = parts.hostname in ("localhost", "127.0.0.1", "::1")
    if parts.scheme != "https" and not (parts.scheme == "http" and local):
        raise Rejected("invalid_access_page")
    invalid_host = not parts.hostname or parts.username is not None or parts.port == 0
    if invalid_host or any(c in url for c in "\\?#%"):
        raise Rejected("invalid_access_page")
    if any(segment in (".", "..") for segment in parts.path.split("/")):
        raise Rejected("invalid_access_page")
    return url if parts.path else url + "/"


@dataclass(frozen=True, kw_only=True, eq=False, repr=False)
class BrowserAccess:
    """Grant a single task either fixed read pages or interactive access to one approved site.

    The host verifies the registrable domain and confirms the profile and site with the user.
    Interactive mode permits visible form controls, not just observation. A site can run its own
    event handlers. This is not a network filter or a guarantee against site side effects.
    """

    pages: tuple[str, ...]
    browser: str = "chrome"
    ttl_seconds: int = 300
    endpoint: str | None = None
    existing: bool = True
    search: bool = False
    link_origins: tuple[str, ...] = ()
    link_paths: tuple[str, ...] = ()
    landing_keys: tuple[str, ...] = ()
    card_template: str | None = None
    shared_cards: Callable[[str], dict] | None = None
    interactive: bool = False
    site_domain: str = ""
    extension: str | None = None
    _share_claimed: Lock = field(default_factory=Lock, init=False)
    _deadline: float = field(init=False)
    _claimed: Lock = field(default_factory=Lock, init=False)
    _revoked: Event = field(default_factory=Event, init=False)

    def __post_init__(self):
        if self.browser not in ("chrome", "msedge") or type(self.ttl_seconds) is not int or self.ttl_seconds <= 0:
            raise ValueError("Expected chrome or msedge and a positive lifetime in seconds.")
        if not isinstance(self.pages, (tuple, list)) or not self.pages:
            raise ValueError("Expected approved pages.")
        invalid_mode = type(self.existing) is not bool or type(self.search) is not bool
        if invalid_mode or not self.existing and self.endpoint:
            raise ValueError("Choose an approved existing connection or an isolated browser.")
        validate = _search_page if self.search else _page
        object.__setattr__(self, "pages", tuple(dict.fromkeys(validate(page) for page in self.pages)))
        if not isinstance(self.link_origins, (list, tuple)) or not isinstance(self.link_paths, (list, tuple)):
            raise TypeError("Expected a finite list of link destinations.")
        if any(urlsplit(_page(origin)).path != "/" for origin in self.link_origins):
            raise ValueError("Expected an origin without a path.")
        if any(not re.fullmatch(r"/[A-Za-z0-9_/-]*", path) for path in self.link_paths):
            raise ValueError("Expected path prefixes.")
        object.__setattr__(self, "link_origins", tuple(x.rstrip("/") for x in self.link_origins))
        object.__setattr__(self, "link_paths", tuple(self.link_paths))
        object.__setattr__(self, "_deadline", monotonic() + self.ttl_seconds)
        if not isinstance(self.landing_keys, (list, tuple)) or any(
            not re.fullmatch(r"[A-Za-z0-9_]+", key) for key in self.landing_keys
        ):
            raise ValueError("Expected optional landing metadata keys.")
        object.__setattr__(self, "landing_keys", tuple(self.landing_keys))
        check_template(self)
        validate_scope(self)
        if self.extension is not None:
            channels = ("chrome", "testing") if self.browser == "chrome" else ("msedge",)
            compatible = self.interactive and self.existing and self.endpoint is None
            if self.extension not in channels or not compatible:
                raise ValueError(
                    "An extension requires a matching interactive browser grant without a DevTools endpoint."
                )
            # Use the packaged suffix list, including private registries. No DNS or remote lookup.
            from tld import get_tld
            suffix = get_tld(self.pages[0], as_object=True, fail_silently=True)
            if not suffix or suffix.tld == suffix.fld or suffix.fld != self.site_domain:
                raise ValueError("The extension requires a registrable site.")
        if self.endpoint is not None:
            check_local_endpoint(self.endpoint)
            parsed = urlsplit(self.endpoint)
            if parsed.scheme != "ws" or not re.fullmatch(r"/devtools/browser(?:/[a-zA-Z0-9-]+)?", parsed.path):
                raise ValueError("Expected a local browser WebSocket.")

    @classmethod
    def for_site(cls, home: str, *, require_existing: bool = False, ttl_seconds: int = 300,
                 channel: str = "chrome") -> BrowserAccess:
        """For trusted hosts after task approval. Prefer an installed extension, never replay after denial."""
        from tld import get_tld

        from .extension import connected

        if type(require_existing) is not bool or channel not in ("chrome", "msedge", "testing"):
            raise ValueError("Invalid browser policy.")
        if not isinstance(home, str) or not re.fullmatch(r"https://[a-z0-9.-]{1,253}/?", home):
            raise ValueError("Expected a site homepage.")
        suffix = get_tld(home, as_object=True, fail_silently=True)
        if not suffix or suffix.tld == suffix.fld:
            raise ValueError("Expected a registrable site.")
        available = connected(channel)
        return cls(pages=(home,), site_domain=suffix.fld, interactive=True,
                   existing=require_existing or available, ttl_seconds=ttl_seconds,
                   browser="msedge" if channel == "msedge" else "chrome",
                   extension=channel if available else None)

    def connection_url(self) -> str:
        self.check()
        if self.shared_cards is not None:
            raise Rejected("shared_cards_only")
        if not self.existing:
            raise Rejected("isolated_browser_only")
        if self.extension:
            raise Rejected("extension_required")
        return self.endpoint or _discover(self.browser)

    def claim(self):
        self.check()
        if not self._claimed.acquire(blocking=False):
            raise Rejected("access_consumed")

    def claim_share(self):
        self.check()
        if not self._share_claimed.acquire(blocking=False):
            raise Rejected("share_consumed")

    @property
    def deadline(self) -> float:
        return self._deadline

    def revoke(self):
        """Prevent subsequent actions and delivery of observations still in flight."""
        self._revoked.set()

    def check(self):
        if self._revoked.is_set():
            raise Rejected("access_revoked")
        if monotonic() >= self._deadline:
            raise Rejected("access_expired")

    def allow_page(self, url: str):
        self.check()
        try:
            allowed = (_search_page(url) if self.search else _page(url)) in self.pages
        except ValueError as error:
            raise Rejected("invalid_access_page") from error
        if not allowed:
            raise Rejected("page_not_approved")

    def landing(self, url: str) -> str:
        """Keep all approved parameters fixed. Only a site may append host-listed metadata."""
        self.check()
        if self.interactive:
            return site_path(self.site_domain, url)
        accepts_metadata = self.search and self.landing_keys
        if accepts_metadata and isinstance(url, str) and len(url) <= 4096:
            for approved in self.pages:
                if "?" not in approved or not url.startswith(approved + "&"):
                    continue
                suffix = url[len(approved) + 1:]
                if not re.fullmatch(r"[A-Za-z0-9.=_~&+%/-]+", suffix):
                    break
                keys = [field.partition("=")[0] for field in suffix.split("&")]
                original = {key for key, _ in parse_qsl(urlsplit(approved).query)}
                if (len(keys) == len(set(keys)) and set(keys) <= set(self.landing_keys)
                        and original.isdisjoint(keys)):
                    return approved
        self.allow_page(url)
        return url

    def allow(self, action: dict):
        self.check()
        if self.interactive:
            return approved_action(self, action)
        kind = action["kind"]
        if self.shared_cards is not None and (kind != "snapshot" or action.keys() - {"kind", "actionId"}):
            raise Rejected("shared_cards_only")
        fields = {"kind", "targetId", "documentId", "actionId", "cursor", "url"}
        if kind not in READ_ACTIONS or action.keys() - fields:
            raise Rejected("read_only_access")
        if kind in ("navigate", "newPage"):
            self.allow_page(action.get("url"))
        elif "url" in action:
            raise Rejected("invalid_action")
