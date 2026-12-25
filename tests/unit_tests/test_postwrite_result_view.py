# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Windows post-write reads use the tree unless the click had no element."""

from types import SimpleNamespace

from computer_use.interaction.write.request.observation import result_view
from computer_use.native.contracts import Intent


def test_windows_element_and_keyboard_writes_observe_the_tree():
    target = SimpleNamespace(node="field-1")
    assert result_view("windows", Intent("key", {"key": "Return"}), target=target) == "tree"
    assert result_view("windows", Intent("click", {"button": "left", "count": 1}), target=target) == "tree"
    assert result_view("windows", Intent("insert", {"text": "async cua test"}), target=target) == "tree"


def test_windows_pointer_click_keeps_the_image_observation():
    target = SimpleNamespace(node=None)
    assert result_view("windows", Intent("click", {"button": "left", "count": 1}), target=target) == "image"
