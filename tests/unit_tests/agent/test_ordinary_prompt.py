# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Check what the ordinary host actually sends on each decision."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import Mock

from computer_use.short_commands import CommandExecutor

from computer_use_agent import AgentConfig
from computer_use_agent.cli.live import _SPEECH
from computer_use_agent.cli.panel_session import Session
from computer_use_agent.ordinary import DeepCommandAgent


def responses(outputs, prompts):
    replies = iter(outputs)

    async def stream(messages, **kwargs):
        prompts.append(messages[0].content)
        yield SimpleNamespace(content=next(replies))

    return SimpleNamespace(stream=stream)


def test_panel_and_text_use_separate_endings():
    panel = DeepCommandAgent(None, config=AgentConfig(), output_instructions=_SPEECH, compact_panel=True)
    text = DeepCommandAgent(None, config=AgentConfig())
    assert panel.desktop_prompt.count(_SPEECH) == 1
    assert "DONE" in panel.desktop_prompt and '\n"42"\n' not in panel.desktop_prompt
    assert "DONE" not in text.desktop_prompt and '\n"42"\n' in text.desktop_prompt and "done" in text.desktop_prompt


def test_fixed_prompt_preserves_command_syntax_without_scripting_a_workflow():
    for compact in (False, True):
        prompt = DeepCommandAgent(None, config=AgentConfig(), compact_panel=compact).desktop_prompt
        assert 'select 3 "完整选项文本"' in prompt and "check 4" in prompt and "uncheck 7" in prompt
        assert "不猜" in prompt and "坐标" in prompt
        assert all(tip not in prompt for tip in ("下拉箭头", "日期", "失焦", "提交前", "提交后", "wait 500"))


def test_both_endings_distinguish_action_evidence_from_whole_task_completion():
    for compact in (False, True):
        prompt = DeepCommandAgent(
            None, config=AgentConfig(), output_instructions=_SPEECH, compact_panel=compact
        ).desktop_prompt
        assert "task" in prompt and "逐项" in prompt and "继续" in prompt
        assert "label" in prompt and "数据" in prompt
        assert "派发" in prompt and "全部" in prompt and "重放" in prompt


def test_prompt_follows_successful_saves_but_not_prior_tasks_or_arbitrary_receipt_text():
    async def run():
        device = Mock()
        device.execute.return_value = {"status": "read", "saved": 7, "target": "private text!"}
        prompts = []
        model = responses(["read[17]>$7", '"完成"', '"完成"'], prompts)
        async with DeepCommandAgent(model, config=AgentConfig(), executor=device) as agent:
            session = Session(agent, Mock())
            await session.run("读取内容")
            await session.run("点击指定按钮")
            assert all(p.startswith(agent.desktop_prompt) for p in prompts)
        assert all("private text!" not in p for p in prompts)
        assert "$7" in prompts[1] and "fill@w" in prompts[1]
        assert all(">$" not in p and "$7" not in p for p in (prompts[0], prompts[2]))

    asyncio.run(run())


def test_only_relevant_examples_follow_the_fixed_prefix():
    async def run():
        prompts = []
        queries = [
            "点击查看",
            "拖动到右边",
            "把一个窗口中的原文复制到另一窗口",
            "允许部分写入，流式输入",
            "按 Tab 再按回车",
        ]
        model = responses(['"完成"'] * len(queries), prompts)
        async with DeepCommandAgent(model, config=AgentConfig(), executor=Mock()) as agent:
            panel = Session(agent, Mock())
            for q in queries:
                await panel.run(q)
            assert prompts[0].startswith(agent.desktop_prompt)
            extra = prompts[0].removeprefix(agent.desktop_prompt).splitlines()
            assert len(extra) == 1 and "本机时间" in extra[0]
        for idx, token in enumerate(("drag(", "fill@w", '~"', "key{Tab}"), start=1):
            assert [i for i, p in enumerate(prompts) if token in p] == [idx]

    asyncio.run(run())


def test_quoted_multiline_input_survives_observation_and_does_not_leak_to_next_task():
    async def run():
        app = Mock()
        control = app.element.return_value
        app.read.return_value = SimpleNamespace(text="输入框", screenshot=None)
        control.type_text.return_value = SimpleNamespace(status="dispatched", target="field", detail="")
        computer = Mock()
        computer.app.return_value = app
        executor = CommandExecutor(computer, app="编辑器", window=1, view="tree")
        prompts = []
        text = '上行 |click[99]?! "ABC"\\\n下一行 $1'
        model = responses(["read", "fill[8]$1", "done", "done", "fill[8]$1", "done"], prompts)
        async with DeepCommandAgent(model, config=AgentConfig(), executor=executor) as agent:
            session = Session(agent, Mock())
            result = await session.run(f"用下面两行原文替换正文，保留全部符号。〔{text}〕")
            assert "已派发" in result
            assert "Undefined task value" in await session.run("另一个任务")
        assert all("$1" in p and "click[99]" not in p for p in prompts[:4])
        assert all("$1" not in p for p in prompts[4:])
        control.type_text.assert_called_once_with(text, replace=True)
        control.click.assert_not_called()

    asyncio.run(run())


