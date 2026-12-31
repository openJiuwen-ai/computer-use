# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Compile background commands for the existing MCP session, before policy and replay checks."""

from dataclasses import replace

from computer_use.protocol.schema import string

from ..async_agent.commands import read_action
from ..async_agent.replies import output_lines
from .executor import desktop_inputs
from .session import ToolSpec

GUIDE = """后台操作，禁用全局键鼠。优先用 computer_use 的 commands，每轮一批，每行一条，合并已确定的操作。
初始画面是任务开始时的前台窗口，仅供参考。先用 open "应用名" 绑定并读取目标。多个窗口时单独用
list_windows "应用名" 查询，再用 open W编号 绑定其中一个。open 不主动置前已有窗口。
list_apps 查应用。list_windows 不带名称时查所有可见窗口。read 重新观察已绑定窗口。
按最新窗口观察中的控件编号或名称操作，如 click 12、double 12、right_click "文件"、
scroll 12 down、replace 12 "新值"。type "文本"、paste "文本"、key cmd+a 定向发给已绑定窗口。
用上一步返回的观察确认结果。共享图已缩放，不能直接用图上坐标。重置后需重新绑定。
仅在短指令不足时改用 code 编写 SDK 脚本，与 commands 二选一。脚本与短指令共享会话。脚本规则如下。"""

_TEXT = string(nonblank=True, max=65536)


def command_tool(tool):
    properties = {"commands": {"type": "string"}, **tool.parameters["properties"]}
    return ToolSpec(
        tool.name,
        "优先用 commands 执行后台短指令，每行一条。复杂任务可用 code，二者只能传一个。",
        {"type": "object", "properties": properties, "additionalProperties": False},
    )


# W numbers are the catalogue's own stable SDK references, never list indices.
_ALL_APPS = """dict.fromkeys(a.display_name for a in computer.list_apps()
    if a.is_running and a.visible_window_count != 0)"""
_DIRECTORY = """_cu_windows = {{}}
for _cu_name in {names}:
    for _cu_row in computer.list_windows(app_name=_cu_name).windows:
        _cu_windows[_cu_row.window_ref] = _cu_row
        print('W' + str(_cu_row.window_ref), _cu_name, _cu_row.title)"""
_READ = "_cu_app.read(window=_cu_window, allow_foreground=False)"
_BIND = f"""_cu_app = computer.app(_cu_row.app_id)
_cu_window = _cu_row.window_ref
{_READ}"""


def _open(command):
    if "handle" in command:
        ref = int(command["handle"][1:])
        return f"_cu_row = _cu_windows[{ref}]\n{_BIND}"
    name = repr(command["app"])
    # A named read may launch the requested app. Never pick the first of several windows.
    return f"""_cu_listing = computer.list_windows(app_name={name})
if not _cu_listing.windows:
    computer.app({name}).read()
    _cu_listing = computer.list_windows(app_name={name})
if len(_cu_listing.windows) != 1 or _cu_listing.stop_reasons:
    raise ValueError('Use list_windows and open W<number> to select a window.')
_cu_row = _cu_listing.windows[0]
{_BIND}"""


def _directed(command):
    op = command["op"]
    if op == "read":
        return _READ
    if op in ("type", "paste", "key"):
        method = {"type": "type_text", "paste": "paste", "key": "press_key"}[op]
        value = command["key"] if op == "key" else command["text"]
        if op == "type" and any(c in value for c in "\r\n\t\u2028\u2029"):
            method = "paste"
        return f"_cu_app.{method}({value!r}, window=_cu_window)"
    ref = command.get("ref")
    if not isinstance(ref, (int, str)):
        raise TypeError
    element = f"_cu_app.element({ref!r}, window=_cu_window)"
    if op == "replace":
        return f"{element}.type_text({command['text']!r}, replace=True)"
    if op == "scroll":
        return f"{element}.scroll({command['direction']!r}, pages={command.get('pages', 1)!r})"
    if op in ("click", "double", "right_click"):
        option = {"click": "", "double": "ClickOption(count=2)", "right_click": "ClickOption(button='right')"}[op]
        return f"{element}.click({option})"
    raise ValueError


def _script(text, window):
    lines = output_lines(_TEXT.parse(text))
    bound = False
    for line in lines:
        command = {"op": "read"} if line == "read" else read_action(line, None)
        op = command["op"]
        if op == "list_apps":
            yield "computer.list_apps()"
        elif op == "list_windows":
            query = command.get("query")
            if len(lines) != 1 or (query and not isinstance(query, str)):
                raise ValueError
            yield _DIRECTORY.format(names=repr([query]) if query else _ALL_APPS)
        elif op == "open":
            yield _open(command)
            bound = True
        else:
            if not bound:
                if window is None:
                    raise ValueError
                owner, ref = window
                yield f"_cu_app = computer.app({owner!r})\n_cu_window = {ref!r}"
                bound = True
            yield _directed(command)


def _translate(call, window):
    if call.name != "computer_use":
        return call
    args = call.arguments.copy()
    if ("code" in args) == ("commands" in args):
        raise ValueError("Provide either commands or code, never both.")
    try:
        if "commands" in args:
            args["code"] = "\n".join(_script(args.pop("commands"), window))
        return replace(call, arguments=desktop_inputs(call.name, args))
    except (ValueError, TypeError, IndexError, RecursionError) as error:
        raise ValueError(
            'Invalid background input. Bind with open "app" or list_windows alone then open W<number>. '
            'Use read, click ID, double ID, right_click ID, scroll ID down, replace ID "text", type "text", key or '
            "paste. Shared pixels are not SDK coordinates. Use code for other SDK operations."
        ) from error


class BackgroundCommands:
    """Bind each decision to the window observed by the worker, including after SDK scripts."""

    def __init__(self, follow):
        self.window = None
        self.follow = follow

    def observed(self, meta, *, reset):
        row = meta.get("observedWindow")
        if reset or not meta or "observedWindow" in meta:
            self.window = (row["appId"], row["windowRef"]) if row and not reset else None
        if self.follow:
            self.follow(meta, reset=reset)

    def prepare(self, calls):
        # A second block could use a directory not yet delivered or bind to the
        # pre-switch window. Keep dependent commands in one ordered script.
        if sum("commands" in call.arguments for call in calls if call.name == "computer_use") > 1:
            raise ValueError("Use a single commands block. Read the result of list_windows before choosing W<number>.")
        return tuple(_translate(call, self.window) for call in calls)
