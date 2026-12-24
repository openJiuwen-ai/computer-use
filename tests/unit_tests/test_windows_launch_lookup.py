# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Windows launch lookup must survive unreadable package manifests."""

import sys

import pytest
from computer_use import Computer, ComputerUseError

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows application launch lookup")


def test_unknown_launch_name_is_a_miss_not_a_manifest_failure():
    """Copilot and OneDrive can omit AppxManifest.xml; that must not hide a miss."""
    with Computer() as computer, pytest.raises(ComputerUseError) as caught:
        computer.app("NoSuchInstalledApp-cua-fixture").read()
    detail = str(caught.value)
    assert "package manifest" not in detail
    assert "Start menu name" in detail
    assert caught.value.code == "element_not_found"


def test_unknown_notes_name_does_not_open_another_notes_app():
    """备忘录 is not a Start menu name; a miss must not launch 便笺 or 记事本."""
    with Computer() as computer, pytest.raises(ComputerUseError) as caught:
        computer.app("备忘录").read()
    assert caught.value.code == "element_not_found"
    assert "Start menu name" in str(caught.value)


def test_localized_system_app_opens_by_english_package_token():
    """The Start menu name can be localized while callers still use Calculator."""
    with Computer() as computer:
        observation = computer.app("Calculator").read()
    text = observation.text or ""
    assert "计算器" in text or "Calculator" in text
