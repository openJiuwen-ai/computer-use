# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The wire boundary must be independent of model delta boundaries."""

import pytest
from computer_use.short_commands.protocol import Command, DataRef, Parser, Target


def parse(*chunks):
    parser = Parser()
    result = [command for chunk in chunks for command in parser.feed(chunk)]
    return result + list(parser.finish())


def test_search_commits_at_top_level_separators_only():
    source = r'open<https://example.org/?x=1!>|fill["搜|索"]"A|B?\"!\\\n"|key[]{Enter}'
    expected = [
        Command("open", Target("url", "https://example.org/?x=1!")),
        Command("fill", Target("name", "搜|索"), 'A|B?"!\\\n'),
        Command("key", Target("same"), "Enter", end="observe"),
    ]
    assert parse(*source) == expected
    for split in range(len(source) + 1):
        assert parse(source[:split], source[split:]) == expected


def test_only_the_pipe_commits_an_action_before_normal_eof():
    parser = Parser()
    assert not list(parser.feed("  click(512,340) "))
    assert list(parser.feed("|click(")) == [Command("click", Target("point", (512, 340)))]
    assert not list(parser.feed(")  \n"))
    assert list(parser.finish()) == [Command("click", Target("last_point"), end="observe")]
    assert not list(parser.finish())


@pytest.mark.parametrize("broken", ["type“正文”", "type 正文", "fill 标题", "paste '正文'", "memo 未完成"])
def test_invalid_write_is_not_a_narrative_before_an_independent_action(broken):
    source = broken + "\nkey{Enter}"
    for split in range(len(source) + 1):
        with pytest.raises(ValueError):
            parse(source[:split], source[split:])


@pytest.mark.parametrize(
    "prefix,expected",
    [
        ("fill[128]", Command("fill", Target("ref", 128))),
        ("fill 8 ", Command("fill", Target("number", 8))),
        ('type@w3["标题"]', Command("type", Target("name", "标题"), scope=Target("window", 3))),
        ("paste", Command("paste")),
    ],
)
def test_repair_literal_text_controls_only_at_the_original_commit_boundary(prefix, expected):
    text = '表头\r\n一\t二\nclick[9]|键?!\\n"🙂\r'
    source = prefix + '"表头\r\n一\t二\nclick[9]|键?!' + r"\\n\"\ud83d\ude42" + '\r"'
    command = Command(expected.op, expected.target, text, scope=expected.scope)
    for split in range(len(source) + 1):
        parser = Parser()
        assert not list(parser.feed(source[:split]))
        assert not list(parser.feed(source[split:]))
        assert list(parser.feed("|click")) == [command]
        assert parser.prefix_end == len(source)
        assert not list(parser.feed(" 5"))
        assert list(parser.finish()) == [Command("click", Target("number", 5), end="observe")]
    assert parse(*source)[0].value == text


@pytest.mark.parametrize(
    "source",
    [
        'type"文\n本"\nclick[3]',
        'paste"文\n本"\nclick[3]',
        'paste"A\u2028B"\nkey{Enter}',
        'type "bad" "two"\nkey{Enter}',
        'type"a\x00b"\nkey{Enter}',
        'fill"缺少目标"\nkey{Enter}',
        'type"文\n本"\nkey{Enter}',
        'paste"文\n本"\nopen 2',
        'type"文\n本"\nfill[3]"文字"',
        'paste"文\n本"\n说明。\nkey{Enter}',
        'type"文\n本\nkey{Enter}',
        '说明。\npaste"文\n本"\nopen 3',
        '说明。\ntype"文\n本"\nclick 3|click 1',
        '`paste"甲\t乙"`',
        '<target>paste"甲\t乙"</target>',
        '说明。\nfill[3]"文\n本"',
        'fill[3]\n"文\n本"',
        'fill[3]"文\n本" "第二段"',
        'fill[3]"文\n本"click[3]',
        'fill[3]"未闭合\nclick[3]',
        'fill[3]"尾部反斜杠\\\n文本"',
        'fill[3]"尾部反斜杠\\\r文本"',
        'fill[3]"错误\\q\n文本"',
        'fill[3]"错误\x00\n文本"',
        'fill[3]"错误\\ud800\n文本"',
        'fill["字\n段"]"文\n本"',
        'fill[3]"文\n本"解释|click[3]',
        'select[3]"文\n本"',
        'memo"文\n本"',
        'open"文\n本"',
        '"文\n本"',
        'type~"\n首行"',
    ],
)
def test_literal_controls_do_not_turn_invalid_or_mixed_text_into_actions(source):
    emitted = []
    parser = Parser()
    with pytest.raises(ValueError):
        for delta in source:
            emitted.extend(parser.feed(delta))
        emitted.extend(parser.finish())
    assert not emitted


