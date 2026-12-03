# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import pytest
from computer_use.errors import ComputerUseError

from regression.test_main_read_transport_compat import CAPS, envelope, exchange, wire_connection


@pytest.mark.anyio
async def test_finish_validates_its_fields_before_logging_or_dispatch(tmp_path):
    events = []
    fields = {"operation": "fixture", "nested": {"values": ["one", 2]}, "unexpected": True}
    valid = {"operation": "fixture"}
    step = exchange(1, "finish", valid, envelope(1, {"cleanup": "complete"}))
    async with wire_connection(tmp_path, CAPS, [step], diagnostic=events.append) as (connection, _):
        with pytest.raises(ComputerUseError) as failed:
            await connection.request("finish", fields)
        assert (failed.value.code, failed.value.effect) == ("invalid_request", "none")
        assert not any(event["kind"] == "command_start" for event in events)
        assert await connection.request("finish", valid) == {"cleanup": "complete"}
    assert [event["params"] for event in events if event["kind"] == "command_start"] == [valid]
