# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Opt-in checks using the disposable OS-Omni editors, independent of task scoring.

Open Benchmark Tasks in Reminders, the event edit form with Birch Room in
Calendar, and a transaction notes editor with its keyboard up in Flow.
The fixtures are modified, so use a separate simulator for this test.

For CUA_IOS_FLOW_FORM_UDID, open an unsaved expense with an empty title,
the title keyboard and its suggestions visible, and no notes.
For CUA_IOS_PICKER_UDID, expand the start time of a 5 PM Calendar event
on a US English phone with the numeric keyboard closed.
For CUA_IOS_REMINDERS_UDID, leave a short seeded Benchmark Tasks list
selected and terminate Reminders before connecting. The test adds two
temporary reminders and deletes only those two.
"""

import os
from uuid import uuid4

import computer_use_ios as ios
import pytest

UDID = os.environ.get("CUA_IOS_EDITORS_UDID")


@pytest.fixture(name="phone", scope="module")
def phone_fixture():
    if not UDID:
        pytest.skip("requires the three seeded test editors on a disposable simulator")
    with ios.connect(UDID) as device:
        yield device


def test_inline_title_replace(phone):
    app = phone.app("com.apple.reminders")
    title = app.element([{"role": "textField", "name": "Plan team lunch"}])
    title.type_text("Plan lunch together", replace=True)
    tree = app.read().text
    assert "Plan lunch together" in tree and "Old lunch draft" in tree
    app.element([{"role": "textField", "name": "Plan lunch together"}]).type_text("Plan team lunch", replace=True)


def test_location_cell_opens_the_location_editor(phone):
    app = phone.app("com.apple.mobilecal")
    cell = app.element([{"role": "cell", "identifier": "location-video-call-field"}])
    cell.click()
    location = app.element([{"role": "textField", "identifier": "location-field"}])
    assert location.read_text().text == "Birch Room"
    app.element([{"role": "button", "name": "Cancel"}]).click()


@pytest.mark.skipif(not os.environ.get("CUA_IOS_PICKER_UDID"), reason="requires an expanded Calendar time picker")
def test_inline_picker_tap_opens_number_pad_without_changing_time():
    with ios.connect(os.environ["CUA_IOS_PICKER_UDID"]) as device:
        app = device.app("com.apple.mobilecal")
        before = app.read().text
        assert "keyboard " not in before
        app.element([{"role": "pickerWheel", "name": "5 o’clock"}]).click()
        after = app.read().text
        assert "keyboard " in after and "key '1'" in after
        assert "Starts, 5:00" in after and "5 o’clock" in after and "00 minutes" in after


def test_rich_editor_without_a_focused_accessibility_element(phone):
    app = phone.app("mn.flow.flow")
    text = "Chef's notes"
    before = app.read().text.count(text)
    app.type_text(text)
    assert app.read().text.count(text) == before + 1


@pytest.mark.skipif(not os.environ.get("CUA_IOS_FLOW_FORM_UDID"), reason="requires a new Flow expense form")
def test_dismissing_suggestions_keeps_the_notes_button_in_screen_coordinates():
    with ios.connect(os.environ["CUA_IOS_FLOW_FORM_UDID"]) as device:
        app = device.app("mn.flow.flow")

        def notes_frame():
            line = next(row for row in app.read(full=True).text.splitlines() if "button 'Add notes'" in row)
            return line.split("Add notes' ")[1]

        before = notes_frame()
        notes = app.element([{"role": "button", "name": "Add notes"}])
        app.element([{"role": "textField", "name": "Untitled transaction"}]).type_text("No matching suggestions")
        after = notes_frame()
        scoped = notes.read().text
        notes.click()
        # A tap at the broken AX position can dismiss the keyboard without
        # opening the editor, despite XCTest reporting a successful tap.
        editor = "Details about the transaction..."
        assert (after, editor in app.read().text) == (before, True)
        assert before in scoped
        app.element([{"role": "staticText", "name": editor}]).click()
        app.type_text("Chef's notes")
        assert app.read().text.count("Chef's notes") == 1


@pytest.mark.skipif(not os.environ.get("CUA_IOS_CONTACTS_UDID"), reason="requires newly provisioned Contacts")
def test_first_add_contact_and_company_focus():
    # Reattach to an already running application. XCTest handles its idle
    # notifications differently from an app launched by this WDA session.
    udid = os.environ["CUA_IOS_CONTACTS_UDID"]
    with ios.connect(udid) as device:
        device.app("com.apple.MobileAddressBook").read()
    with ios.connect(udid) as device:
        contacts = device.app("com.apple.MobileAddressBook")
        result = contacts.element([{"role": "button", "name": "Add"}]).click()
        assert result.status == "dispatched"
        assert result.observation_status == "available"
        assert "Company" in result.observation.text
        fields = [
            contacts.element([{"role": "textField", "name": name}]) for name in ("First name", "Last name", "Company")
        ]
        values = ["Form", "Test", "Test Company"]
        for field, value in zip(fields, values):
            field.type_text(value)
        assert [field.read_text().text for field in fields] == values


@pytest.mark.skipif(not os.getenv("CUA_IOS_REMINDERS_UDID"), reason="requires a closed Reminders test fixture")
def test_dismissal_delivers_the_updated_list_on_first_readback():
    with ios.connect(os.environ["CUA_IOS_REMINDERS_UDID"]) as device:
        app = device.app("com.apple.reminders")
        first = app.read().text
        assert "launchApp" in first
        assert "navigationBar 'Benchmark Tasks'" in first

        def button(title):
            return app.element([{"role": "button", "name": title}])

        # Pre-existing rows must remain intact. Select only the rows this test created.
        existing = [s.split(" cell '")[1] for s in first.splitlines() if " cell '" in s]
        assert existing
        label = "Test " + uuid4().hex[:8]
        added = [f"{label} {i}" for i in range(2)]
        button("New Reminder").click()
        app.type_text(added[0])
        device.press_key("Return")
        app.type_text(added[1])
        button("Done").click()
        button("More").click()
        button("Select Reminders").click()
        for name in added:
            selection = app.element([{"role": "cell", "name": name + ", Incomplete"}]).click().observation
        selected = [s for s in selection.text.splitlines() if "cell selected" in s]
        assert len(selected) == len(added) and all(any(name in s for s in selected) for name in added)
        button("Delete").click()
        receipt = button("Delete 2 Reminders").click()
        assert receipt.status == "dispatched"
        assert all(s in receipt.observation.text for s in existing)
        assert label not in receipt.observation.text and "Delete 2 Reminders" not in receipt.observation.text