def test_bound_targets_and_saved_values_are_distinct():
    window = Target("window", 3)
    field = Target("name", "订单号")
    assert parse('read[12]>$1|read@w3["运单"]>$2|fill@w3["订单号"]$1|type"$1"|paste[]$2') == [
        Command("read", Target("ref", 12), save=1),
        Command("read", Target("name", "运单"), scope=window, save=2),
        Command("fill", field, DataRef(1), scope=window),
        Command("type", value="$1"),
        Command("paste", Target("same"), DataRef(2), end="observe"),
    ]


def test_open_names_and_explicit_scopes():
    app, window = Target("app", "日历"), Target("window", 3)
    assert parse('apps|windows@"日历"|open"日历"|open@"日历"|open["日历"]|open@w3|close@w3') == [
        Command("apps"),
        Command("windows", app),
        Command("open", Target("literal", "日历")),
        Command("open", app),
        Command("open", Target("name", "日历")),
        Command("open", window),
        Command("close", window, end="observe"),
    ]
    assert parse('read@w3|wait["完成提示"]') == [
        Command("read", scope=window),
        Command("wait", Target("name", "完成提示"), end="observe"),
    ]


def test_bare_numbers_preserve_the_observation_binding_across_deltas():
    source = 'open 0|click 12*2|read 5>$1|fill 6 $1|scroll 17 down 2|scroll 35 left 0.5*2|fill 7 "名|字?!"'
    expected = [
        Command("open", Target("number", 0)),
        Command("click", Target("number", 12), repeat=2),
        Command("read", Target("number", 5), save=1),
        Command("fill", Target("number", 6), DataRef(1)),
        Command("scroll", Target("number", 17), ("down", 2.0)),
        Command("scroll", Target("number", 35), ("left", 0.5), repeat=2),
        Command("fill", Target("number", 7), "名|字?!", end="observe"),
    ]
    assert parse(*source) == expected
    for split in range(len(source) + 1):
        assert parse(source[:split], source[split:]) == expected


@pytest.mark.parametrize(
    "source,standard",
    [
        ('key{"cmd+s"}|key"cmd+a"', "key{cmd+s}|key{cmd+a}"),
        ("key{　cmd+s　}|key{\xa0Enter\xa0}", "key{cmd+s}|key{Enter}"),
        (
            "scroll 7 down　2|scroll[1] down\xa02|scroll(1,2) up\u202f.5",
            "scroll 7 down 2|scroll[1] down 2|scroll(1,2) up 0.5",
        ),
        (r'key@w5[7]{ "Cmd\u002bn" }*2|key[]"?"', "key@w5[7]{Cmd+n}*2|key[]{?}"),
        (r'wait@w3"甲|乙\"]"|wait 500', r'wait@w3["甲|乙\"]"]|wait 500'),
        ("scroll 17 Down .5*2|scroll[3] RIGHT|scroll up .25", "scroll 17 down 0.5*2|scroll[3] right|scroll up 0.25"),
    ],
)
def test_argument_aliases_produce_the_same_command_at_every_split(source, standard):
    expected = parse(standard)
    assert parse(*source) == expected
    for split in range(len(source) + 1):
        assert parse(source[:split], source[split:]) == expected


def test_double_and_right_keep_number_semantics_until_execution():
    assert parse(*"double 0|right 12*2") == [
        Command("double", Target("number", 0)),
        Command("right", Target("number", 12), repeat=2, end="observe"),
    ]


@pytest.mark.parametrize("op", ["click", "double", "right"])
def test_single_axis_point_is_only_a_hint_and_does_not_dispatch(op):
    parser = Parser()
    assert list(parser.feed(f"key{{Enter}}|{op}( 123 )")) == [Command("key", value="Enter")]
    with pytest.raises(ValueError, match="control") as error:
        list(parser.finish())
    assert "123" not in str(error.value)
    assert parser.ambiguous_pointer == (op, 123)


