# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Fill a date spinner according to its own display convention, never by field name."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from computer_use import Computer, Element
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.presentation.document import DisplayDocument, DisplayTree
from computer_use.native.contracts import Binding
from computer_use.session.observation import LazyObservation
from computer_use.short_commands import CommandExecutor, CommandSession


@pytest.mark.parametrize("op", ["fill", "type"])
@pytest.mark.parametrize(
    ("role", "displayed", "requested", "expected"),
    [
        ("spinner", "2032/02/28", "2032-02-29", "2032/02/29"),
        ("spinner", "2032-02-28", "2033/01/02", "2033-01-02"),
        ("spinner", "2032/2/1", "2033-01-02", "2033/01/02"),
        ("spinner", "2032/2/1", "2033-1-2", "2033/1/2"),
        ("spinner", "2032/02/28", "2033-02-29", "2033-02-29"),
        ("spinner", "01/02/2032", "2032-02-29", "2032-02-29"),
        ("text_field", "2032/02/28", "2032-02-29", "2032-02-29"),
        ("spinner", "2032/02/28", "2032/02/29", "2032/02/29"),
        ("spinner", "2032/02/28", "unchanged", "unchanged"),
    ],
)
def test_date_fill_keeps_literal_text_outside_a_year_first_date_editor(op, role, displayed, requested, expected):
    computer, control = Mock(spec=Computer), Mock(spec=Element)
    computer.app.return_value.element.return_value = control
    control.target = SimpleNamespace(_binding=Binding("s", "i", "w", "u", "field"))
    control.type_text.return_value = SimpleNamespace(status="dispatched", target="field", detail="sent")
    node = {"role": role, "control_value": {"value": ""}, "text": {"content": displayed}}
    capture = SimpleNamespace(session="s", surface="u", node_view=lambda token, fields: node)
    snapshot = NativeSnapshot(capture, None, {"field": "1"})
    part = DisplayTree(SimpleNamespace(snapshot=snapshot, refs=("1",)), ("s", "i", "w", "u"))
    control.read.return_value = LazyObservation(DisplayDocument((part,)))
    session = CommandSession(CommandExecutor(computer, app="Editor", window=3, view="tree"))
    list(session.run([f'{op}[1]"{requested}"']))
    if op == "fill" or requested != expected or requested == "2032/02/29":
        control.type_text.assert_called_once_with(expected, replace=True)
    else:
        control.type_text.assert_called_once_with(requested)
    if requested == "unchanged":
        control.read.assert_not_called()
