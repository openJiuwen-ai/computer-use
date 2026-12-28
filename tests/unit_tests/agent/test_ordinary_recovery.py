# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the complete prompt, parser, action, history and trace boundary."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from computer_use.protocol.validation import normalize_key
from computer_use.session.results import displayed_read

from computer_use_agent import AgentConfig
from computer_use_agent.cli.panel_session import Session
from computer_use_agent.cli.panel_trace import Trace
from computer_use_agent.ordinary import DeepCommandAgent


def run(outputs, *, panel=False, buffered=False, validate_keys=False):
    model_inputs, records = [], []
    device = Mock()
    device.execute.return_value = {"status": "dispatched", "target": "一项"}
    if validate_keys:

        def execute(step):
            if step.op == "key":
                normalize_key(step.value, macos=True)
            return device.execute.return_value

        device.execute.side_effect = execute
    device.observe.side_effect = displayed_read(
        lambda: SimpleNamespace(text=f"当前画面{device.observe.call_count}", screenshot=None)
    )
    trace = Trace(lambda _: None)
    trace.log = SimpleNamespace(record=lambda kind, data: records.append((kind, data)))

    async def stream(messages, **kwargs):
        model_inputs.append(messages)
        value = outputs[len(model_inputs) - 1]
        if isinstance(value, str):
            for char in value:
                yield SimpleNamespace(content=char)
        else:
            yield value

    async def interact():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream),
            config=AgentConfig(max_iterations=len(outputs)),
            executor=device,
            compact_panel=panel,
            buffered=buffered,
            trace=trace,
        ) as agent:
            await Session(agent, Mock()).run("检查导出选项")

    asyncio.run(interact())
    return model_inputs, device, records


def feedback(messages):
    body = messages[-1].content
    return json.loads(body[0]["text"] if isinstance(body, list) else body)


@pytest.mark.parametrize("line_break", ["\n", r"\n"])
def test_terminal_lf_fill_keeps_only_the_committed_prefix_after_generation_is_interrupted(line_break):
    raw = f'fill[3]"短稿{line_break}" | key{{Cmd'
    inputs, device, records = run([SimpleNamespace(content=raw, finish_reason="length"), "done"])
    device.execute.assert_called_once()
    step = device.execute.call_args.args[0]
    assert (step.op, step.value, step.end) == ("fill", "短稿\n", "|")
    assert inputs[1][-2].content == r'fill[3]"短稿\n"'
    result = feedback(inputs[1])
    assert "interrupted" in result["error"]
    assert [row["op"] for row in result["receipts"] if not row.get("automatic")] == ["fill"]
    assert [r["value"] for k, r in records if k == "output"] == [raw, "done"]
    assert sum(k == "format_recovered" for k, _ in records) == (line_break == "\n")


@pytest.mark.parametrize(
    "invalid",
    ['"已读取第一项，接下来返回列表。"\n\nclick(2630)', '"第一项"|click(2630)', "click(2630)"],
)
def test_malformed_control_reference_gets_action_guidance_without_replaying_the_target(invalid):
    inputs, device, _ = run([invalid, "click 8", "done"])
    info = feedback(inputs[1])
    assert "format" not in info and "短命令" in info["repair"]
    assert "方括号" in info["repair"] and "坐标" in info["repair"]
    assert "2630" not in str(inputs[1:]) and "第一项" not in str(inputs[1:])
    device.execute.assert_called_once()
    assert device.execute.call_args.args[0].target.value == 8


@pytest.mark.parametrize("command", ["click[42]", 'fill[9]"标题"', "key{Up}*4", "read"])
def test_quote_followed_by_action_requests_only_the_next_action(command):
    inputs, device, _ = run([f'"计划处理另一项"\n{command}', "read", "done"])
    info = feedback(inputs[1])
    assert "format" not in info and "短命令" in info["repair"]
    assert "计划处理另一项" not in str(inputs[1:])
    device.execute.assert_not_called()
    device.observe.assert_called_once()


@pytest.mark.parametrize("intro", ['点击"导出"标签。', "I will open the export settings."])
@pytest.mark.parametrize("buffered", [False, True])
def test_recovered_action_has_clean_history_and_original_trace(intro, buffered):
    raw = intro + "\nclick[7]"
    inputs, device, records = run([raw, "done"], buffered=buffered)
    device.execute.assert_called_once()
    assert device.execute.call_args.args[0].target.value == 7
    device.observe.assert_called_once()
    assert inputs[-1][-2].content == "click[7]"
    assert intro not in str(inputs[-1])
    assert [r["value"] for k, r in records if k == "output"] == [raw, "done"]
    assert [r["round"] for k, r in records if k == "format_recovered"] == [1]
    assert feedback(inputs[-1])["receipts"] == [{"op": "click", "status": "dispatched", "target": "一项"}]
    assert next(r["value"] for k, r in records if k == "result")["status"] == "dispatched"


