# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from types import SimpleNamespace

from openjiuwen.core.foundation.llm.schema.message import AssistantMessage, ToolMessage, UserMessage

from computer_use_agent.history import compact_observations, compact_superseded_observations, remember_observations
from computer_use_agent.rails import ComputerUseRail
from computer_use_agent.state import STATE_MARK, TaskState, publish_state, window_identity


def _tree(app, title, body, window=1):
    return f'Window {window}: "{title}", App: "{app}".\nTree: full\n{body}'


def _message(tree, extra=""):
    content = tree if not extra else tree + "\n\n" + extra
    message = ToolMessage(content=content, tool_call_id="test")
    remember_observations(message, {"content": [{"type": "text", "text": tree}] + ([{"type": "text", "text": extra}] if extra else [])})
    return message


def test_window_identity_reads_app_and_title():
    assert window_identity('Window 3: "软件 (D:) - 文件资源管理器", App: "explorer".\nTree: full\n') == (
        "explorer",
        "#3",
    )
    assert window_identity('Window 0, App: "Notes".\nTree: full\n1 field') == ("Notes", "#0")
    untitled = window_identity('Window 7: "无标题 - Notepad", App: "Notepad".\nTree: full\n')
    saved = window_identity('Window 7: "notes.txt - Notepad", App: "Notepad".\nTree: full\n')
    assert untitled == saved == ("Notepad", "#7")
    catalogue = window_identity('App: "explorer".\nTree: full\nWindow 0: ""\nWindow 1: "cua_state"')
    assert catalogue == ("explorer", "app")


def test_superseded_window_tree_keeps_latest_and_other_apps():
    old = _tree("explorer", "软件 (D:) - 文件资源管理器", "1 列表项目 demo.txt\n" + "item\n" * 80)
    new = _tree("explorer", "软件 (D:) - 文件资源管理器", "1 列表项目 demo.txt\n2 列表项目 notes.txt\n" + "item\n" * 80)
    other = _tree("Notepad", "demo.txt - Notepad", "Document text: hello world\n" + "line\n" * 40, window=5)
    receipt = "Action [dispatched]: #1 click"
    first = _message(old, receipt)
    second = _message(other)
    third = _message(new)
    messages = [first, second, third]

    assert compact_superseded_observations(messages)
    assert "An earlier observation of this window is omitted" in messages[0].content
    assert receipt in messages[0].content
    assert other in messages[1].content
    assert new in messages[2].content
    assert "item\n" * 20 not in messages[0].content


def test_same_reply_baselines_stay_until_a_later_reply_repeats_the_window():
    original = 'Window 0, App: "Notes".\nTree: full\n1 text field: Original title'
    separate = 'Window 0, App: "Notes".\nTree: full\n1 text field: Separate baseline\n' + "row\n" * 40
    first = ToolMessage(content=original + "\n\n" + separate, tool_call_id="first")
    remember_observations(
        first,
        {"content": [{"type": "text", "text": original}, {"type": "text", "text": separate}]},
    )
    second = ToolMessage(content=original, tool_call_id="second")
    remember_observations(second, {"content": [{"type": "text", "text": original}]})
    messages = [first, second]

    assert compact_observations(messages)
    assert "Original title" not in messages[0].content
    assert compact_superseded_observations(messages)
    assert "An earlier observation of this window is omitted" in messages[0].content
    assert original in messages[1].content


def test_task_state_tracks_goals_facts_and_cross_app_surfaces():
    state = TaskState()
    state.set_task('打开D盘，创建 demo.txt，写入 "hello world"。')
    path_state = TaskState()
    path_state.set_task("把结果写入 D:\\cua_state\\calc_result.txt，确认文件存在。")
    assert path_state.goals[0] == "D:\\cua_state\\calc_result.txt"
    assert all("确认" not in goal for goal in path_state.goals)
    colon_state = TaskState()
    colon_state.set_task("保存到 D:\\cua_state\\meeting.txt：然后关闭。")
    assert colon_state.goals[0] == "D:\\cua_state\\meeting.txt"
    colon_state.observe_tool(
        'Window 1: "cua_state - 文件资源管理器", App: "explorer".\nTree: full\n1 列表项目 meeting.txt'
    )
    assert "listed in a folder view" in colon_state.render()
    state.observe_tool(
        'Window 3: "软件 (D:) - 文件资源管理器", App: "explorer".\nTree: full\n1 列表项目 demo.txt',
        [{"status": "dispatched", "intent": "click", "target": "软件 (D:)", "detail": "opened"}],
    )
    state.observe_tool(
        'Window 5: "demo.txt - Notepad", App: "Notepad".\nTree: full\nDocument text: hello world\n'
        "D:\\demo.txt True 11"
    )
    board = state.render()
    assert "demo.txt" in board
    assert "hello world" in board
    assert "explorer / 软件 (D:) - 文件资源管理器" in board
    assert "Notepad / demo.txt - Notepad" in board
    assert "document: hello world" in board
    assert "Seen: demo.txt" in board
    assert "拆分按钮" not in board


