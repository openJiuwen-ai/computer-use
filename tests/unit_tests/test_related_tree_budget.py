# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Related tree reads keep the enclosing post-write budget."""

from computer_use.interaction.read.views.window_collection import related_component_budget


def test_related_tree_read_keeps_the_enclosing_postwrite_budget():
    related = object()
    assert related_component_budget(related, explicit_read=False, view="tree") is None
    assert related_component_budget(related, explicit_read=False, view="both") == 2000
    assert related_component_budget(related, explicit_read=False, view="image") == 2000
    assert related_component_budget(related, explicit_read=True, view="both") is None
    assert related_component_budget(None, explicit_read=False, view="tree") is None
