# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from types import SimpleNamespace

import pytest
from computer_use.client.execution import _bound_call
from computer_use.errors import ComputerUseError
from computer_use.native.query.directory import select_application


@pytest.mark.parametrize("desktop", ["computer", "agent_computer"])
def test_ambiguous_app_recovery_uses_the_calling_desktop(desktop):
    # Keep the user-provided selector verbatim, even if it looks like SDK code.
    selector = "computer.list_windows()"
    apps = [
        {"id": key, "identifier": key, "path": "", "displayName": selector, "isRunning": True}
        for key in ("one", "two")
    ]
    handle = SimpleNamespace(_controller=SimpleNamespace(isolated_desktop=desktop == "agent_computer"))
    with pytest.raises(ComputerUseError) as caught, _bound_call(handle, asynchronous=False):
        select_application({"platform": "macos", "applications": apps, "stopReasons": []}, selector)
    assert caught.value.desktop == desktop
    assert f"no unique match: {selector}." in caught.value.detail
    assert f"Use {desktop}.list_windows(app_name=...)" in str(caught.value)
