# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Malformed model envelopes never commit a guessed or partial operation."""

import pytest
from computer_use.short_commands.protocol import Command, Parser, Target


def _invocation(op, fields, ns="｜｜DSML｜｜ "):
    outer = "calls" if ns else "tool_use"
    params = [f'<{ns}parameter name="{key}" string="{kind}">{value}</{ns}parameter>' for key, kind, value in fields]
    return "\n".join([f"<{ns}{outer}>", f'<{ns}invoke name="{op}">', *params, f"</{ns}invoke>", f"</{ns}{outer}>"])


@pytest.mark.parametrize(
    ("source", "canonical"),
    [
        ('\n<target> fill[9]"A|B" </target>', 'fill[9]"A|B"'),
        ("<target>\nclick[12]\n</target>", "click[12]"),
        ("<target>open 5</target>", "open 5"),
        ("<target>key{Cmd+l}</target>", "key{Cmd+l}"),
        ("<open>[83]</open>", "open[83]"),
        ("<tool_call>\n<function=read>\n</function>\n</tool_call>", "read"),
        ("<tool_call><function=apps></function></tool_call>", "apps"),
        ("<tool_call><function=windows></function></tool_call>", "windows"),
        ("<click>(11,22)</click>", "click(11,22)"),
        (_invocation("click", [("target", "false", "79")]), "click 79"),
        (_invocation("click", [("y", "false", "22"), ("x", "false", "11")]), "click(11,22)"),
        (_invocation("open", [("name", "true", "资料库")]), 'open"资料库"'),
        (_invocation("open", [("string", "true", "Folder")]), 'open"Folder"'),
        (_invocation("open", [("num", "false", "0")]), "open 0"),
        (_invocation("read", [("target", "true", "@w5")]), "read@w5"),
        (_invocation("computer", [("action", "true", "click(1,2)")]), "click(1,2)"),
        (_invocation("apps", [("command", "true", "apps")]), "apps"),
        (_invocation("key", [("code", "true", "Cmd+a")], "｜DSML｜ "), "key{Cmd+a}"),
        (_invocation("paste", [("content", "true", 'A|B\n"click[1]"')]), r'paste"A|B\n\"click[1]\""'),
        ('<tool_use><invoke name="open"><parameter name="name">编辑器</parameter></invoke></tool_use>', 'open"编辑器"'),
    ],
)
def test_one_complete_envelope_is_reparsed_only_at_clean_stop(source, canonical):
    plain = Parser()
    expected = [*plain.feed(canonical), *plain.finish()]
    for chunks in ([source], source):
        parser = Parser()
        for chunk in chunks:
            assert not list(parser.feed(chunk))
        assert parser.recovered is None
        assert list(parser.finish()) == expected
        assert parser.recovered == canonical
        assert not list(parser.finish())


@pytest.mark.parametrize(
    "source",
    [
        "<target>91</target>",
        "<target>click(91)</target>",
        '<target>"click[4]"</target>',
        "<target>done</target>",
        "<target>click[1]*2</target>",
        "<target>click[1]|click[2]</target>",
        '<target>type~"abc"</target>',
        "<target>click[1]</target> trailing",
        "<target>click[1]</target><target>click[2]</target>",
        "<target>click[1]|",
        "<target>click[1]</open>",
        "<target>说明\nclick[1]</target>",
        "说明。\n<target>click[1]</target>",
        "<target><target>click[1]</target></target>",
        "<example>click[1]</example>",
        "<tool_call><function=read>click[2]</function></tool_call>",
        "<tool_call><function=click></function></tool_call>",
        "<tool_call><function=read></function>",
        "<tool_call><function=read></function><function=apps></function></tool_call>",
        '<tool_call name="click">click[17]</tool_call>',
        '<tool_use><invoke name="read"><parameter name="file">none</parameter></invoke></tool_use>',
        _invocation("click", [("x", "false", "11")]),
        _invocation("click", [("x", "false", "11"), ("y", "false", "22"), ("target", "false", "2")]),
        _invocation("open", [("target", "true", "7"), ("target", "true", "8")]),
        _invocation("read", [("file", "false", "null")]),
        _invocation("read", [("target", "true", "@w5"), ("status", "true", "observed")]),
        _invocation("open", [("line", "true", "91")]),
        _invocation("open", [("name", "false", "A")]),
        _invocation("open", [("name", "false", "91")]),
        _invocation("paste", [("text", "false", "91")]),
        _invocation("key", [("code", "false", "1")]),
        _invocation("computer", [("code", "true", "<target>click[1]</target>")]),
        _invocation("key", [("code", "true", "Enter}|click[9]|key{Escape")]),
        _invocation("apps", [("command", "true", "click[1]")]),
        _invocation("computer", [("action", "true", "click[1]|click[2]")]),
        _invocation("computer", [("action", "true", "说明。\nclick[9]")]),
        _invocation("computer", [("action", "true", 'type~"abc"')]),
        _invocation("click", [("target", "true", "7")])[:-1],
        _invocation("click", [("target", "false", "7")]).replace("｜｜DSML｜｜", "｜DSML｜", 1),
    ],
)
def test_mixed_or_ambiguous_envelope_does_not_release_commands(source):
    parser = Parser()
    emitted = []
    with pytest.raises(ValueError):
        for char in source:
            emitted.extend(parser.feed(char))
        emitted.extend(parser.finish())
    assert not emitted and not list(parser.finish())
    assert parser.recovered is None


def test_envelope_never_replays_a_prefix_or_delays_a_real_separator():
    parser = Parser()
    assert list(parser.feed("click[3]|<target>click[7]</target>")) == [Command("click", Target("ref", 3))]
    with pytest.raises(ValueError):
        list(parser.finish())
    assert not list(parser.finish())
    assert parser.recovered is None
    assert parser.prefix_end == len("click[3]")
