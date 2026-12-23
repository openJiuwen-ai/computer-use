# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Desktop fixture tests use a simulated window catalogue. No desktop access."""

import json
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest
from manual.live import desktop_cases as cases

FORM = """3 主题: 4 文本栏 (text-input) 请输入会议主题, Value: Jiuwen CUA 功能验证
6 开始: 7 步进器 开始日期, Value: "", Document text: 2026/12/23 | 10 菜单按钮 时间编辑框, Description: 15:00, Actions: ...
11 时长: 12 文本栏 (disabled) Value: 30分钟 | 13 button 选择会议时长
19 时区: 20 菜单按钮 选择时区, Description: (GMT+08:00) 中国标准时间 - 北京, Actions: ...
21 重复: 22 菜单按钮 会议重复类型选择, Description: 不重复, Actions: ...
26 日历: 27 [ ] 复选框 添加到日历
28 邀请: 29 text 成员
    30 文本栏 (text-input) 请输入成员名称, Value: "" | 31 button 从企业通讯录添加
68 button 预定, Visual label: 32"""


class Desktop:
    def __init__(self):
        self.windows = {}
        self.closed = []

    def list_windows(self, *, app_name):
        windows = [SimpleNamespace(title=row[0], window_ref=ref, app_id=1) for ref, row in self.windows.items()]
        return SimpleNamespace(windows=windows, stop_reasons=())

    def app(self, app_id):
        assert app_id == 1
        return self

    def read(self, *, window, view, full):
        assert full and view == "tree"
        return SimpleNamespace(text=self.windows[window][1])

    def close_window(self, ref):
        del self.windows[ref]
        self.closed.append(ref)


@pytest.fixture
def desktop(monkeypatch):
    monkeypatch.setenv("CUA_MEETING_DATE", "2026-12-23")
    monkeypatch.setattr(cases, "_open", lambda *args: None)
    desktop = Desktop()
    desktop.windows[1] = ("腾讯会议", "")
    return desktop


def test_preexisting_meeting_draft_never_reused_or_closed(desktop):
    desktop.windows[2] = (None, FORM)
    with pytest.raises(RuntimeError, match="existing"), cases.meeting_case(desktop):
        pytest.fail("A desktop trial cannot take over a preexisting draft.")
    assert desktop.closed == []


def test_verify_only_new_draft_and_leave_unrelated_window_alone(desktop):
    with cases.meeting_case(desktop) as (task, verify):
        assert "不提交" in task and "2026/12/23" in task
        assert not verify()
        desktop.windows[2] = (None, FORM)
        desktop.windows[3] = ("其他", "无关内容")
        assert verify()
        for before, after in [
            ("15:00", "15:30"),
            ("30分钟", "130分钟"),
            ("2026/12/23", "2026/12/24"),
            ("功能验证", "功能验证2"),
            ("[ ]", "[x]"),
            ("成员\n", "成员\n邀请人\n"),
            ("不重复", "每天"),
            ("GMT+08", "GMT+09"),
            ("预定,", "已预定,"),
        ]:
            desktop.windows[2] = (None, FORM.replace(before, after))
            assert not verify()
        desktop.windows[2] = (None, FORM)
    assert desktop.closed == [2]


@pytest.mark.parametrize("subject", ["私人日程", "Jiuwen CUA 功能验证, 个人日程"])
def test_unrecognized_meeting_draft_is_never_discarded(desktop, subject):
    with pytest.raises(RuntimeError, match="ownership"), cases.meeting_case(desktop) as (_, verify):
        desktop.windows[2] = (None, FORM.replace("Jiuwen CUA 功能验证", subject))
        assert not verify()
    assert desktop.closed == []


def test_file_case_waits_for_document_identity(desktop, tmp_path, monkeypatch):
    source = tmp_path / "original.xlsx"
    source.write_bytes(b"source")

    def launch(bundle, document):
        desktop.windows[8] = (document.stem, "")

    def ready(_):
        doc = tmp_path / "CUA-Inventory.xlsx"
        desktop.windows[8] = (doc.stem, f"0 standard window, Document: {doc.as_uri()}")

    monkeypatch.setattr(cases, "_open", launch)
    monkeypatch.setattr(cases.time, "sleep", ready)
    monkeypatch.setattr(cases, "_fixture", lambda case, path: (source, "Edit this file", lambda: True))
    with cases.file_case(desktop, "excel", tmp_path) as (_, verify):
        assert verify()
    assert desktop.closed == [8]


def test_file_case_uses_only_new_test_copy(desktop, tmp_path, monkeypatch):
    source = tmp_path / "original.ini"
    source.write_text("original", encoding="utf-8")

    def launch(bundle, document):
        assert document.read_bytes() == source.read_bytes() and document != source
        desktop.windows[9] = (document.name, f"0 standard window, Document: {document.as_uri()}, Actions: ...")

    monkeypatch.setattr(cases, "_open", launch)
    monkeypatch.setattr(
        cases, "_fixture", lambda case, path: (source, "Edit this file", lambda: path.read_text() == "ok")
    )
    with cases.file_case(desktop, "textedit", tmp_path) as (task, verify):
        assert "original" not in task
        assert not verify()
        (tmp_path / "CUA-Config.ini").write_text("ok", encoding="utf-8")
        assert verify()
    assert desktop.closed == [9]
    assert source.read_text() == "original"
    with pytest.raises(FileExistsError), cases.file_case(desktop, "textedit", tmp_path):
        pytest.fail("A scored copy must never be overwritten.")


