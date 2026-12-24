# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Recovery rules drawn from runs that passed, but barely.

Each block below comes from an attempt whose log shows the cost, so the rule is
not a guess about what might go wrong. The assertions pin the behaviour; the run
that paid for it stays in the docstring, not in the prompt.
"""

import pytest

from computer_use_agent.prompt import INSTRUCTIONS


def test_read_a_rejection_as_the_specification():
    """13 attempts sent an illegal key while the error listed the legal ones."""
    assert "Read a rejection as the specification" in INSTRUCTIONS
    for value in ("accepted values, and that list is what to retry with",
                  "a spelling to correct",
                  "dodge it by switching routes"):
        assert value in INSTRUCTIONS


def test_launch_before_diagnosing_not_instead_of_it():
    """Two attempts spent 15 and 27 actions restarting one application."""
    assert "Launch once and observe before launching again" in INSTRUCTIONS
    for value in ("second instance", "desktop icon", "Run dialog"):
        assert value in INSTRUCTIONS


def test_installed_app_opens_by_start_menu_name():
    """A notes task searched the Start menu because list_apps only showed running apps."""
    text = " ".join(INSTRUCTIONS.split())
    assert "list_apps() covers running apps only" in text
    assert "computer.app(name).read()" in text
    assert "Start menu name" in text
    assert "A missing name is not another installed app" in text


def test_windows_hidden_window_uses_reopen():
    """A notes paste called show_window, which this Windows driver does not provide."""
    import sys

    from computer_use_agent import AgentConfig, ComputerUseToolkit

    prompt = ComputerUseToolkit(AgentConfig()).system_prompt
    if sys.platform == "win32":
        assert "app.reopen()" in prompt
        assert "computer.show_window" not in prompt
    else:
        assert "computer.show_window(window=ref)" in prompt


def test_ended_window_and_repeated_tree_reads_use_current_evidence():
    """An updated notes window ended, and product pages were re-read for text already captured."""
    text = " ".join(INSTRUCTIONS.split())
    assert "If the working window ended" in text
    assert "read the replacement" in text
    assert "Search that tree for the needed text before another full-window read" in text


def test_never_leave_a_form_to_find_its_button():
    """A filled note was lost reaching for Publish: 25 actions for one button."""
    assert "Never leave a form you are filling" in INSTRUCTIONS
    for value in ("sidebar navigation", "back button", "holds unsaved input",
                  "only what is actually empty"):
        assert value in INSTRUCTIONS


def test_facts_come_from_the_task_or_the_app_not_its_files():
    """Seven task families searched the app's own storage for accounts."""
    assert "never from the" in INSTRUCTIONS and "stored files" in INSTRUCTIONS
    for value in ("seed data", "localStorage", "leveldb", "sqlite", "crack a password"):
        assert value in INSTRUCTIONS
    assert "never patch those files" in INSTRUCTIONS


def test_a_private_endpoint_is_not_a_route():
    """One run deleted a ticket over the app's own API with a scraped token."""
    for value in ("app's own HTTP API", "bearer token",
                  "driving it with curl", "the state that is scored"):
        assert value in INSTRUCTIONS


def test_named_window_and_write_verification_use_the_evidence_already_available():
    assert "computer.list_windows(app_name=display_name)" in INSTRUCTIONS
    assert "result.observation" in INSTRUCTIONS
    assert "same target" in INSTRUCTIONS
    assert "explicit refresh" in INSTRUCTIONS


def test_navigation_uses_the_returned_page_instead_of_a_fixed_sleep():
    """A search left the earlier submit visible; fixed sleeps and a second submit added retries."""
    text = " ".join(INSTRUCTIONS.split())
    assert "Do not insert a fixed sleep" in text
    assert "read again" in text
    assert "newly named entry" in text
    assert "enough to wait for navigation" not in text


def test_a_write_is_final_and_a_duplicate_is_fixed_on_screen():
    """Repeated submits cost a duplicate payment; a stale record cost a task."""
    for value in ("read the list, detail or control it writes to",
                  "a blind retry duplicates the record",
                  "remove or correct\nit from the app's own screen",
                  "blanking is not removing",
                  "Prefer fixing a wrong record in place"):
        assert value in INSTRUCTIONS


def test_no_effect_is_a_result():
    """A retry on ``Effect: none`` stacked a second write on a dead session."""
    for value in ("effect was none", "requested input was sent",
                  "keep those receipts", "the same user", "surface the task names"):
        assert value in INSTRUCTIONS


def test_uncertain_or_unchanged_observation_does_not_authorize_replay():
    """A delayed or nonvisual write can keep the same frame after dispatch."""
    assert "Unconfirmed input does not prove a stale frame" in INSTRUCTIONS
    assert "Identical observations do not prove that an action had no effect" in INSTRUCTIONS
    assert "unconfirmed means the frame is stale" not in INSTRUCTIONS
    assert "the form refusing it" not in INSTRUCTIONS


def test_composer_retained_text_is_not_proof_of_failed_delivery():
    """Some composers retain a draft after creating the destination record."""
    assert "Text remaining in the editor is not proof of failed delivery" in INSTRUCTIONS
    assert "Retry only after evidence that the intended write did not occur" in INSTRUCTIONS
    assert "if the text is still there,\nselect all, delete it, and enter it again" not in INSTRUCTIONS


@pytest.mark.parametrize("rule", [
    "Read a rejection as the specification.",
    "Launch once and observe before launching again",
    "Never leave a form you are filling",
    "Take required facts from the request",
    "Treat every mutating action as final",
])
def test_rule_opens_the_line_carrying_its_cases(rule):
    # A rule that starts mid-sentence is the shape that gets skimmed; each of
    # these opens the line that carries its cases.
    lines = INSTRUCTIONS.splitlines()
    assert any(line.startswith(rule) for line in lines)


def test_an_unchanged_view_cannot_decide_a_pending_submission():
    """A save can take another 850 ms even when two reads of the region agree."""
    text = " ".join(INSTRUCTIONS.split())
    assert "Two observations that read the same mean the screen did not move" not in text
    assert "is the form refusing it" not in text
    assert "until_text" in text and "new receipt" in text and "still pending" in text
    assert "if the text is still there, select all, delete it" not in text


def test_known_steps_reuse_evidence_and_pending_steps_do_not_replay():
    """The reference client should apply the same delivery contract as the tool."""
    text = " ".join(INSTRUCTIONS.split())
    assert "one script" in text and "app.batch()" not in text
    assert "result.status" in text and "automatically shares" in text
    assert "result.observation" in text and "state_in" in text
    assert "unconfirmed means the frame is stale" not in text
    assert "replace=True" in text