@pytest.mark.parametrize("raw", ["`click(174)`", "接下来打开菜单。\nclick(174)"])
def test_wrapping_preserves_an_ambiguous_pointer_for_feedback_only(raw):
    parser = Parser()
    assert list(parser.feed(raw)) == []
    with pytest.raises(ValueError, match="control"):
        list(parser.finish())
    assert parser.ambiguous_pointer == ("click", 174)


def test_numeric_app_window_and_control_references_stay_distinct():
    app = Target("app", 5)
    assert parse("open@5|read@5|open@w5|click@5[5]|open[5]|open 5") == [
        Command("open", app),
        Command("read", scope=app),
        Command("open", Target("window", 5)),
        Command("click", Target("ref", 5), scope=app),
        Command("open", Target("ref", 5)),
        Command("open", Target("number", 5), end="observe"),
    ]
    assert parse('windows@0|open@"5"') == [
        Command("windows", Target("app", 0)),
        Command("open", Target("app", "5"), end="observe"),
    ]


def test_bare_number_commits_only_when_the_delimiter_arrives():
    parser = Parser()
    assert not list(parser.feed("click 3"))
    assert list(parser.feed("40|open@")) == [Command("click", Target("number", 340))]
    assert not list(parser.feed("5"))
    assert list(parser.finish()) == [Command("open", Target("app", 5), end="observe")]


def test_bare_scroll_waits_for_the_full_distance_and_preserves_other_targets():
    parser = Parser()
    for chunk in ("scroll 0", " right ", "0.", "25"):
        assert not list(parser.feed(chunk))
    assert list(parser.feed("|scroll 17 down|scroll[0] up|scroll(8,9) left|scroll down")) == [
        Command("scroll", Target("number", 0), ("right", 0.25)),
        Command("scroll", Target("number", 17), ("down", 1.0)),
        Command("scroll", Target("ref", 0), ("up", 1.0)),
        Command("scroll", Target("point", (8, 9)), ("left", 1.0)),
    ]
    assert list(parser.finish()) == [Command("scroll", value=("down", 1.0), end="observe")]


@pytest.mark.parametrize("op", ["click", "double", "right", "check", "uncheck", "select"])
def test_controls_reject_multiple_numbers_before_dispatch(op):
    for source in (f"{op}[312,467]", f"{op}@w2[ 1, 2, 3 ]|click[9]"):
        with pytest.raises(ValueError, match=r"\|.*\(x,y\)"):
            parse(*source)


def test_each_control_commits_at_its_pipe_and_commas_in_names_and_points_are_preserved():
    parser = Parser()
    assert list(parser.feed("click[312]|click[4")) == [Command("click", Target("ref", 312))]
    assert list(parser.feed('67]|click["A,B"]|click(312,467)')) == [
        Command("click", Target("ref", 467)),
        Command("click", Target("name", "A,B")),
    ]
    assert list(parser.finish()) == [Command("click", Target("point", (312, 467)), end="observe")]


def test_selections_counts_and_pointer_actions():
    ref, point = Target("ref", 0), Target("point", (0, 140))
    assert parse("check[12]|check[17]|check[21]|uncheck[0]|select[0]|key{Tab}*3|click(0,140)*2|double()") == [
        Command("check", Target("ref", 12)),
        Command("check", Target("ref", 17)),
        Command("check", Target("ref", 21)),
        Command("uncheck", ref),
        Command("select", ref),
        Command("key", value="Tab", repeat=3),
        Command("click", point, repeat=2),
        Command("double", Target("last_point"), end="observe"),
    ]
    assert parse("right[0]|scroll[0] down 2|scroll up|drag(0,140)(18,4)") == [
        Command("right", ref),
        Command("scroll", ref, ("down", 2.0)),
        Command("scroll", value=("up", 1.0)),
        Command("drag", point, Target("point", (18, 4)), end="observe"),
    ]


def test_a_quoted_option_is_a_single_selection_even_if_split_across_deltas():
    source = r'click[153]|select[152]"1小时"|select@w4["频率"] "每周|A\"B"|select[10]|select[]"每天重复"'
    expected = [
        Command("click", Target("ref", 153)),
        Command("select", Target("ref", 152), "1小时"),
        Command("select", Target("name", "频率"), '每周|A"B', scope=Target("window", 4)),
        Command("select", Target("ref", 10)),
        Command("select", Target("same"), "每天重复", end="observe"),
    ]
    assert parse(*source) == expected
    for split in range(len(source) + 1):
        assert parse(source[:split], source[split:]) == expected


