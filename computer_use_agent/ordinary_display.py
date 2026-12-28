# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Short-command labels for the ordinary agent's read results."""

import re

from computer_use.interaction.read.presentation.content import DisplayText
from computer_use.interaction.read.presentation.document import DisplayTree
from computer_use.interaction.read.presentation.formatting import json_string
from computer_use.session.observation import observation_document, observation_presentation
from computer_use.session.results import read_value_text
from computer_use.short_commands.bindings import control_hints, desktop_app_row, tree_windows

CONTROL_HEADER = "控件树（裸编号优先指控件，也可写 [编号]）\n"
_CATALOGUE_IDS = "裸编号仅用于 open 编号 或 read 编号"
_APPLICATIONS = f"应用列表（{_CATALOGUE_IDS}，也可写 @编号）"
_WINDOW_BUTTONS = {"close": "关闭", "minimize": "最小化", "zoom": "缩放", "fullscreen": "全屏"}
_STEPPER_BUTTONS = {"increment": "递增", "decrement": "递减"}
_STATIC_LABEL = re.compile(
    r"(?:^[+~ ]?[ \t]*(?:Field: |Region: )?| \| )(\d+) (?:static text (?:Value: )?|Value: )"
    r"([^,|\r\n]{1,80})(?=,| \||$)",
    re.MULTILINE,
)


def _selector_lines(hints, body):
    if not hints.selector_labels and not hints.same_row:
        return
    # A delta may omit a captured label. Repeat only a complete, displayed caption under its own ID.
    visible = set(_STATIC_LABEL.findall(body))
    for title, pairs in (("选择器 ← 关联标签", hints.selector_labels), ("同一行（选择器 ← 左侧标签）", hints.same_row)):
        if pairs:
            items = []
            for control, (label, caption) in sorted(pairs.items()):
                text = f"「{caption}」" if (str(label), caption) in visible else ""
                items.append(f"{control} ← {label}{text}")
            yield title + " " + "、".join(items)


def observation_parts(value):
    """Use the presentation delivered to the model, including any host projection."""
    presentation = observation_presentation(value)
    document = presentation.document if presentation is not None else observation_document(value)
    return getattr(document, "parts", ())


def _window_lines(value, body):
    header, members = tree_windows(value)
    if len(members) < 2:
        return
    windows = sorted(members, key=lambda item: (not item.current, not item.expanded, not item.in_scope))
    labels = []
    for item in windows[:4]:
        label = f"@w{item.ref}"
        if len(item.title) <= 32:
            title = json_string(item.title)
            if len(title.splitlines()) == 1 and (title in body or item.title in body):
                label += " " + title
        labels.append(label)
    app = header.application_ref
    owner = f"应用 @{app}，" if app is not None and f"computer.app({app})" in body else ""
    yield owner + "窗口 " + "、".join(labels)
    first, other = (item.ref for item in windows[:2])
    yield f"切换 open@w{other}，查看 read@w{other}，对照 read@w{first}|read@w{other}"


def observation_text(value):
    """Keep the SDK's rendered text paired with its image, including any host projection."""
    body = str(value.text)
    for part in observation_parts(value):
        if isinstance(part, DisplayTree) and part.prepared.refs:
            hints = control_hints(value, body)
            lines = list(_window_lines(value, body))
            if hints.window_buttons:
                buttons = "、".join(
                    f"{ref} {_WINDOW_BUTTONS[role]}" for ref, role in sorted(hints.window_buttons.items())
                )
                lines.append(f"窗口按钮（{buttons}）。目标只在截图中出现时用截图坐标。")
            lines.extend(f"{ref} 日期时间（本机时区）{stamp}" for ref, stamp in sorted(hints.local_times.items()))
            if hints.stepper_buttons:
                arrows = "、".join(
                    f"{ref} {_STEPPER_BUTTONS[role]}" for ref, role in sorted(hints.stepper_buttons.items())
                )
                lines.append(f"步进按钮（{arrows}）")
            lines.extend(_selector_lines(hints, body))
            return CONTROL_HEADER + "\n".join([*lines, body])
        if not isinstance(part, DisplayText):
            continue
        if desktop_app_row(part) is not None:
            return f"{_APPLICATIONS}\n{body}"
        # An embedded desktop fallback lacks the published app and window maps.
        if part.kind == "desktop" and len(part.values) == 3:
            desktop, apps, windows = part.values
            front = desktop.get("frontmost") or {}
            app = apps.get(front.get("selector"))
            guide = "" if app is None else f"当前是桌面概览。若目标在前台应用，先用 open@{app} 获取控件编号和页面文字。"
            if windows:
                return (
                    f"桌面（open 编号 和 read 编号 使用窗口号 window=编号，也可写 @w编号，应用用 @编号）{guide}\n{body}"
                )
            if apps:
                return f"桌面（computer.app(编号) 用 @编号）{guide}\n{body}"
    return body


def read_text(value):
    """Replace only each catalogue row's SDK-generated prefix, preserving names and status."""
    if isinstance(value, list) and value and all(hasattr(app, "display_name") and hasattr(app, "id") for app in value):
        lines = [_APPLICATIONS]
        for app in value:
            row = str(app).removeprefix(f"app={app.id} ")
            lines.append(f"@{app.id} {row}")
        return "\n".join(lines)
    windows = getattr(value, "windows", None)
    catalogue = isinstance(windows, (tuple, list)) and windows and hasattr(value, "stop_reasons")
    if catalogue and all(hasattr(window, "app_id") and hasattr(window, "window_ref") for window in windows):
        lines = [f"窗口列表（{_CATALOGUE_IDS}，也可写 @w编号）"]
        for window in windows:
            row = str(window).removeprefix(f"app={window.app_id} window={window.window_ref} ")
            lines.append(f"@w{window.window_ref} (应用 @{window.app_id}) {row}")
        lines.extend(value.stop_reasons)
        return "\n".join(lines)
    return str(read_value_text(value))
