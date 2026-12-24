# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Local desktop diagnostics. Retain only fixed classifications, counts and receipt status."""

from collections import deque

from .recovery import diagnostic_kind

_NATIVE = {
    "outside_window_scope": "目标不在指定窗口范围内。",
    "snapshot_expired": "定位目标时使用的画面已过期。",
    "ambiguous_target": "目标匹配到多个对象。",
    "blocked_by_modal": "目标被对话框阻挡，请先确认对话框。",
    "element_not_found": "没有找到目标控件。",
    "observation_incomplete": "未能完整读取目标状态。",
    "input_unavailable": "目标当前无法接收所请求的输入。",
    "permission_required": "桌面操作所需的系统权限不足。",
    "unsupported_operation": "当前目标不支持此操作。",
    "desktop_unavailable": "当前无法访问桌面。",
    "invalid_request": "调用桌面工具的参数有误。",
    "execution_unknown": "桌面操作结果不确定，重试前请核对桌面。",
}
_FAILURES = {
    **_NATIVE,
    "apps": "读取应用列表时使用了不存在的字段。应按显示名匹配应用，再取应用编号。",
    "windows": "查询窗口的方式有误。应先按应用显示名获取窗口目录，再取对应窗口编号。",
    "import": "脚本导入模块失败。运行环境已提供桌面控制对象。",
    "launch": "启动或重新打开应用失败。请核对应用名称和运行状态。",
    "app_missing": "未在应用目录中匹配到目标，请核对应用显示名或安装状态。",
    "missing_binding": "上一步未能取得所需对象，需要重新定位后再操作。",
    "show_window": "显示窗口时使用了错误的参数。",
    "read_view": "读取窗口时指定的视图或参数无效。",
    "application": "无法唯一确定目标应用。",
    "stale_target": "之前定位的目标已失效，需要重新读取。",
    "element": "无法唯一定位控件，显示文字可能与控件名称不同。",
    "tool_error": "桌面工具返回错误。",
    "partial": "操作只完成了一部分，重试前请核对桌面。",
    "uncertain": "操作效果不确定，重试前请核对桌面。",
}
_REJECTIONS = {
    "no_decision": "模型没有给出可执行的操作或明确的结束决定。",
    "no_evidence": "完成报告未通过核验，需要最新的桌面回读或操作后的共享画面。",
    "correction_limit": "结束请求格式无效，或混入了其他工具调用。",
    "repeat": "同一操作已连续失败两次，后续重复请求未派发。",
    "replay": "先前的操作可能已生效，重复请求未派发。",
    "script_policy": "请求包含桌面 SDK 范围外的脚本，未派发。",
}
FAILURE_KINDS = (
    frozenset(_FAILURES)
    | frozenset(_REJECTIONS)
    | {"no_receipt", "not_sent", "call_limit", "user_stopped", "blocked", "needs_input"}
)
_ACTIONS = {
    "click": "点击",
    "key": "按键",
    "insert": "文字输入",
    "paste": "粘贴",
    "scroll": "滚动",
    "launch": "启动应用",
    "reopen": "重新打开窗口",
    "drag": "拖动",
}


def _receipt(latest):
    action = _ACTIONS.get(latest.get("intent"), "桌面操作")
    if latest.get("status") == "verified":
        return f"{action}已核实。"
    if latest.get("status") == "dispatched":
        return f"{action}已派发，效果待核对。"
    return "已收到桌面操作回执，效果待核对。"


def _observation(readback):
    # Only a marked SDK read, never a print or the submitted code, identifies the read.
    first = readback[0].lstrip()
    if first.startswith("Window "):
        return "窗口状态"
    if first.startswith("Element "):
        return "控件状态"
    if first.startswith("App: "):
        return "应用状态"
    if first.startswith(("app=", "[app=")):
        return "窗口目录" if " window=" in first.partition("\n")[0] else "应用列表"
    return "桌面状态"


