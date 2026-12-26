# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A real CDP click with a simulated lost response must not be sent again."""

import re

from computer_use.browser import BrowserSession

from .test_direct_driver_chrome import RESULT, local_url  # noqa: F401


def _button(view):
    return {
        "by": "ref",
        "ref": re.search(r"\[(e\d+)\] button Blue", view["text"])[1],
        "snapshotId": view["snapshotId"],
    }


def test_missing_reply_after_release_blocks_a_repeat_even_after_reload(local_url, monkeypatch):  # noqa: F811
    with BrowserSession(headless=True, backend="cdp") as sdk:
        navigation = {"kind": "navigate", "url": local_url}
        assert sdk.perform(navigation, timeout_ms=30000)["status"] == "ok"
        before = sdk.perform({"kind": "snapshot"})["value"]
        run = sdk._computer._executor.run
        send = sdk._adapter._tab.session.send
        events = []

        async def lose_reply(method, params=None):
            result = await send(method, params)
            if method == "Input.dispatchMouseEvent":
                events.append(params["type"])
            if method == "Runtime.releaseObject" and events == ["mousePressed", "mouseReleased"]:
                raise RuntimeError("Lost post-click acknowledgement")
            return result

        with monkeypatch.context() as patch:
            patch.setattr(sdk._adapter._tab.session, "send", lose_reply)
            first = sdk.perform({"kind": "click", "target": _button(before), "actionId": "first"})
        assert first["status"] == "unknown" and first["reason"] == "browser_error", first
        assert first["attempts"][-1]["dispatch"] == "dispatched" and first["writesBlocked"]
        assert events == ["mousePressed", "mouseReleased"]
        # The page handled the click despite the error. Simulate an independent reload by the user.
        assert sdk.perform({"kind": "locate", "target": RESULT})["value"]["text"] == "stray"
        reload_result = run(lambda: sdk._adapter.perform(navigation, timeout_ms=10000, checkpoint=lambda: None))
        assert reload_result["status"] == "ok"
        after = sdk.perform({"kind": "snapshot"})["value"]
        assert after["documentId"] != before["documentId"] and after["targetId"] == before["targetId"]
        replay = sdk.perform({"kind": "click", "target": _button(after), "actionId": "retry"})
        assert replay["reason"] == "unresolved_write" and replay["attempts"] == []
        assert sdk.perform({"kind": "locate", "target": RESULT})["value"]["text"] == "None"