def test_file_case_never_closes_replaced_document(desktop, tmp_path, monkeypatch):
    source = tmp_path / "original.ini"
    source.write_bytes(b"original")

    def launch(bundle, document):
        desktop.windows[9] = (document.name, f"0 standard window, Document: {document.as_uri()}")

    monkeypatch.setattr(cases, "_open", launch)
    monkeypatch.setattr(cases, "_fixture", lambda case, path: (source, "Edit this file", lambda: False))
    with pytest.raises(RuntimeError, match="ownership"), cases.file_case(desktop, "textedit", tmp_path):
        desktop.windows[9] = ("CUA-Config.ini", "0 standard window, Document: file:///unknown/CUA-Config.ini")
    assert desktop.closed == []


def test_open_waits_for_transient_duplicate_document_to_resolve(desktop, tmp_path, monkeypatch):
    source = tmp_path / "seed.ini"
    source.write_text("test")

    def launch(bundle, document):
        desktop.windows[3] = (document.name, "0 standard window")
        desktop.windows[4] = (document.name, f"0 standard window, Document: {document.as_uri()}")

    monkeypatch.setattr(cases, "_open", launch)
    monkeypatch.setattr(cases, "_fixture", lambda case, path: (source, "edit", lambda: True))
    monkeypatch.setattr(cases.time, "sleep", lambda _: desktop.windows.pop(3))
    with cases.file_case(desktop, "textedit", tmp_path) as (_, verify):
        assert verify()
    assert desktop.closed == [4]


@pytest.mark.parametrize(
    ("case", "tree", "answer"),
    [
        (
            "cars",
            "匹配 29 辆\n日本 · 4 缸 · 1980 年起 · 30+ MPG · 马力最高\n车辆详情 · Datsun 200SX\n100 马力 · 2615 磅",
            "Datsun 200SX 100 马力",
        ),
        ("studio", "露天影展 · 午夜蓝 · 居中 · 粗体 · 星芒\n退出预览", "湖畔光影"),
    ],
    ids=["cars", "studio"],
)
def test_pair_runner_records_independent_checks_without_action_log(desktop, monkeypatch, tmp_path, case, tree, answer):
    import computer_use
    from manual.live import run_pairs

    monkeypatch.syspath_prepend(str(Path(run_pairs.__file__).parent))
    import lab

    async def trial(args, query, directory):
        desktop.windows[2] = (lab.APP_NAME, tree)
        return {"case": args.case, "arm": args.arm, "pair": args.pair, "ok": False}, answer

    monkeypatch.setattr(run_pairs, "_require_checkout", lambda: None)
    monkeypatch.setattr(run_pairs, "trial", trial)
    monkeypatch.setattr(lab, "browser", lambda case: nullcontext())
    monkeypatch.setattr(computer_use, "Computer", lambda **kwargs: nullcontext(desktop))
    desktop.windows[2] = (lab.APP_NAME, "")
    row = run_pairs.run(SimpleNamespace(case=case, pair=1, arm="unified", results=tmp_path))
    assert "verification_error" not in row, row
    assert row["ok"] and row["verified"], row
    directory = tmp_path / f"{case}-1-unified"
    assert json.loads((directory / "checks.json").read_text()) == {"state": True, "answer": True}
    assert json.loads((directory / "result.json").read_text()) == row
    assert json.loads((tmp_path / "results.jsonl").read_text()) == row


def test_lab_verifier_cannot_switch_to_different_window_with_same_title(desktop, monkeypatch):
    desktop.windows.clear()
    monkeypatch.setattr(cases, "_wait", lambda check, reason: check())
    desktop.windows[4] = ("Use Case", "old")
    win = cases.lab_target(desktop)
    assert win is not None
    desktop.windows[7] = ("Use Case", "wrong")
    assert cases.lab_tree(desktop, win) == "old"
    del desktop.windows[4]
    with pytest.raises(RuntimeError):
        cases.lab_tree(desktop, win)


def test_file_cleanup_reacquires_only_the_same_document_after_window_replacement(desktop, tmp_path, monkeypatch):
    source = tmp_path / "seed.ini"
    source.write_text("test")

    def launch(bundle, document):
        desktop.windows[4] = (document.name, f"0 standard window, Document: {document.as_uri()}")

    monkeypatch.setattr(cases, "_open", launch)
    monkeypatch.setattr(cases, "_fixture", lambda case, path: (source, "edit", lambda: False))
    with cases.file_case(desktop, "textedit", tmp_path):
        desktop.windows[5] = desktop.windows.pop(4)
        desktop.windows[7] = ("CUA-Config.ini", "0 standard window, Document: file:///other/CUA-Config.ini")
    assert desktop.closed == [5]
    assert 7 in desktop.windows


def test_verify_waits_for_form_catalogue_to_recover(desktop, monkeypatch):
    def refresh(_):
        desktop.windows[2] = (None, FORM)

    monkeypatch.setattr(cases.time, "sleep", refresh)
    with cases.meeting_case(desktop) as (_, verify):
        assert verify()
    assert desktop.closed == [2]
