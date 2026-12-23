# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Opt-in macOS fixtures for the general Agent.

Set OS_OMNI_ROOT to a trusted OS-Omni checkout. Optionally set CUA_MEETING_DATE
to a single future YYYY-MM-DD for the entire run. The runner times only the
Agent invocation inside prepare_case, then calls verify before leaving it.
"""

import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

Trial = tuple[str, Callable[[], bool]]
_FILES = {
    "textedit": ("CUA-Config.ini", "com.apple.TextEdit", "TextEdit", "textedit_config_rewrite.yaml"),
    "excel": ("CUA-Inventory.xlsx", "com.microsoft.Excel", "Microsoft Excel", "libreoffice_calc_add_formulas.yaml"),
}
_MEETING = "腾讯会议"
_SUBJECT = "Jiuwen CUA 功能验证"


def _open(bundle: str, *paths: Path):
    subprocess.run(["/usr/bin/open", "-b", bundle, *paths], check=True, timeout=20)


def _windows(computer, name):
    result = computer.list_windows(app_name=name)
    if result.stop_reasons:
        raise RuntimeError(f"Incomplete window catalogue for {name}")
    return result.windows


def _wait(check, reason):
    until = time.monotonic() + 12
    while time.monotonic() < until:
        result = check()
        if result:
            return result
        time.sleep(0.25)
    raise RuntimeError(reason)


def _read(computer, win):
    return computer.app(win.app_id).read(window=win.window_ref, view="tree", full=True).text


def _visible(computer, name, win):
    return any(w.app_id == win.app_id and w.window_ref == win.window_ref for w in _windows(computer, name))


def lab_target(computer):
    def unique():
        matches = [w for w in _windows(computer, "Use Case") if w.title == "Use Case"]
        return matches[0] if len(matches) == 1 else None

    return _wait(unique, "Cannot identify a unique Use Case window")


def lab_tree(computer, win):
    if not _wait(lambda: _visible(computer, "Use Case", win), "Lost the original Use Case window"):
        raise RuntimeError("Lost the original Use Case window")
    return _read(computer, win)


def _close(computer, name, win):
    computer.app(win.app_id).close_window(win.window_ref)
    _wait(
        lambda: not _visible(computer, name, win),
        f"{name} test window did not close. Inspect the draft before another trial.",
    )


def _fixture(case: str, document: Path):
    """Use the official instructions and evaluator. Never run OS-Omni's destructive setup steps."""
    import yaml

    root = Path(os.environ["OS_OMNI_ROOT"]).resolve(strict=True)
    source = root / "tasks/v1/macos" / _FILES[case][3]
    spec = yaml.safe_load(source.read_text(encoding="utf-8"))
    (upload,) = [item for item in spec["init"]["params"]["steps"] if item["type"] == "upload_file"]
    template = source.parent / upload["local_path"]
    instruction = spec["instruction"].replace(upload["path"], document.name)
    if case == "excel":
        instruction = instruction.replace("LibreOffice Calc", f"Microsoft Excel ({document.name})")
    sys.path.insert(0, str(root))
    try:
        from evaluators.macos.libreoffice_calc_cells import LibreOfficeCalcCellEvaluator
        from evaluators.macos.textedit import TextEditFileEvaluator
    finally:
        sys.path.pop(0)
    evaluator = TextEditFileEvaluator() if case == "textedit" else LibreOfficeCalcCellEvaluator()

    def get_file(path):
        if path != upload["path"] or document.is_symlink():
            raise ValueError("Expected the isolated test copy")
        return document.read_bytes()

    def verify():
        result = evaluator.evaluate(
            {
                "controller": SimpleNamespace(get_file=get_file),
                "task": SimpleNamespace(source_file=str(source)),
                "params": spec["evaluation"]["params"],
            }
        )
        if result.status.value not in {"PASS", "FAIL"}:
            raise RuntimeError(f"OS-Omni evaluator returned {result.status.value}")
        return result.status.value == "PASS"

    return template, instruction, verify