def test_invalid_prose_is_transient_even_with_a_refresh_and_another_parse_error():
    invalid = ["我还需要再想想", "无效回复二", "不完整回复三"]
    inputs, device, records = run(["click[4]", *invalid, "click[7]", "done"])
    assert device.observe.call_count == 3
    assert [c.args[0].target.value for c in device.execute.call_args_list] == [4, 7]
    for i, request in enumerate(inputs[2:5], 1):
        assert all(text not in str(request) for text in invalid)
        assert str(request).count("Expected a desktop action") == 1
        assert "当前画面2" in str(request) and "当前画面1" not in str(request)
        assert "click[4]" in str(request) and str(request).count("dispatched") == 1
        error = feedback(request)
        assert error["task"] == "检查导出选项" and "说明" in error["repair"]
        assert ("连续" in error["repair"]) == (i > 1)
    assert len(inputs[3]) == len(inputs[4])
    assert "repair" not in str(inputs[-1]) and "Expected a desktop action" not in str(inputs[-1])
    assert str(inputs[-1]).count("dispatched") == 2
    assert "当前画面3" in str(inputs[-1]) and "当前画面2" not in str(inputs[-1])
    assert [r["value"] for k, r in records if k == "output"][1:4] == invalid


@pytest.mark.parametrize("panel,finish", [(True, "DONE"), (False, "done")])
def test_completion_needs_a_standalone_output_and_prompt_uses_the_right_dialect(panel, finish):
    inputs, device, _ = run(["任务完成。\n" + finish, finish], panel=panel)
    assert len(inputs) == 2
    assert finish in feedback(inputs[1])["repair"]
    assert "任务完成。" not in str(inputs[1])
    device.execute.assert_not_called()


@pytest.mark.parametrize(("buffered", "tail"), [(False, "|错误后缀"), (False, ""), (True, "")])
def test_argument_recovery_keeps_raw_trace_and_only_normalized_attempts_in_history(buffered, tail):
    raw = '  key{"cmd+s"}|fill[4]"行1\n行2"|wait"甲|乙"|scroll 4 Down .5*2|key"cmd+n"' + tail
    inputs, device, records = run([raw, "done"], buffered=buffered)
    assert [item.args[0].op for item in device.execute.call_args_list] == [
        "key",
        "fill",
        "wait",
        "scroll",
        "scroll",
        "key",
    ]
    assert inputs[1][-2].content.strip() == r'key{cmd+s}|fill[4]"行1\n行2"|wait["甲|乙"]|scroll 4 down 0.5*2|key{cmd+n}'
    assert [r["value"] for k, r in records if k == "output"] == [raw, "done"]
    assert [(r["source"], r["normalized"], r["reason"]) for k, r in records if k == "command_normalized"] == [
        ('key{"cmd+s"}', "key{cmd+s}", "quoted_key"),
        ('wait"甲|乙"', 'wait["甲|乙"]', "quoted_wait"),
        ("scroll 4 Down .5*2", "scroll 4 down 0.5*2", "scroll_spelling"),
        ('key"cmd+n"', "key{cmd+n}", "quoted_key"),
    ]


def test_buffered_invalid_tail_does_not_commit_repaired_commands():
    inputs, device, _ = run(['key{"cmd+s"}|错误后缀', "done"], buffered=True)
    device.execute.assert_not_called()
    assert "cmd+s" not in str(inputs[1])


@pytest.mark.parametrize("raw", ['key"cmd+s"|type~"正文"', '\x60key"cmd+s"|key{Enter}\x60'])
def test_normalization_is_attached_only_to_the_repaired_action(raw):
    _, _, records = run([raw, "done"])
    assert [(r["name"], r["normalized"]) for k, r in records if k == "command_normalized"] == [("key", "key{cmd+s}")]


@pytest.mark.parametrize("wrap", ["`{}`", "  ```text\n   {}\n```"])
def test_wrapped_history_excludes_unattempted_actions_after_a_failed_key(wrap):
    raw = wrap.format('key"cmd+s"|key{Cmd+Cmd+S}|key"cmd+n"')
    inputs, device, _ = run([raw, "done"], validate_keys=True)
    assert [item.args[0].value for item in device.execute.call_args_list] == ["cmd+s", "Cmd+Cmd+S"]
    assert inputs[1][-2].content == "key{cmd+s}|key{Cmd+Cmd+S}"
    assert "cmd+n" not in str(inputs[1])


def test_sdk_normalization_is_linked_to_actual_key_call_only():
    _, _, records = run(["key{Tab}|key{Opt + S}|key{Cmd+Cmd+S}", "done"], validate_keys=True)
    fixes = [r for k, r in records if k == "command_normalized"]
    assert len(fixes) == 1
    fix = fixes[0]
    assert (fix["source"], fix["normalized"], fix["reason"]) == ("Opt + S", "alt+s", "key_spelling")
    assert fix["changes"] == ["spacing", "alias", "uppercase"]
    assert fix["callId"] == [r["callId"] for k, r in records if k == "call" and r["name"] == "key"][1]


