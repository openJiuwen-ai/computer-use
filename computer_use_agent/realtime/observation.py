# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Select a text budget independently of desktop targeting and verification."""

import json
import re

_CATALOGUE = re.compile(r"^app=(\d+) window=(\d+) (.+) \([^)]+\)$", re.MULTILINE)
_WINDOW = re.compile(r'^Window (\d+)(?:: ".*")?, App: ("(?:[^"\\]|\\.)*").*?computer\.app\((\d+)\)', re.MULTILINE)


class ObservationBudget:
    """A shared frame only covers the matching window in the tool's own ID space."""

    def __init__(self, visual, app, title):
        self._visual = visual
        self._app = app
        self._title = title
        self._binding = None

    def _covered(self, text):
        if not self._visual or not self._app:
            return self._visual
        rows = _CATALOGUE.findall(text)
        if rows:
            matches = {(a, w) for a, w, title in rows if title == repr(self._title)}
            if self._binding is None and len(matches) == 1:
                self._binding = matches.pop()
            return not _WINDOW.search(text)
        # Don't equate the sampler's IDs with those of the tool session. Preserve
        # text for other windows, application composites and unknown scopes.
        windows = _WINDOW.findall(text)
        if not windows or text.startswith("App: ") or "\nApp: " in text:
            return False
        name = json.dumps(self._app, ensure_ascii=False)
        return all((app, window) == self._binding and label == name for window, label, app in windows)

    def limit(self, text, tokens, *, reset=False, failed=False, covered=None):
        if reset:
            self._binding = None
        if covered is None:
            covered = self._covered(text)
        maximum = 3600 if covered else 8000
        if failed or tokens is None:
            return maximum
        # Last request only. Cumulative billing usage doesn't measure context pressure.
        if tokens >= 64000:
            return maximum // 2
        if tokens >= 32000:
            return maximum * 3 // 4
        return maximum
