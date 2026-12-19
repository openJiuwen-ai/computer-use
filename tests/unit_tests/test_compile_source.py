# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check which SDK references an agent can retain in application source."""

import pytest
from computer_use.compile.source import Definition


@pytest.mark.parametrize(
    ("target", "message"),
    [
        ("self.element(42)", "element IDs"),
        ("self.element([{'id': 42}])", "segments"),
        ("self.read(window=13)", "window at runtime"),
    ],
)
def test_saved_methods_reject_observation_local_references(target, message):
    source = f"from computer_use import App\nclass Editor(App):\n    def find(self):\n        return {target}\n"
    with pytest.raises(ValueError, match=message):
        Definition(source)


def test_saved_methods_accept_named_controls_and_parameterized_option_paths():
    source = (
        "from computer_use import App\nclass Editor(App):\n"
        "    def choose(self, name):\n"
        "        self.element('Start time').click()\n"
        "        return self.element([{'role': 'menuItem', 'name': name}]).click()\n"
    )
    assert Definition(source).catalog()[0]["signature"] == "choose(name)"
