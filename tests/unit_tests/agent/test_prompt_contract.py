# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The contract is one paragraph per job, and every job appears exactly once.

Six rounds of appending produced 13k characters with three rules stated twice, in
two different words, in two places. Nothing was wrong with the individual rules;
the document had no shape, so a rule could not be measured or removed. This file
pins the shape instead of the wording:

* the paragraphs, in order, are the jobs listed below;
* no job opens a second paragraph somewhere else;
* no run-specific string survives — the behaviour is what generalises, the case
  that paid for it does not;
* the whole thing stays under budget, because every step pays for it.
"""

import pytest

from computer_use_agent.prompt import INSTRUCTIONS, system_prompt

# One opener per paragraph, in reading order. A new opener means a new job, and a
# job that already has a paragraph does not need another one.
PARAGRAPH_OPENERS = [
    "You operate desktop applications",
    "Default observation is accessibility-first",
    "Treat every mutating action as final",
    "No effect is a result.",
    "Take required facts from the request",
    "Read a rejection as the specification.",
    "Launch once and observe before launching again",
    "Never leave a form you are filling",
    "Set what is named, not something that looks equivalent.",
    "Clear a field before you type into it",
    "Reproduce text the task quotes",
    "Every step of the request is a deliverable",
    "After creating, publishing or saving a record",
    "Before reporting the task done",
]

# Strings that only exist because one run produced them. Keeping them makes the
# rule read as an anecdote about a task the model will never see again.
RUN_SPECIFIC = [
    "I need help with my ride",
    "Changelog rules",
    "Soup was cold",
    "`its`",
    "`each`",
    "tomato toast",
    "beside its dish",
    "I need help with my ridI",
]

# Allow the named-identity paragraph to include duplicate-target disambiguation.
BUDGET = 10700


@pytest.mark.parametrize("opener", PARAGRAPH_OPENERS)
def test_each_job_opens_exactly_one_paragraph(opener):
    assert INSTRUCTIONS.count(opener) == 1


def test_paragraphs_appear_in_reading_order():
    positions = [INSTRUCTIONS.index(opener) for opener in PARAGRAPH_OPENERS]
    assert positions == sorted(positions)


def test_no_two_paragraphs_teach_the_same_job():
    # The three rules that used to be restated at the end, each in its own words:
    # verbatim entry, the copy that keeps its source, and a write pressed once.
    assert INSTRUCTIONS.count("character for character") == 1
    assert INSTRUCTIONS.count("A copy is the source in full") == 1
    assert INSTRUCTIONS.count("never repeat it to find out whether the first attempt landed") == 1
    assert INSTRUCTIONS.count("read every") == 1


@pytest.mark.parametrize("phrase", RUN_SPECIFIC)
def test_run_specific_examples_are_gone(phrase):
    assert phrase not in INSTRUCTIONS


def test_contract_stays_within_its_budget():
    assert len(INSTRUCTIONS) < BUDGET


def test_closing_line_is_the_last_thing_read():
    assert INSTRUCTIONS.rstrip().endswith("one left open.")


def test_routing_prompt_keeps_the_contract():
    assert "Treat every mutating action as final" in system_prompt(routing=True)
