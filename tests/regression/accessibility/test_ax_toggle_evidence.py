# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An empty provider result is neither a checkmark nor an unchecked box."""

import pytest
from computer_use.interaction.read.presentation.element_details import CapturedElementDetails

from regression.accessibility.test_ax_context_menu_state import control
from regression.accessibility.test_read_target_preservation import delta
from regression.test_migrated_read_projection import ax_field


def item(engine, current, role="AXCheckBox", *, lower=0, upper=0, fields=(), **options):
    return control(
        engine,
        role,
        extra=(
            ax_field("AXValue", current),
            ax_field("AXSelected", False),
            ax_field("AXMinValue", lower),
            ax_field("AXMaxValue", upper),
            *fields,
        ),
        **options,
    )


@pytest.mark.parametrize(("current", "mark"), [(0, "[ ]"), (1, "[x]")])
def test_toggle_unknown_does_not_choose_an_action_until_the_real_mark_arrives(native_read, current, mark):
    cold = item(native_read, "")
    ready = item(native_read, current)
    assert "checked unknown" in cold[1].text and 'Value: ""' in cold[1].text
    assert "[ ]" not in cold[1].text and "[x]" not in cold[1].text
    for text in (ready[1].text, delta(cold, ready)):
        assert mark in text and "checked unknown" not in text
    assert "checked unknown" in delta(ready, cold)
    assert "checked unknown" not in item(native_read, "", "AXTextField")[1].text


@pytest.mark.parametrize("current", [0, 1, 2])
def test_unlisted_zero_bounds_are_not_a_range_for_a_check_box(native_read, current):
    snap, view = item(native_read, current, listed=["AXValue"])
    assert "Minimum:" not in view.text and "Maximum:" not in view.text
    values = snap.capture.node_view("target", ["numeric_value"])["numeric_value"]
    assert values["minimum"] == values["maximum"] == 0
    details = CapturedElementDetails.from_document(view)(int(snap.aliases["target"])).text
    assert "minimum" in details.lower() and "maximum" in details.lower()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"listed": ["AXValue", "AXMinValue"]},
        {"listed": ["AXMaxValue"]},
        {"listed": None},
        {"complete": False},
        {"duplicate": True},
        {"upper": 1},
        {"lower": -1},
        {"fields": [ax_field("AXValueIncrement", 1)]},
        {"role": "AXSlider"},
        {"role": "AXProgressIndicator"},
    ],
)
def test_real_numeric_fields_and_uncertain_catalogues_preserve_both_bounds(native_read, kwargs):
    _, view = item(native_read, 0, **kwargs)
    assert "Minimum:" in view.text and "Maximum:" in view.text