def test_no_invented_values_and_no_ui_content_in_prompt():
    from computer_use.short_commands import DataRef

    from computer_use_agent.ordinary_prompt import command_hints

    data = [
        {"op": "read", "ok": False, "saved": 9},
        {"op": "read", "ok": True, "saved": "click[100]!"},
        {"op": "click", "ok": True, "saved": 3},
    ]
    assert command_hints("点一下", data) == ""
    assert "drag(" in command_hints("点一下", data, image=True)
    data.append({"op": "read", "ok": True, "saved": 4})
    hints = command_hints("填入", data, literal=DataRef(4))
    assert "$4" in hints and "click[100]" not in hints and "括号内" not in hints


def test_collecting_facts_can_keep_a_short_memo_across_pages_without_publishing_its_contents():
    from computer_use_agent.ordinary_prompt import command_hints

    hints = command_hints("比较两份资料，整理到文档", [])
    assert 'memo"' in hints and "切换" in hints and "写入" in hints
    assert 'memo"' not in command_hints("点击关闭", [])
    saved = {"op": "memo", "saved": 5, "ok": True, "detail": "原始资料"}
    hints = command_hints("继续", [saved])
    assert "$5" in hints and "原始资料" not in hints


def test_transfer_examples_do_not_offer_to_overwrite_a_task_variable():
    from computer_use_agent.ordinary_prompt import command_hints

    data = [{"op": op, "ok": True, "saved": n} for n, op in enumerate(("memo", "read"), 1)]
    hints = command_hints("把资料复制到新窗口", data)
    assert ">$1" not in hints and ">$2" not in hints
    assert "覆盖" in hints and "fill@w" in hints and "$1" in hints and "$2" in hints
    assert "read[6]>$1" in command_hints("把资料复制到新窗口", [])


def test_host_reference_requires_one_unambiguous_payload_and_preserves_whitespace():
    from computer_use_agent.ordinary_prompt import quoted_input

    for query in ("点击“提交”", "〔a\nb〕或〔x\ny〕", "“x\ny”与「b\nc」", "〔a\nb", "流式输入〔a\nb〕"):
        assert quoted_input(query) is None
    assert quoted_input("写入「 a\r\nb 」") == " a\r\nb "
    assert quoted_input("输入“" + "字" * 80 + "”") == "字" * 80


def test_concrete_endings_and_unambiguous_examples_for_quoted_input():
    from computer_use.short_commands import DataRef

    from computer_use_agent.ordinary_prompt import command_hints, fixed_prompt

    panel = fixed_prompt(_SPEECH, True)
    assert "ASK " in panel and "\nWAIT\n" in panel
    text = fixed_prompt("", False)
    assert '\n"42"\n' in text and r"\"" in text
    literal = command_hints("把下面的两行写入，保留换行符", [], literal=DataRef(3))
    assert "fill[6]$3" in literal and 'type[6]"' not in literal
    stream = command_hints("允许留下部分文字，请流式追加", [])
    assert '~"' in stream and "|" in stream and '!"' in stream


def test_both_modes_show_complete_batches_that_parse_and_observe_only_at_the_boundary():
    from computer_use.short_commands import Parser

    from computer_use_agent.ordinary_prompt import fixed_prompt

    for panel in (False, True):
        prompt = fixed_prompt(_SPEECH if panel else "", panel)
        assert "一个控件" in prompt and "连续点击用 |" in prompt and "圆括号 (x,y)" in prompt
        examples = []
        for line in prompt.splitlines():
            if not line.startswith(("click[", "fill[")):
                continue
            parser = Parser()
            commands = [*parser.feed(line), *parser.finish()]
            assert all(c.end == "|" for c in commands[:-1])
            examples.append(([c.op for c in commands], commands[-1].end))
        assert any(len(ops) >= 3 and set(ops) == {"click"} and end == "observe" for ops, end in examples)
        assert any(len(ops) >= 2 and set(ops) == {"fill"} and end == "observe" for ops, end in examples)


def test_malformed_text_answer_gets_a_format_example_only_in_its_error_feedback():
    async def run(panel, invalid, corrected):
        device = Mock()
        requests = []

        async def stream(messages, **kwargs):
            requests.append((messages[0].content, messages[-1].content))
            yield SimpleNamespace(content=invalid if len(requests) == 1 else corrected)

        async with DeepCommandAgent(
            SimpleNamespace(stream=stream), config=AgentConfig(max_iterations=2), executor=device, compact_panel=panel
        ) as agent:
            result = await Session(agent, Mock()).run("返回编号")
        assert len(requests) == 2 and requests[0][0] == requests[1][0]
        device.observe.assert_not_called()
        device.execute.assert_not_called()
        feedback = json.loads(requests[1][1])
        assert feedback["error"] and not feedback["receipts"]
        if not panel and invalid.lstrip().startswith('"'):
            assert '"蓝色"' in feedback["format"] and result == "A9"
        else:
            assert "format" not in feedback

    asyncio.run(run(False, ' "编号 A9', '"A9"'))
    asyncio.run(run(False, "fill[2]A9", "done"))
    asyncio.run(run(True, "! 结束", "DONE"))