def test_invalid_suffix_retains_only_the_real_prefix_and_its_receipts():
    inputs, device, _ = run(['  fill[4]"a|b"|click[7]|错误后缀', "click 9", "done"])
    assert [c.args[0].target.value for c in device.execute.call_args_list] == [4, 7, 9]
    assert inputs[1][-2].content == 'fill[4]"a|b"|click[7]'
    assert "错误后缀" not in str(inputs[1:])
    assert "不要重放" in feedback(inputs[1])["remaining"]
    assert "repair" not in str(inputs[2]) and "dispatched" in str(inputs[2])


@pytest.mark.parametrize("buffered", [False, True])
def test_literal_text_recovery_tracks_each_repair_without_losing_normal_actions(buffered):
    raw = 'click 4|fill[8]"行1\n行2\n"|key{Tab}|paste"甲\t乙"|click 9'
    inputs, device, records = run([raw, "done"], buffered=buffered)
    assert [item.args[0].op for item in device.execute.call_args_list] == ["click", "fill", "key", "paste", "click"]
    assert inputs[1][-2].content == raw.replace("\n", "\\n").replace("\t", "\\t")
    assert [r["value"] for k, r in records if k == "output"] == [raw, "done"]
    repairs = [r for k, r in records if k == "format_recovered"]
    assert [(r["name"], r["reason"]) for r in repairs] == [("fill", "text_control"), ("paste", "text_control")]
    assert [r["op"] for r in feedback(inputs[1])["receipts"]] == ["click", "fill", "key", "paste", "click"]


def test_literal_text_recovery_keeps_only_dispatched_prefix_before_invalid_tail():
    raw = '  click[7]|fill[8]"行1\n行2"|click[9]|错误后缀'
    inputs, device, records = run([raw, "done"])
    assert [item.args[0].op for item in device.execute.call_args_list] == ["click", "fill", "click"]
    assert inputs[1][-2].content == r'click[7]|fill[8]"行1\n行2"|click[9]'
    assert [r["name"] for k, r in records if k == "format_recovered"] == ["fill"]
    assert "不要重放" in feedback(inputs[1])["remaining"]


def test_tagged_tool_output_requests_raw_short_commands_without_executing_inner_text():
    raw = '<tool_call name="click">click[17]</tool_call>'
    inputs, device, _ = run([raw, "click 23", "done"])
    assert "标签" in feedback(inputs[1])["repair"]
    assert "纯文本" in inputs[2][0].content and "工具调用标签" in inputs[2][0].content
    assert "click[17]" not in str(inputs[1:])
    device.execute.assert_called_once()
    assert device.execute.call_args.args[0].target.value == 23


@pytest.mark.parametrize("reason", ["length", "content_filter"])
@pytest.mark.parametrize("source", ["选择导出。\nclick[7]", 'fill[3]"第一行\n第二行"'])
def test_truncated_output_never_triggers_recovery(reason, source):
    raw = SimpleNamespace(content=source, finish_reason=reason)
    inputs, device, records = run([raw, "done"])
    assert "interrupted" in feedback(inputs[1])["error"]
    assert all(k != "format_recovered" for k, _ in records)
    device.execute.assert_not_called()


@pytest.mark.parametrize("buffered,tail", [(False, ""), (True, ""), (True, "|key{Cmd")])
def test_uncommitted_text_is_absent_from_history_after_interruption(buffered, tail):
    raw = 'fill[3]"前文\n后文"' + tail
    inputs, device, records = run([SimpleNamespace(content=raw, finish_reason="length"), "done"], buffered=buffered)
    assert "interrupted" in feedback(inputs[1])["error"]
    assert "前文" not in str(inputs[1])
    assert [r["value"] for k, r in records if k == "output"] == [raw, "done"]
    device.execute.assert_not_called()


@pytest.mark.parametrize("prefix", ["click[8]", 'fill[3]"第一行\n第二行"'])
def test_sdk_failure_is_not_overwritten_by_an_already_parsed_invalid_suffix(prefix):
    device = Mock()
    device.execute.side_effect = ValueError("窗口已关闭")
    inputs = []

    async def stream(messages, **kwargs):
        inputs.append(messages)
        yield SimpleNamespace(content=prefix + "|invalid[5]" if len(inputs) == 1 else "done")

    async def interact():
        async with DeepCommandAgent(SimpleNamespace(stream=stream), config=AgentConfig(), executor=device) as agent:
            await Session(agent, Mock()).run("检查导出选项")

    asyncio.run(interact())
    info = feedback(inputs[-1])
    assert info["error"] == "窗口已关闭" and "repair" not in info
    assert inputs[-1][-2].content == prefix.replace("\n", "\\n")


def test_detail_is_specific_and_format_escalation_resets_on_an_accepted_action():
    inputs, device, _ = run(["click[1,2]", "fill[2]value", "read", "click[4", "done"])
    hints = [feedback(x).get("repair", "") for x in inputs[1:]]
    assert "一个编号" in hints[0]
    assert "双引号" in hints[1] and "连续" in hints[1]
    assert not hints[2]
    assert "括号" in hints[3] and "连续" not in hints[3]
    device.execute.assert_not_called()
