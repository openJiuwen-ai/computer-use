# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from types import SimpleNamespace

import pytest
from computer_use_native_tools.evaluation.compile_fixtures import close_fixture, prepare_selection

from computer_use_agent.compile import calc


class FixtureDesktop:
    def __init__(self, path, *, matching=True):
        self.path = path
        self.matching = matching
        self.windows = {2: path.name, 5: "Format Cells", 8: "Format Cells"}
        self.actions = []

    def app(self, app_id):
        return self

    def list_windows(self, *, app_name):
        rows = [SimpleNamespace(app_id=1, window_ref=ref, title=title) for ref, title in self.windows.items()]
        return SimpleNamespace(windows=rows)

    def read(self, *, window, full):
        if window == 2:
            uri = self.path.as_uri() if self.matching else self.path.with_name("other.xlsx").as_uri()
            text = f'20 standard window "book", Document: {uri}'
        elif window == 9:
            text = 'Window relation: parent=2\n23 dialog\n24 static text "Save changes?"\n25 button "Don’t Save"'
        else:
            text = f"Window relation: parent={2 if window == 5 else 7}\n22 button Cancel"
        return SimpleNamespace(text=text)

    def element(self, target, *, window, fresh):
        def click():
            label = target[0]["name"]
            self.actions.append((window, label))
            del self.windows[window]
            if label == "Don’t Save":
                del self.windows[2]

        return SimpleNamespace(click=click)

    def close_window(self, window):
        assert 5 not in self.windows
        self.actions.append((window, "close"))
        self.windows[9] = "Save Document"


def test_closes_only_the_generated_workbook_and_its_attached_dialogs(tmp_path):
    run = tmp_path / "fixtures"
    run.mkdir()
    target = run / "compile-ba985f05-pair-2.xlsx"
    desktop = FixtureDesktop(target)
    close_fixture(desktop, target)
    assert desktop.actions == [(5, "Cancel"), (2, "close"), (9, "Don’t Save")]
    assert desktop.windows == {8: "Format Cells"}


def test_wrong_document_url_with_same_window_title_never_discards(tmp_path):
    path = tmp_path / "fixtures" / "compile-a01fb5d5-source.xlsx"
    desktop = FixtureDesktop(path, matching=False)
    with pytest.raises(RuntimeError, match="identity"):
        close_fixture(desktop, path)
    assert not desktop.actions


def test_pending_save_confirmation_can_be_discarded_without_another_close(tmp_path):
    path = tmp_path / "fixtures" / "compile-900df00d-source.xlsx"
    desktop = FixtureDesktop(path)
    del desktop.windows[5]
    desktop.windows[9] = "Save Document"
    close_fixture(desktop, path)
    assert desktop.actions == [(9, "Don’t Save")]


@pytest.mark.parametrize(
    ("box_value", "selected", "expected"),
    [("D7", "", {"D7"}), ("C7", "", set()), ("D7:D8", "", set()), ("D7:D8", "| 32 text field (selected) D8", {"D8"})],
)
def test_calc_active_single_cell_requires_matching_focus_and_name_box(box_value, selected, expected):
    text = (
        f"20 container Name Box > 21 combo box (text-input) {box_value}, Value: {box_value}\n"
        f"31 text field (text-input, reports focus) D7, Value: 1.23 {selected}"
    )
    assert calc.selected_cells(text) == expected


@pytest.mark.parametrize("already_selected", [False, True])
def test_verify_gui_selection_when_calc_ignores_the_xlsx_initial_range(tmp_path, already_selected):
    path = tmp_path / "fixtures" / "compile-900df00d-pair-1.xlsx"

    class Sheet(FixtureDesktop):
        selected = already_selected

        def read(self, *, window, full):
            observation = super().read(window=window, full=full)
            if self.selected and window == 2:
                observation.text += "\n31 text field (selected) E4: 8.1 | 32 text field (selected) E5: 6.8"
            return observation

        def element(self, target, *, window, fresh):
            assert target == [{"role": "comboBox", "identifier": "pos_window"}] and window == 2 and fresh
            return SimpleNamespace(type_text=lambda value, replace: self.actions.append((window, value, replace)))

        def press_key(self, key, *, window):
            self.actions.append((window, key))
            self.selected = True

    desktop = Sheet(path)
    receipt = prepare_selection(desktop, path, ["E4", "E5"], "E4:E5")
    assert receipt["observed"] == ["E4", "E5"]
    assert receipt["used_name_box"] is not already_selected
    assert desktop.actions == ([] if already_selected else [(2, "E4:E5", True), (2, "Return")])