def test_bare_selection_waits_for_optional_label_and_preserves_mixed_controls():
    source = r'fill 2 "甲"|select 13 "A|B\"C"|check 5|uncheck 7|select 0|check["备用"]'
    expected = [
        Command("fill", Target("number", 2), "甲"),
        Command("select", Target("number", 13), 'A|B"C'),
        Command("check", Target("number", 5)),
        Command("uncheck", Target("number", 7)),
        Command("select", Target("number", 0)),
        Command("check", Target("name", "备用"), end="observe"),
    ]
    assert parse(*source) == expected
    for split in range(len(source) + 1):
        assert parse(source[:split], source[split:]) == expected


@pytest.mark.parametrize(
    "selection",
    ['select[8]""', 'select[8]" "', 'select[8,9]"A"', 'select(8,9)"A"', 'select"A"', 'select[8]"A""B"', 'select[8]"A'],
)
def test_a_bad_option_does_not_select_the_control_or_repeat_the_preceding_click(selection):
    parser = Parser()
    committed = []
    with pytest.raises(ValueError):
        committed.extend(parser.feed("click[7]|" + selection))
        committed.extend(parser.finish())
    assert committed == [Command("click", Target("ref", 7))]
    assert not list(parser.finish())


@pytest.mark.parametrize("template", ["`{}`", "```\n{}\n```", "  ```text\r\n{}\r\n``` \n"])
def test_monospace_response_only_emits_validated_actions_at_clean_eof(template):
    parser = Parser()
    source = template.format('click[3]|select[4]"A|B"')
    for char in source:
        assert not list(parser.feed(char))
    assert list(parser.finish()) == [
        Command("click", Target("ref", 3)),
        Command("select", Target("ref", 4), "A|B", end="observe"),
    ]
    assert not list(parser.finish())


@pytest.mark.parametrize(
    "source",
    [
        "```python\nclick[1]\n```",
        "```\nclick[1]|click[2]\n",
        "```\nclick[1]|click[2,3]\n```",
        "```\nclick[1]\nclick[2]\n```",
        '```\ntype~"bad"|click[2,3]\n```',
        '```\ntype~"bad"|click[2]\n``` trailing',
        "`click[1]|done`",
        "`click[1]`\n`click[2]`",
    ],
)
def test_invalid_wrapper_never_releases_a_partial_action(source):
    parser = Parser()
    commands = []
    with pytest.raises(ValueError):
        commands.extend(parser.feed(source))
        commands.extend(parser.finish())
    assert not commands


def test_unscoped_terminal_read_observes_only_once():
    assert parse(" read ") == [Command("observe", end="observe")]
    assert parse("click[1]|read") == [Command("click", Target("ref", 1)), Command("observe", end="observe")]
    assert parse("read|read@w3") == [Command("read"), Command("read", scope=Target("window", 3), end="observe")]
    assert parse('fill[0]""') == [Command("fill", Target("ref", 0), "", end="observe")]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("  done  ", Command("finish", end="finish")),
        (' "结论|click[12]?!" ', Command("answer", value="结论|click[12]?!", end="finish")),
        (r'"第一行\n第二行\"!"', Command("answer", value='第一行\n第二行"!', end="finish")),
    ],
)
def test_done_and_quoted_answer_are_committed_only_at_clean_eof(source, expected):
    parser = Parser()
    for char in source:
        assert not list(parser.feed(char))
    assert list(parser.finish()) == [expected]
    assert not list(parser.finish())


@pytest.mark.parametrize("terminal", ["done", '"答复|?"'])
def test_done_and_answer_cannot_be_combined_with_other_actions(terminal):
    with pytest.raises(ValueError, match="alone"):
        parse(terminal, "|click 1")
    parser = Parser()
    assert list(parser.feed("click 1|" + terminal)) == [Command("click", Target("number", 1))]
    with pytest.raises(ValueError, match="alone"):
        list(parser.finish())


