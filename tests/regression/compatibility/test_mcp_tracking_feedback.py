# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Use the ordinary Python tool across two calls, without a desktop or a model."""

import asyncio

from computer_use.client.host import (
    set_action_handler,
    set_diagnostic_handler,
    set_execution_guard,
    set_observation_handler,
    set_preview_handler,
    set_text_page_handler,
)
from computer_use.session import images
from computer_use_mcp.runtime import Runtime


def test_explicit_tracking_import_and_recheck_across_mcp_calls(monkeypatch):
    monkeypatch.setattr(images, "_delivery_required", images.image_delivery_required())
    first = """
from computer_use.visual.tracking import Candidate, Target, TrackView, Watch
from computer_use_agent.feedback import Feedback

def view(t, ref):
    row = Candidate(key="D17", ref=ref)
    return TrackView("reports", 1, str(t), t, (row,))

watch = Watch.bind(view(0, 26), Target(key="D17"))
feedback = Feedback(watch.scope)
decision = watch.update(view(120, 26))
assert decision.state == "ready" and not decision.rechecked
"""
    second = """
fresh = watch.recheck(decision, view(150, 14))
assert fresh.rechecked and fresh.candidate.key == "D17"
assert feedback.status("download") is None
print(fresh.candidate.ref)
"""

    async def exercise():
        runtime = Runtime(lambda event: None, computer_factory=object)
        try:
            for number, script in enumerate((first, second), 1):
                result = await runtime.execute({"code": script, "executionId": number})
                assert not result.get("isError"), result
            assert any("14" in block.get("text", "") for block in result["content"])
        finally:
            await runtime.close()
            for reset in (
                set_action_handler,
                set_diagnostic_handler,
                set_execution_guard,
                set_observation_handler,
                set_preview_handler,
                set_text_page_handler,
            ):
                reset(None)

    asyncio.run(exercise())