class DesktopReport:
    """Keep separate the script sent to MCP, the actual desktop effect and task completion."""

    def __init__(self, metrics):
        self._metrics = metrics
        self._number = 0
        self._actions = {}
        self._last_read = ""
        self._failures = deque(maxlen=2)
        self._without_write = None
        self._publish()

    def clear(self):
        # The panel numbers dispatches across follow-ups on one connection.
        self._actions.clear()
        self._last_read = ""
        self._failures.clear()
        self._without_write = None
        self._publish()

    def _publish(self, kind="", note=""):
        if self._metrics is None:
            return
        self._metrics.failure_kind = kind
        lines = [*self._actions.values(), self._last_read]
        for first, last, cause in self._failures:
            ordinal = str(first) if first == last else f"{first}–{last}"
            lines.append(f"第 {ordinal} 次调用 · {_FAILURES[cause]}")
        if self._without_write:
            first, last = self._without_write
            ordinal = f"{first} 次" if first == last else f"{first}–{last} 次均"
            lines.append(f"第 {ordinal}未收到桌面写入回执。")
        lines.append(note)
        self._metrics.failure_detail = "\n".join(filter(None, lines)) if kind else ""

    def skipped(self):
        self._publish("not_sent", "本次工具请求未派发。")

    def dispatched(self):
        self._number += 1
        self._publish("no_receipt", f"第 {self._number} 次工具调用已派发，尚未收到回执。")

    def stopped(self, data):
        if data.get("script_dispatched") is False:
            self.skipped()
            return
        self._record_receipts(data.get("execution_progress") or {})
        self._publish("user_stopped", f"第 {self._number} 次工具调用已停止。")

    def _record_receipts(self, progress):
        receipts = list(progress.get("receipts") or ())
        failed = (progress.get("failure") or {}).get("receipt")
        if failed:
            receipts.append(failed)
        for receipt in receipts:
            # Launch and later input can have different confirmation levels in the same script.
            scope = "launch" if receipt.get("intent") in ("launch", "reopen") else "input"
            key = scope, receipt.get("status") == "verified"
            self._actions.pop(key, None)
            self._actions[key] = f"第 {self._number} 次调用中的{_receipt(receipt)}"
            self._last_read = ""
        return bool(receipts)

    def returned(self, code, result, uncertain, readback):
        if result.data.get("script_dispatched") is False:
            self.skipped()
            return
        progress = result.data.get("execution_progress") or {}
        failure = progress.get("failure") or {}
        receipt = self._record_receipts(progress)
        if not receipt and readback:
            self._last_read = f"第 {self._number} 次调用已读取{_observation(readback)}。"
        prior = self._without_write
        self._without_write = None
        if uncertain:
            kind = "partial" if failure.get("effect") == "partial" else "uncertain"
        elif result.success and not progress.get("isError"):
            self._failures.clear()
            self._publish()
            return
        else:
            raw = result.data.get("mcp_result") or {}
            native = failure.get("code")
            fallback = native if native in _NATIVE else "tool_error"
            kind = diagnostic_kind(code, progress, raw) or fallback
            if not receipt and progress.get("receiptCount") == 0 and progress.get("completion") == "finished":
                first = prior[0] if prior and prior[1] + 1 == self._number else self._number
                self._without_write = first, self._number
        first = self._number
        if self._failures and self._failures[-1][2] == kind:
            first = self._failures.pop()[0]
        self._failures.append((first, self._number, kind))
        self._publish(kind)

    def limit(self, remaining, requested):
        self._publish("call_limit", f"工具调用额度剩余 {remaining} 次，本批需要 {requested} 次，未派发。")

    def rejected(self, kind, corrections):
        note = f"已进行 {corrections} 次纠偏。" if corrections else ""
        self._publish(kind, note + _REJECTIONS[kind])

    def pending(self, status):
        if status == "partial" or self._actions or self._last_read:
            self._publish(status)

    def blocked(self):
        if self._metrics is not None and not self._metrics.failure_detail:
            self._publish("blocked")