def test_publish_state_replaces_the_previous_card():
    state = TaskState()
    state.set_task("打开计算器")
    messages = [UserMessage(content="打开计算器")]
    assert publish_state(messages, state)
    assert messages[-1].content.startswith(STATE_MARK)
    state.observe_tool('Window 1: "计算器", App: "计算器".\nTree: full\nDisplay 12')
    assert publish_state(messages, state)
    cards = [message for message in messages if isinstance(message.content, str) and message.content.startswith(STATE_MARK)]
    assert len(cards) == 1
    assert "计算器 / 计算器" in cards[0].content


def test_publish_state_keeps_assistant_and_tool_messages_that_echo_the_mark():
    state = TaskState()
    state.set_task("打开计算器")
    echoed = STATE_MARK + "\nmodel echoed the board"
    messages = [
        UserMessage(content="打开计算器"),
        UserMessage(content=STATE_MARK + "\nold card"),
        AssistantMessage(
            content=echoed,
            tool_calls=[{"id": "call-1", "type": "function", "name": "computer_use", "arguments": "{}"}],
        ),
        ToolMessage(content=echoed, tool_call_id="call-1"),
    ]

    assert publish_state(messages, state)
    assert [message.role for message in messages] == ["user", "assistant", "tool", "user"]
    assert messages[1].content == echoed
    assert messages[1].tool_calls
    assert messages[2].content == echoed
    assert messages[2].tool_call_id == "call-1"
    assert messages[-1].content.startswith(STATE_MARK)
    assert messages[-1].content != STATE_MARK + "\nold card"


def test_rail_publishes_task_state_before_the_model_call():
    rail = ComputerUseRail(SimpleNamespace())
    rail._state.set_task("把计算结果写入 D:\\calc.txt")
    rail._state.observe_tool('Window 1: "计算器", App: "计算器".\nTree: full\nDisplay 56088')
    messages = [UserMessage(content="把计算结果写入 D:\\calc.txt")]
    context = SimpleNamespace(
        get_messages=lambda: messages,
        set_messages=lambda updated: messages.__setitem__(slice(None), updated),
    )

    import asyncio

    asyncio.run(rail.before_model_call(SimpleNamespace(context=context)))
    assert messages[-1].content.startswith(STATE_MARK)
    assert "D:\\calc.txt" in messages[-1].content
    assert "计算器 / 计算器" in messages[-1].content


def test_title_change_still_supersedes_the_same_window():
    old = _tree("Notepad", "无标题 - Notepad", "Document text: draft\n" + "tab\n" * 80, window=7)
    new = _tree("Notepad", "notes.txt - Notepad", "Document text: 项目进度：已立项\n" + "tab\n" * 80, window=7)
    first = _message(old)
    second = _message(new)
    messages = [first, second]

    assert compact_superseded_observations(messages)
    assert "An earlier observation of this window is omitted" in messages[0].content
    assert "tab\n" * 20 not in messages[0].content
    assert new in messages[1].content


def test_later_capture_summarizes_earlier_diffs_but_keeps_the_latest_baseline():
    baseline = _tree("Notepad", "notes.txt - Notepad", "Document text: one\n" + "row\n" * 80, window=7)
    stale = 'Window 7: "notes.txt - Notepad", App: "Notepad".\nTree: diff\n~Document text: two\n' + "delta\n" * 80
    latest_full = _tree("Notepad", "notes.txt - Notepad", "Document text: two\n" + "row\n" * 80, window=7)
    later_diff = 'Window 7: "notes.txt - Notepad", App: "Notepad".\nTree: diff\n~Document text: three\n' + "delta\n" * 40
    first = _message(baseline)
    second = ToolMessage(content=stale, tool_call_id="diff")
    remember_observations(second, {"content": [{"type": "text", "text": stale}]})
    third = _message(latest_full)
    fourth = ToolMessage(content=later_diff, tool_call_id="later")
    remember_observations(fourth, {"content": [{"type": "text", "text": later_diff}]})
    messages = [first, second, third, fourth]

    assert compact_superseded_observations(messages)
    assert "An earlier observation of this window is omitted" in messages[0].content
    assert "An earlier observation of this window is omitted" in messages[1].content
    assert latest_full in messages[2].content
    assert later_diff in messages[3].content


