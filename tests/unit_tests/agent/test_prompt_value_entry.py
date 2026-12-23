# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""How a stored value goes wrong while every call reports success.

Seven failures across the 12-06 and 12-07 batches had one shape each, and none of
them was a missing step or a wrong click: a message typed into its own middle, a
copy that dropped the suffix its source already had, a lookup column holding the
looked-up number, a cover chosen by grid slot, a composer that stored a newline,
a diagram authored twice, and a step that added no content skipped outright.
The assertions pin the cure, not the anecdote.
"""

import pytest

from computer_use_agent.prompt import INSTRUCTIONS

CLEAR_BEFORE_TYPING = [
    "Clear a field before you type into it, unless the request says to add to what is",
    "puts the caret where the click landed, not at the",
    "splices the two together",
    "Select all and replace",
    "the field back, before a fresh entry",
    "search box that keeps the last query",
    # An append task (a bio, a copied message plus its suffix) must not be cleared:
    # the rule would otherwise erase the source the request says to extend.
    "When the request does say to append",
    "retype the whole value with the addition at its end",
]

COMPOSER = [
    "send control, never with Return",
    "in a composer Return is a line break",
    "trailing whitespace is stored as content",
    "Text remaining in the editor is not proof of failed delivery",
    "check the destination entry first",
]

VERBATIM_AND_COPY = [
    "Reproduce text the task quotes character for character",
    "fails the same check as a wrong",
    "A copy is the source in full",
    "including a suffix an earlier step added",
]

LOOKUP_AS_FORMULA = [
    "Fill a lookup with the lookup",
    "VLOOKUP, INDEX/MATCH",
    "still leaves a constant where the task wanted a live link",
]

PICTURE_IDENTITY = [
    "A picture is identified by what",
    "crop or zoom",
    "a grid of tiles is not a dropdown",
    "the item's own label is the proof",
    "counts only the items of",
]

STEPS_ARE_DELIVERABLES = [
    "Every step of the request is a deliverable",
    "a filter, a frozen header, a chart",
    "Save what is already correct before styling it",
]

ONE_AUTHORING_ROUTE = [
    "Do not author the same\nartifact twice",
    "choose one route and count the objects",
]

READ_BACK = [
    "a dropdown or a radio choice reports the click on its",
    "own number back and correct it",
    "a reversed pair becomes an entry the task counts",
    "An aggregate is not a record",
]

EVENT_COUNT = [
    "scores the count as well as the final state",
    "intended change and then read",
]

# v24 exposed three ways of accepting an object that is not the one named: a
# lookalike shape from the library instead of the variant property, an editor's
# own echo instead of the stored record, and a submit that takes the click and
# changes nothing. Each rule sits in the paragraph that already owns its job.
NAMED_VARIANT = [
    "is a property of that base object, not a lookalike item",
    "the lookalike draws the same picture and is a different object",
]

STORED_RECORD = [
    "from the record the app lists, not from the editor",
]

UNCONFIRMED_SUBMIT = [
    "If a submit leaves the same screen",
    "A delayed response is not a refusal",
    "do not submit again to test it",
]


@pytest.mark.parametrize(
    "phrase",
    CLEAR_BEFORE_TYPING + COMPOSER + VERBATIM_AND_COPY + LOOKUP_AS_FORMULA
    + PICTURE_IDENTITY + STEPS_ARE_DELIVERABLES + ONE_AUTHORING_ROUTE + READ_BACK
    + EVENT_COUNT + NAMED_VARIANT + STORED_RECORD + UNCONFIRMED_SUBMIT,
)
def test_value_entry_contract_keeps_every_case(phrase):
    assert phrase in INSTRUCTIONS


def test_an_unconfirmed_submit_stays_in_the_form_paragraph():
    form = INSTRUCTIONS.index("Never leave a form you are filling")
    unconfirmed = INSTRUCTIONS.index("If a submit leaves the same screen")
    assert form < unconfirmed < form + 1400


def test_the_stored_record_rule_stays_in_the_read_back_paragraph():
    read_back = INSTRUCTIONS.index("After creating, publishing or saving")
    stored = INSTRUCTIONS.index("from the record the app lists")
    assert read_back < stored < read_back + 500


def test_event_count_rule_stays_with_the_mutating_action_rule():
    # A toggle that ends in the right position after repeated clicks is the same
    # defect as a duplicated record: the stored state is right and the history
    # is not. Both belong to the paragraph that governs mutation.
    mutation = INSTRUCTIONS.index("Treat every mutating action as final")
    counted = INSTRUCTIONS.index("scores the count as well as the final state")
    assert mutation < counted < mutation + 1400


def test_clear_rule_stays_next_to_the_composer_rule():
    clear = INSTRUCTIONS.index("Clear a field before you type into it")
    composer = INSTRUCTIONS.index("send control, never with Return")
    assert clear < composer < clear + 1200


def test_picture_rule_stays_with_the_position_rule():
    position = INSTRUCTIONS.index("the description\nidentifies it")
    picture = INSTRUCTIONS.index("A picture is identified by what")
    assert position < picture < position + 700


def test_copy_rule_stays_with_the_verbatim_rule():
    # A copy that drops its source's own suffix is the same failure as a quoted
    # word traded for a synonym, so one paragraph covers both.
    verbatim = INSTRUCTIONS.index("Reproduce text the task quotes")
    copy = INSTRUCTIONS.index("A copy is the source in full")
    assert verbatim < copy < verbatim + 700