def test_stream_text_is_emitted_before_closing_quote_and_never_repeated():
    parser = Parser()
    target = Target("ref", 12)
    assert list(parser.feed('type[12]~"第一段|')) == [Command("type_part", target, "第一段|")]
    assert not list(parser.feed("\\uD83D\\u"))
    assert list(parser.feed('DE03?!"')) == [Command("type_part", target, "😃?!")]
    assert list(parser.feed("|key[]{Enter}")) == [Command("type_end", target)]
    assert list(parser.finish()) == [Command("key", Target("same"), "Enter", end="observe")]


def test_stream_text_survives_all_unicode_escape_splits():
    source = r'type@w3["正文"]~"首行\u003f\ud83d\ude03\n引号\"斜杠\\结束"  '
    expected = '首行?😃\n引号"斜杠\\结束'
    for index in range(len(source) + 1):
        *parts, end = parse(source[:index], source[index:])
        assert end == Command("type_end", Target("name", "正文"), scope=Target("window", 3), end="observe")
        assert all(part.op == "type_part" and part.target == end.target and part.scope == end.scope for part in parts)
        assert "".join(part.value for part in parts) == expected


@pytest.mark.parametrize("source", ["", "  ", "click[1", 'type"部分', '"不完整', 'type~"\\uD800', "type~"])
def test_uncommitted_tail_is_not_sent(source):
    parser = Parser()
    commands = []
    with pytest.raises(ValueError):
        commands.extend(parser.feed(source))
        commands.extend(parser.finish())
    assert not commands


@pytest.mark.parametrize("tail", ["", "  ", 'type"半段', "click[2"])
def test_incomplete_response_keeps_the_action_already_committed_at_pipe(tail):
    parser = Parser()
    assert list(parser.feed("click[1]|" + tail)) == [Command("click", Target("ref", 1))]
    with pytest.raises(ValueError, match="Expected"):
        list(parser.finish())


def test_streaming_interruption_keeps_already_decoded_text():
    parser = Parser()
    assert list(parser.feed('type~"ok\\u2')) == [Command("type_part", value="ok")]
    with pytest.raises(ValueError):
        list(parser.finish())


def test_wait_and_escaped_control_name():
    assert parse(r'wait 250|click["A]\"B|C?"]') == [
        Command("wait", value=250),
        Command("click", Target("name", 'A]"B|C?'), end="observe"),
    ]


@pytest.mark.parametrize(
    "tail",
    [
        "unknown[1]",
        "click[1];click[2]",
        "click[1]\nclick[2]",
        "|key{Tab}",
        'fill["未闭合]"文本"',
        "click(1,-1)",
        "wait(1,2)",
        "read()>$2",
        "check(1,2)",
        'fill()"不应写入"',
        'type(4,8)~"不应写入"',
        "click[1,]",
        "click5",
        "open5",
        "read5",
        'fill5 "内容"',
        "click 1,2",
        "open 1 2",
        "read -1",
        'fill 1.5 "内容"',
        "click 5[9]",
        "click 5*0",
        "open@-5",
        "open@5,6",
        "check 5,6",
        "check5",
        "uncheck 7*2",
        'check 5 "开"',
        "check\n5|click 2",
        "select 3 4",
        'select 3\n"标签"',
        'select 3 ""',
        'select 3 "甲" check 4',
        "select 3 $1",
        'type 5 "内容"',
        "close 5",
        "close[1]",
        "close(1,2)",
        "close@w3[]",
        "key{Tab}*0",
        "scroll down 0",
        "scroll 17",
        "scroll 17 2",
        "scroll 17down 2",
        "scroll 17,35 down 2",
        "scroll 17 up 0",
        "scroll 17 up 2 click 9",
        "scroll 17\nup 2|click 9",
        "scroll 17 up\n2",
        "drag(1,2)",
        "open<>",
        "key{}",
        'key{""}',
        'key{"cmd+s" "cmd+n"}',
        'key"cmd+s" "cmd+n"',
        'key{"cmd+s|click[1]"}',
        r'key"cmd+s\u007d|click[1]"',
        'key"cmd+a" extra',
        r'key"Cmd+\nS"',
        'wait" "',
        'wait"完成" read',
        'wait[1]"完成"',
        "double 5,6",
        "right 5 6",
        "double\n5|click 3",
        "right 3\n*2",
        "scroll Down .0",
        "scroll[1] Down .",
        "scroll Up -.5",
        "read[1]>$0",
        'fill[1]~"未授权"',
        'type["x"]"a"junk',
        r'type"\ud800"',
        'type~"\\q"',
        "type$1junk",
        "open[1]@w2",
        "read@w2[1]>$2x",
        "click[12]*-1",
    ],
)
def test_bad_command_preserves_committed_prefix_only(tail):
    parser = Parser()
    commands = []
    with pytest.raises(ValueError):
        commands.extend(parser.feed("click[0]|" + tail))
        commands.extend(parser.finish())
    assert commands == [Command("click", Target("ref", 0))]