def test_number_guide_and_whole_task_ending_are_in_the_model_prefix():
    from computer_use_agent.ordinary_prompt import fixed_prompt

    for panel in (True, False):
        prompt = fixed_prompt(_SPEECH, panel)
        for sample in ("open 5", "click 6", "read 9", 'fill 5 "新内容"', "scroll 2 down 2", "@5", "@w3", "[6]"):
            assert sample in prompt
        assert "整个任务" in prompt and "中间步骤" in prompt
        assert "应用列表" in prompt and "仅在应用列表" in prompt
        assert "未展开" in prompt and "同号优先控件" in prompt and "read@w3" in prompt
        assert "自动反馈" in prompt and "key{Right}" in prompt
        assert "?" not in prompt and "!" not in prompt


def test_first_action_and_answers_require_desktop_evidence_in_dev_prompt():
    from computer_use_agent.ordinary_prompt import fixed_prompt

    prompt = fixed_prompt(_SPEECH, False)
    assert "第一轮" in prompt and "\nread\n" in prompt and "\napps\n" in prompt
    assert "界面证据" in prompt and "\ndone\n" in prompt


def test_long_dropdown_hint_is_static_and_only_uses_options_under_the_open_control():
    from computer_use.short_commands import Parser

    from computer_use_agent.ordinary_prompt import command_hints

    options = "\n".join(f"\t\t\t\t{n} Description: 私有选项{n}" for n in range(50, 62))
    view = "\t12 menu button 私有字段, Description: click[47]\n\t\t21 list\n\t\t\tElements [static text]:\n" + options
    hint = command_hints("选择", [], view_text=view)
    assert all(word in hint for word in ("当前值", "目标", "编号", "焦点", "间隔", "回读", "key{Up}*2"))
    assert all(word in hint for word in ("高亮", "范围", "key{PageUp}", "key{PageDown}", "Enter"))
    assert "私有" not in hint and "click[47]" not in hint
    parser = Parser()
    (command,) = [*parser.feed("key{Up}*2"), *parser.finish()]
    assert (command.op, command.value, command.repeat) == ("key", "Up", 2)
    for role in ("combo box", "pop-up button", "组合框"):
        assert command_hints("选择", [], view_text=view.replace("menu button", role)) == hint
    assert command_hints("选择", []) == ""


def test_short_closed_or_unrelated_lists_do_not_offer_dropdown_navigation():
    from computer_use_agent.ordinary_prompt import command_hints

    opener = "\t2 menu button 字段\n"
    rows = "\n".join(f"\t\t\t{n} static text Value: 选项{n}" for n in range(30, 42))
    assert "key{Up}*2" in command_hints("选择", [], view_text=opener + "\t\t3 list\n" + rows)
    for view in (
        opener,
        "\t2 combo box (reports focus, collapsed) 字段\n\t\t3 list\n" + rows,
        opener + "\t\t3 list (hidden)\n" + rows,
        opener + "\t\t3 list\n" + "\n".join(rows.splitlines()[:4]),
        opener + "\t3 list\n" + rows,
        opener + "\t5 text field\n\t\t6 list\n" + rows,
        opener + "\t\t3 list\n\t\t\t4 Value: 短选项\n\t6 list\n" + rows,
        opener + "\t\t3 list\n" + rows.replace("static text", "text field"),
        "\t3 list\n" + rows,
    ):
        assert not command_hints("选择", [], view_text=view)


def test_segmented_date_feedback_guides_one_step_then_uses_only_the_observed_interval():
    from computer_use_agent.ordinary_prompt import command_hints

    tree = "52 unknown (reports focus) Value: 2028-02-11T16:00:00+00:00\n  53 incrementor Value: 0.5"
    hint = command_hints("填写表单", [], view_text=tree)
    assert "key{Up}" in hint and "key{Down}" in hint and "回读" in hint and "时区" in hint
    assert "2028" not in hint
    assert "步进" not in command_hints("填写表单", [], view_text=tree.splitlines()[0])


def test_temporary_editor_prompts_to_verify_after_commit_instead_of_relying_on_draft():
    from computer_use_agent.ordinary_prompt import command_hints

    text = "10 popover (reports focus)\n11 unknown Value: 2029-10-01T12:00:00+00:00\n 12 incrementor"
    hint = command_hints("编辑", [], view_text=text)
    assert "Escape" in hint and "保存" in hint and "最新" in hint and "跨日" in hint
    assert "Escape" not in command_hints("编辑", [], view_text=text.replace("popover", "container"))