@contextmanager
def file_case(computer, case: str, workdir: Path) -> Iterator[Trial]:
    name, bundle, app, _ = _FILES[case]
    workdir.mkdir(mode=0o700, parents=True, exist_ok=True)
    document = workdir.resolve() / name
    source, instruction, verify = _fixture(case, document)

    def matches():
        return [w for w in _windows(computer, app) if w.title in (name, document.stem)]

    if matches():
        raise RuntimeError(f"An existing window already uses the test document name {name}")
    with document.open("xb") as copy:
        copy.write(source.read_bytes())
    _open(bundle, document)
    uri = re.compile(r"^\d+ [^\n]*?Document: " + re.escape(document.as_uri()) + r"(?=,|\s|$)", re.MULTILINE)

    def owned_window():
        windows = matches()
        if len(windows) == 1 and uri.search(_read(computer, windows[0])):
            return windows[0]
        return None

    win = _wait(owned_window, f"Cannot establish ownership of {name}")
    try:
        yield instruction.strip() + "\nUse only the open test document. Leave it open after saving.", verify
    finally:
        # A save can replace the window. Follow only this trial's file URI,
        # never another document with the same display title.
        for _ in range(3):
            windows = _windows(computer, app)
            original = [w for w in windows if w.window_ref == win.window_ref and w.app_id == win.app_id]
            candidates = original or [w for w in windows if w.title in (name, document.stem)]
            owned = [w for w in candidates if uri.search(_read(computer, w))]
            if len(owned) == 1:
                _close(computer, app, owned[0])
                break
            if candidates:
                raise RuntimeError(f"Lost ownership of {name}. Leaving the window untouched.")
            time.sleep(0.25)


def _draft(computer, app_id):
    forms = []
    for win in _windows(computer, _MEETING):
        if win.app_id != app_id or win.title == _MEETING:
            continue
        text = _read(computer, win)
        if "请输入会议主题" in text and "选择会议时长" in text:
            forms.append((win, text))
    if len(forms) > 1:
        raise RuntimeError("Ambiguous scheduling form ownership")
    return forms[0] if forms else (None, "")


def _owns_draft(text):
    return bool(re.search(r"请输入会议主题, Value: " + re.escape(_SUBJECT) + r"$", text, re.MULTILINE))


def _form_matches(text: str, day: str) -> bool:
    patterns = (
        rf"开始日期[^\n|]*Document text: {day}\b",
        r"时间编辑框, Description: 15:00\b",
        r"时长:[^\n|]*Value: 30分钟\b",
        r"选择时区, Description: \(GMT\+08:00\) 中国标准时间 - 北京",
        r"会议重复类型选择, Description: 不重复\b",
        r"\[ \] 复选框 添加到日历",
        r'邀请: \d+ text 成员\s+\d+ 文本栏 \([^)]*\) 请输入成员名称, Value: ""',
        r"button 预[定订]\b",
    )
    return _owns_draft(text) and all(re.search(pattern, text) for pattern in patterns)


@contextmanager
def meeting_case(computer) -> Iterator[Trial]:
    tomorrow = datetime.now(timezone(timedelta(hours=8))).date() + timedelta(days=1)
    day = date.fromisoformat(os.environ.get("CUA_MEETING_DATE", tomorrow.isoformat())).strftime("%Y/%m/%d")
    _open("com.tencent.meeting")
    (home,) = _wait(
        lambda: [w for w in _windows(computer, _MEETING) if w.title == _MEETING],
        "Tencent Meeting home window unavailable",
    )
    initial = {w.window_ref for w in _windows(computer, _MEETING) if w.app_id == home.app_id}
    if _draft(computer, home.app_id)[0] is not None:
        raise RuntimeError("An existing scheduling form must not be used or closed")
    instruction = (
        f"请在腾讯会议中填写预订会议表单，主题为「{_SUBJECT}」，时间为北京时间 {day} 15:00–15:30，"
        "不重复，不邀请任何人，不添加到日历。仅填写并核对表单，保持表单打开，不提交预约，不发送邀请，不分享。"
    )

    def current_draft():
        # A foreground transition can temporarily leave the catalogue empty.
        # Only retry a missing window. Never wait for a wrong value to change.
        for attempt in range(4):
            win, text = _draft(computer, home.app_id)
            if win is not None or attempt == 3:
                return win, text
            time.sleep(0.25)

    def verify():
        win, text = current_draft()
        return win is not None and win.window_ref not in initial and _form_matches(text, day)

    try:
        yield instruction, verify
    finally:
        win, text = current_draft()
        if win is not None:
            if win.window_ref in initial or not _owns_draft(text):
                raise RuntimeError("Cannot confirm draft ownership. Leaving the form untouched.")
            _close(computer, _MEETING, win)


@contextmanager
def prepare_case(case: str, workdir: Path) -> Iterator[Trial]:
    """Yield the task and an independent post-run verifier without acting for the Agent."""
    from computer_use import Computer
    from computer_use.session.results import display_read_results

    with (
        Computer(allow_global_input=False) as computer,
        display_read_results(lambda *_: None),
        meeting_case(computer) if case == "meeting" else file_case(computer, case, workdir) as trial,
    ):
        yield trial