@pytest.mark.parametrize("marker", ["!", "?"])
@pytest.mark.parametrize("prefix", ["", "click[1]", "done", '"答复"', 'type~""'])
def test_legacy_suffix_never_commits_a_terminal_action(prefix, marker):
    parser = Parser()
    assert not list(parser.feed(prefix))
    commands = []
    with pytest.raises(ValueError, match="done"):
        commands.extend(parser.feed(marker + "click[2]"))
        commands.extend(parser.finish())
    assert not commands
    assert not list(parser.finish())


def test_bad_stream_cannot_leak_buffered_text_on_later_deltas():
    parser = Parser()
    with pytest.raises(ValueError):
        list(parser.feed(r'type~"x\q'))
    assert not list(parser.feed(" "))
    assert not list(parser.finish())


@pytest.mark.parametrize(
    "source",
    [
        '点击"详情"标签。\nclick[312]',
        'I will type "notes" in the editor.\nclick[312]',
        "Next I will open the file.\r\n  open 5  \r\n",
        '在这里填写。\nfill[8]"A|B?!~"',
        "现在向下滚动。\nscroll[179] down 3",
        "现在向下滚动。\nscroll 179 down 3",
        '选择完整标签。\nselect 3 "甲|乙"',
        "查看最新的结果。\nread",
        "我先查看页面。\n接着再判断。\n\nclick(519,420)",
    ],
)
def test_explanation_and_one_action_wait_for_clean_eof_regardless_of_chunks(source):
    line = source.strip().splitlines()[-1].strip()
    for chunks in ([source], list(source)):
        parser = Parser()
        for chunk in chunks:
            assert not list(parser.feed(chunk))
        assert list(parser.finish()) == parse(line)
        assert parser.recovered == line
        assert not list(parser.finish())


@pytest.mark.parametrize(
    "source",
    [
        "说明。\nclick[4]|click[5]",
        "说明。\nclick[4]\nclick[5]",
        "说明。\nclick[4]|",
        "说明。\nclick[4]\n附加内容",
        "说明。\nclick[4",
        "说明。\nclick[4,5]",
        "说明。\nclick[4]*2",
        '说明。\ntype~"内容"',
        '说明。\n"答案"',
        "已完成。\ndone",
        "click[2]\nclick[3]",
        "read\nclick[3]",
        "scroll down 3\nclick[3]",
        "先按 scroll 17 down 2 操作。\nclick 3",
        "scroll 17 down\nclick 3",
        "说明。\nscroll 17 down 2|click 3",
        "click 3\nscroll 17 down 2",
        '先执行 select 3 "甲"。\ncheck 4',
        "先执行 check 4。\nuncheck 7",
        "先执行 uncheck 7。\nclick 9",
        "check 4\nuncheck 7",
        '说明。\nselect 3 "标签"|check 4',
        "先看看。\nscroll up\nclick[3]",
        "不需要执行。\nclick[3]",
        "先运行 click[2]。\nclick[3]",
        "ASK 要继续吗\nclick[3]",
        "示例命令如下。\nclick[3]",
        "不要执行以下操作。\nclick[3]",
        "Do not click this.\nclick[3]",
        "说明。\n```text\nclick[3]\n```",
        "说明。\n错误格式 click[3]",
        'type"未闭合\nclick[3]',
    ],
)
def test_recovery_does_not_scan_for_arbitrary_commands_or_release_a_prefix(source):
    parser = Parser()
    emitted = []
    with pytest.raises(ValueError):
        for part in source:
            emitted.extend(parser.feed(part))
        emitted.extend(parser.finish())
    assert not emitted


@pytest.mark.parametrize("start", ["click[1]|", 'type~"已提交"|'])
def test_explained_tail_after_committed_input_is_not_recovered(start):
    parser = Parser()
    before = list(parser.feed(start))
    with pytest.raises(ValueError):
        list(parser.feed("继续操作。\nclick[3]"))
        list(parser.finish())
    assert before and not list(parser.finish())
