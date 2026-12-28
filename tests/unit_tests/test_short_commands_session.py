# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from unittest.mock import Mock

import pytest
from computer_use.short_commands import CommandSession


def test_multi_number_target_never_dispatches_or_replays_a_committed_prefix():
    device = Mock()
    device.execute.return_value = {"status": "dispatched"}
    task = CommandSession(device)
    rows = list(task.run(["click[3]|click[312", ",467]|click[8]"]))
    assert [r["op"] for r in rows] == ["click", "protocol"]
    assert not rows[-1]["ok"]
    assert [call.args[0].target.value for call in device.execute.call_args_list] == [3]
    device.observe.assert_not_called()


def test_chain_stops_at_first_failed_target_and_keeps_receipts():
    device = Mock()
    device.execute.side_effect = [{"status": "dispatched"}, ValueError("lost 17")]
    task = CommandSession(device)
    rows = list(task.run(["check[12]|check[17]|check[21]|key{Tab}*3"]))
    assert [call.args[0].target.value for call in device.execute.call_args_list] == [12, 17]
    assert [r["index"] for r in rows] == [1, 2]
    assert rows[0]["status"] == "dispatched"
    assert rows[1]["error"] == "lost 17"
    device.observe.assert_not_called()
    device.abort_stream.assert_called_once()


def test_repeat_is_sequential_and_observation_is_not_repeated():
    device = Mock()
    device.execute.return_value = {"status": "dispatched"}
    task = CommandSession(device)
    assert [row["op"] for row in task.run(["key{Tab}*3"])] == ["key"] * 3 + ["observe"]
    assert [call.args[0].end for call in device.execute.call_args_list] == ["|", "|", "observe"]
    device.observe.assert_called_once()
    device.reset.assert_not_called()
    assert [row["op"] for row in task.run(["done"])] == ["finish"]
    device.observe.assert_called_once()
    device.reset.assert_called_once()


def test_eof_never_commits_an_incomplete_residual_command():
    device = Mock()
    device.execute.return_value = {"status": "dispatched"}
    rows = list(CommandSession(device).run(['click[12]|type"半段']))
    assert [r["op"] for r in rows] == ["click", "protocol"]
    assert rows[-1]["ok"] is False
    device.execute.assert_called_once()


def test_failed_action_keeps_task_values_for_correction_until_a_standalone_answer():
    device = Mock()
    device.execute.side_effect = [{"status": "read", "saved": 1}, ValueError("stale target")]
    task = CommandSession(device)
    rows = list(task.run(["read[12]>$1|fill[13]$1"]))
    assert rows[-1]["error"] == "stale target"
    device.reset.assert_not_called()
    device.observe.assert_not_called()
    assert list(task.run(['"输入', '受阻"'])) == [{"index": 3, "ok": True, "op": "answer", "answer": "输入受阻"}]
    device.reset.assert_called_once()
    device.observe.assert_not_called()


def test_last_action_observes_automatically_unless_it_already_returned_an_observation():
    device = Mock()
    device.execute.side_effect = [{"status": "dispatched"}, {"status": "observed", "observed": True}]
    task = CommandSession(device)
    assert [row["op"] for row in task.run(["click ", "12"])] == ["click", "observe"]
    assert [row["op"] for row in task.run(["read@w3"])] == ["read"]
    assert [row["op"] for row in task.run(["read"])] == ["observe"]
    assert device.observe.call_count == 2
    device.reset.assert_not_called()


def test_streamed_text_is_sent_once_and_observed_only_after_the_stream_closes():
    device = Mock()
    device.execute.side_effect = [{"status": "dispatched"}, {"status": "dispatched"}, {"status": "ended"}]

    def chunks():
        yield 'type~"第一'
        assert device.execute.call_count == 1
        yield '段|第二段"  '
        assert device.execute.call_count == 2
        device.observe.assert_not_called()

    rows = list(CommandSession(device).run(chunks()))
    assert [row["op"] for row in rows] == ["type_part", "type_part", "type_end", "observe"]
    assert [call.args[0].value for call in device.execute.call_args_list] == ["第一", "段|第二段", None]
    device.observe.assert_called_once()
    device.reset.assert_not_called()


def test_failed_automatic_observation_preserves_the_action_receipt_and_task_bindings():
    device = Mock()
    device.execute.return_value = {"status": "dispatched"}
    device.observe.side_effect = ValueError("observation unavailable")
    rows = list(CommandSession(device).run(["click 2"]))
    assert [row["op"] for row in rows] == ["click", "observe"]
    assert rows[0]["status"] == "dispatched"
    assert not rows[1]["ok"] and rows[1]["error"] == "observation unavailable"
    device.execute.assert_called_once()
    device.observe.assert_called_once()
    device.reset.assert_not_called()


@pytest.mark.parametrize("tail", ["", " ", "click 2?", "click 2!", "done", '"答复"'])
def test_invalid_tail_keeps_only_the_committed_prefix_and_does_not_reset(tail):
    device = Mock()
    device.execute.return_value = {"status": "dispatched"}
    rows = list(CommandSession(device).run(["click 1|", tail]))
    assert [r["op"] for r in rows] == ["click", "protocol"]
    device.execute.assert_called_once()
    device.observe.assert_not_called()
    device.reset.assert_not_called()


def test_interrupted_response_never_commits_a_complete_unseparated_tail():
    device = Mock()
    device.execute.return_value = {"status": "dispatched"}
    task = CommandSession(device)

    def interrupted():
        yield "click 1|click 2"
        raise ConnectionError("lost stream")

    results = task.run(interrupted())
    assert next(results)["op"] == "click"
    with pytest.raises(ConnectionError):
        next(results)
    device.execute.assert_called_once()
    device.observe.assert_not_called()
    device.abort_stream.assert_called_once()
    device.reset.assert_not_called()