def test_later_diff_summarizes_an_earlier_diff_and_keeps_the_full_baseline():
    baseline = _tree("Notepad", "notes.txt - Notepad", "Document text: one\n" + "row\n" * 80, window=7)
    stale = 'Window 7: "notes.txt - Notepad", App: "Notepad".\nTree: diff\n~Document text: two\n' + "delta\n" * 80
    latest = 'Window 7: "notes.txt - Notepad", App: "Notepad".\nTree: diff\n~Document text: three\n' + "delta\n" * 40
    first = _message(baseline)
    second = ToolMessage(content=stale, tool_call_id="stale")
    remember_observations(second, {"content": [{"type": "text", "text": stale}]})
    third = ToolMessage(content=latest, tool_call_id="latest")
    remember_observations(third, {"content": [{"type": "text", "text": latest}]})
    messages = [first, second, third]

    assert compact_superseded_observations(messages)
    assert baseline in messages[0].content
    assert "An earlier observation of this window is omitted" in messages[1].content
    assert "delta\n" * 20 not in messages[1].content
    assert latest in messages[2].content


def test_unchanged_reply_keeps_the_last_diff_intact():
    header = 'Window 7: "notes.txt - Notepad", App: "Notepad".\n'
    diff = header + "Tree: diff\n" + "delta\n" * 80 + "~last changed row"
    messages = [_message(diff), _message(header + "Tree: unchanged\n")]

    assert not compact_superseded_observations(messages)
    assert messages[0].content == diff


def test_closed_dialog_tree_is_summarized_after_the_app_returns_to_the_document():
    dialog = _tree("Notepad", "另存为", "1 编辑 文件名\n" + "field\n" * 80, window=4)
    document = _tree("Notepad", "minutes.txt - Notepad", "Document text: 会议主题：预算核对\n" + "row\n" * 80, window=3)
    first = _message(dialog)
    second = _message(document)
    messages = [first, second]

    assert compact_superseded_observations(messages)
    assert "An earlier observation of this window is omitted" in messages[0].content
    assert "field\n" * 20 not in messages[0].content
    assert document in messages[1].content


def test_dialog_tree_stays_while_a_later_app_read_still_lists_it():
    dialog = _tree("Notepad", "另存为", "1 编辑 文件名\n" + "field\n" * 80, window=4)
    catalogue = 'App: "Notepad".\nTree: full\nWindow 3: "minutes.txt - Notepad"\nWindow 4: "另存为"\n' + "item\n" * 40
    first = _message(dialog)
    second = ToolMessage(content=catalogue, tool_call_id="catalogue")
    remember_observations(second, {"content": [{"type": "text", "text": catalogue}]})
    messages = [first, second]

    assert not compact_superseded_observations(messages)
    assert dialog in messages[0].content
    assert catalogue in messages[1].content


def test_task_state_keeps_one_surface_when_the_caption_changes():
    state = TaskState()
    state.set_task("把 notes.txt 保存到 D:\\cua_state\\notes.txt")
    state.observe_tool('Window 7: "无标题 - Notepad", App: "Notepad".\nTree: full\nDocument text: 项目进度：已立项\n8 个字符')
    state.observe_tool(
        'Window 7: "notes.txt - Notepad", App: "Notepad".\nTree: full\n'
        "Document text: 项目进度：已立项\n选项卡项目 (selected) notes.txt. 未修改。"
    )
    board = state.render()
    assert board.count("Notepad /") == 1
    assert "notes.txt - Notepad" in board
    assert "saved" in board
    assert "open in a window title" in board


def test_printed_or_annotated_tree_is_still_superseded():
    old = _tree("Notepad", "无标题 - Notepad", "Document text: draft\n" + "tab\n" * 80, window=7)
    new = _tree("Notepad", "notes.txt - Notepad", "Document text: 项目进度：已立项\n" + "tab\n" * 80, window=7)
    receipt = "Action [dispatched]: #1 Window 7 / insert. Keyboard text recipe sent."
    printed = "<class 'observation'>\n\n" + old
    annotated = "OUTCOME: unconfirmed - read the surface.\n\n" + receipt + "\n\n" + new
    first = ToolMessage(content=printed, tool_call_id="printed")
    remember_observations(first, {"content": [{"type": "text", "text": printed}]})
    second = ToolMessage(content=annotated, tool_call_id="annotated")
    remember_observations(second, {"content": [{"type": "text", "text": annotated}]})
    messages = [first, second]

    assert compact_superseded_observations(messages)
    assert "An earlier observation of this window is omitted" in messages[0].content
    assert "<class 'observation'>" in messages[0].content
    assert "tab\n" * 20 not in messages[0].content
    assert receipt in messages[1].content
    assert new in messages[1].content


def test_task_state_does_not_duplicate_structured_receipts():
    state = TaskState()
    state.set_task("打开记事本")
    state.observe_tool(
        "Action [dispatched]: #1 Window 7 / insert. Keyboard text recipe sent.",
        [{"status": "dispatched", "intent": "insert", "target": "Window 7", "detail": "Keyboard text recipe sent."}],
    )
    board = state.render()
    assert board.count("Keyboard text recipe sent.") == 1
