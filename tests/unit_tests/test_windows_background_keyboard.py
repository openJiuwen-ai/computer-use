# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from dataclasses import replace

import pytest
from computer_use.errors import ComputerUseError
from computer_use.interaction.write.routes.policy import Attempts, choose
from computer_use.native.contracts import Channel, HostPolicy, Intent, Knowledge, Primitive
from regression.compatibility.click_route_fixtures import facts


@pytest.mark.parametrize("kind", ["insert", "replace", "key"])
def test_default_windows_keyboard_requires_addressed_delivery(kind):
    key = Primitive("keys", "key_sequence", Channel.KEYBOARD, Knowledge.YES, Knowledge.YES)
    intent = Intent(kind, {"key": "Home"} if kind == "key" else {"text": "a"})
    window = facts(platform="windows")

    def select(*units):
        return choose(replace(window, primitives=units), intent, HostPolicy(), Attempts())

    directed = replace(key, global_input=Knowledge.NO)
    physical = replace(key, id="physical", global_input=Knowledge.YES)
    assert select(physical, directed).primitive == directed
    for other in (physical, key, replace(directed, readiness=Knowledge.NO, pending=("foreground",),
                                         preparation_options=("foreground",))):
        with pytest.raises(ComputerUseError) as error:
            select(other)
        assert (error.value.code, error.value.effect) == ("input_unavailable", "none")
