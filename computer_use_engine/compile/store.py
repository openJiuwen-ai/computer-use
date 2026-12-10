# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Per-user, per-application Python sources with immutable, atomically selected revisions."""

import json
import logging
import os
import re
import sys
from contextvars import ContextVar
from functools import wraps
from pathlib import Path
from urllib.parse import quote

from computer_use import App

from .source import Definition, checked_source

_LOG = logging.getLogger(__name__)


def check_receiver(app, key):
    # Read the original SDK binding even when a published subclass supplies its own methods.
    # pylint: disable-next=protected-access
    receiver = App._receiver_identifier(app, key)
    if receiver and receiver != key:
        raise ValueError(f"Experience for {key} cannot run on the selected application {receiver}")
    return receiver


def _instrument(cls, card, notify):
    # A public method may call another on the same receiver and revision.
    active_receiver = ContextVar("published_method_receiver", default=None)

    def wrap(method, name):
        @wraps(method)
        def invoke(self, *args, **kwargs):
            if active_receiver.get() is self:
                return method(self, *args, **kwargs)
            call = {"app": card["app"], "revision": card["revision"], "method": name, "status": "running"}
            token = active_receiver.set(self)
            try:
                if notify:
                    notify(call)
                check_receiver(self, card["app"])
                value = method(self, *args, **kwargs)
                call["status"] = "succeeded"
                return value
            except BaseException as failure:
                call["status"] = "failed" if isinstance(failure, Exception) else "interrupted"
                raise
            finally:
                active_receiver.reset(token)
                if notify:
                    notify(call)

        return invoke

    for row in card["methods"]:
        name = row["name"]
        setattr(cls, name, wrap(getattr(cls, name), name))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class ExperienceLibrary:
    """Resolve verified application classes for Computer(app_provider=library)."""

    def __init__(self, root=None, *, platform=None, on_bind=None, on_call=None):
        self.root = Path(
            root or os.environ.get("COMPUTER_USE_EXPERIENCE_DIR") or Path.home() / ".computer-use/experiences"
        )
        self.platform = platform or {"darwin": "macos", "win32": "windows"}.get(sys.platform, sys.platform)
        self.directory = self.root.expanduser() / self.platform
        self._loaded = {}
        self._on_bind, self._on_call = on_bind, on_call

    def app_directory(self, key):
        if not isinstance(key, str) or not key.strip() or key in {".", ".."}:
            raise ValueError("Expected a stable application identifier")
        return self.directory / quote(key, safe=".-_")

    def active(self, key):
        path = self.app_directory(key) / "active.json"
        try:
            return read_json(path)
        except FileNotFoundError:
            return None

    def _cards(self):
        for pointer in sorted(self.directory.glob("*/active.json")):
            try:
                card = read_json(pointer)
                if isinstance(card, dict):
                    yield card
            except (OSError, ValueError) as error:
                _LOG.warning("Cannot read experience pointer %s: %s", pointer, error)

    def matches(self, selector):
        direct = self.active(selector)
        if direct:
            return [direct]
        matches = []
        for info in self._cards():
            try:
                if selector.casefold() in {name.casefold() for name in (info["app"], *info["aliases"])}:
                    matches.append(info)
            except (AttributeError, KeyError, TypeError) as error:
                _LOG.warning("Cannot match experience %s: %s", info.get("app"), error)
        return matches

    def mentioned(self, query):
        """Retrieve only applications actually named in this turn, without starting a worker or importing source."""
        text = query.casefold()
        result = []
        for card in self._cards():
            try:
                for alias in (card["app"], *card["aliases"]):
                    name = alias.casefold()
                    if not name or name not in text:
                        continue
                    if name.isascii() and not re.search(r"(?<![a-z0-9_])" + re.escape(name) + r"(?![a-z0-9_])", text):
                        continue
                    result.append(
                        {
                            "app": card["app"],
                            "methods": [
                                {"signature": row["signature"], "summary": row["summary"].split("\n\n", 1)[0]}
                                for row in card["methods"]
                            ],
                        }
                    )
                    break
            except (AttributeError, TypeError, KeyError) as error:
                _LOG.warning("Cannot read published experience %s: %s", card.get("app"), error)
        return result

    def snapshot(self, key, revision):
        if not isinstance(revision, str) or not re.fullmatch(r"[a-f0-9]{64}", revision):
            raise ValueError("Invalid experience revision")
        return self.app_directory(key) / "versions" / revision

    def load_class(self, card):
        key, revision = card["app"], card["revision"]
        cached = self._loaded.get(key)
        if cached is None or cached[0] != revision:
            source = checked_source(self.snapshot(key, revision) / "experience.py", revision)
            cls = Definition(source).load(source, revision)
            _instrument(cls, card, self._on_call)
            cached = self._loaded[key] = (revision, cls)
        return cached[1]

    def __call__(self, selector):
        """Resolve a published class without opening or selecting a desktop application."""
        try:
            matches = self.matches(selector)
            if len(matches) != 1:
                return None
            info = matches[0]
            key = info["app"]
            if key != selector:
                # A persisted display name alone cannot identify which installed app the SDK selected.
                # Offer its canonical identifier to the caller without attaching code to this handle.
                if self._on_bind is not None:
                    self._on_bind(info)
                return None
            cls = self.load_class(info)
            if self._on_bind is not None:
                self._on_bind(info)
            return cls
        except Exception as error:  # noqa: BLE001 - an unusable user extension must preserve ordinary App operations
            _LOG.warning("Could not bind published experience for %s: %s", selector, error)
            return None
