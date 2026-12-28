# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Window-bound SDK for the two WebKit fixtures, shared by Python MCP and the ordinary Agent."""

import time
from pathlib import Path
from unittest.mock import patch

from computer_use.identity import FrozenRecord
from computer_use.native import connection
from computer_use.session.results import display_read_results, displayed_read
from computer_use.session.window_catalogue import native_window_identity
from lab import APP_NAME


class _LabApp:
    """Expose only methods accepting an explicit window. Elements retain their SDK binding."""

    def __init__(self, app, ref):
        self._app = app
        self._ref = ref

    def __getattr__(self, name):
        if name not in {"read", "element", "click", "scroll", "drag", "point", "type_text", "paste", "press_key"}:
            raise AttributeError(name)

        def call(*args, window=None, **kwargs):
            if window is not None and window != self._ref:
                raise PermissionError("Only the original Use Case window is available")
            return getattr(self._app, name)(*args, window=self._ref, **kwargs)

        return call


class LabComputer:
    """Map the verifier's PID and CGWindowNumber to references in this separate SDK session."""

    def __init__(self, computer, identity):
        with display_read_results(lambda *_: None):
            windows = computer.list_windows(app_name=APP_NAME)
        if not identity or windows.stop_reasons or len(windows.windows) != 1:
            raise PermissionError("Expected one identified Use Case window")
        window = windows.windows[0]
        if window.title != APP_NAME or native_window_identity(window) != identity:
            raise PermissionError("The Use Case window changed")
        self._windows = windows
        self._window = window
        self._app = _LabApp(computer.app(window.app_id), window.window_ref)

    @property
    def window(self):
        return self._window.window_ref

    def app(self, selector=None, *, window_title=None):
        by_title = selector is None and window_title == APP_NAME
        if not by_title and (window_title is not None or selector not in (APP_NAME, self._window.app_id)):
            raise PermissionError("Only Use Case is available")
        return self._app

    @displayed_read
    def list_windows(self, *, app_name):
        if app_name != APP_NAME:
            raise PermissionError("Only Use Case is available")
        return self._windows

    @displayed_read
    def list_apps(self):
        return [
            FrozenRecord(
                {
                    "id": self._window.app_id,
                    "display_name": APP_NAME,
                    "is_running": True,
                    "aliases": (),
                    "identifier": "org.openjiuwen.usecase.browser",
                    "visible_window_count": 1,
                    "window_titles": (APP_NAME,),
                }
            )
        ]


def native_receipts(path):
    """Preserve MCP diagnostics. Record only the monotonic time of confirmed native dispatch replies."""
    original = connection.diagnostic

    def observed(event, **kwargs):
        if (
            event.get("kind") == "command_end"
            and event.get("method") == "execute"
            and (event.get("result") or {}).get("dispatch") == "dispatched"
        ):
            stamp = time.monotonic_ns()
            with path.open("a", encoding="utf-8") as output:
                output.write(f"{stamp}\n")
        return original(event, **kwargs)

    return patch.object(connection, "diagnostic", observed)


def bind_worker(computer, identity, output):
    """Called by the trusted MCP preamble on each invocation, including after worker resets."""
    if isinstance(computer, LabComputer):
        return computer
    scoped = LabComputer(computer, identity)
    native_receipts(Path(output)).start()  # Worker lifetime. Do not replace its registered diagnostic callbacks.
    return scoped
