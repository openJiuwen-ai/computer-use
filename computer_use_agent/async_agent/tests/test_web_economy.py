"""The model sees actionable evidence once, without mutating the original history."""

import asyncio
import json
from unittest.mock import AsyncMock

from computer_use_agent.async_agent.history import History, brief_web, web_state
from computer_use_agent.async_agent.web import WebSession


def message(text, **extra):
    value = dict(snapshotId="a", text=text, title="Example", **extra)
    state = {"界面": {"browser_action": {"status": "ok", "value": value}}, "本轮": "read"}
    return {"role": "user", "content": [{"type": "text", "text": json.dumps(state, ensure_ascii=False)}]}


def test_repeated_snapshots_keep_latest_and_patch_baseline():
    h = History()
    old = message("unused" * 2000)
    h.messages = [old, {"role": "assistant", "content": "fact approved"}]
    assert "unused" not in str(h.request({}, message("updated"))[1])
    assert "unused" in str(h.request({}, message("changes", delivery="patch"))[1])
    assert "unused" in str(old)


def test_post_click_scope():
    async def run():
        web = WebSession()
        web.worker = AsyncMock(borrowed=False)
        key = "b" * 32

        def click(ref):
            return json.dumps({"kind": "click", "target": {"by": "ref", "snapshotId": key, "ref": ref}})

        web.worker.call.return_value = {"status": "error", "reason": "target_obscured",
                                        "obstruction": {"ref": "e3", "snapshotId": key}}
        await web.call(click("e1"))
        web.worker.call.return_value = {"status": "ok", "targetId": "T"}
        await web.call(click("e3"))
        assert web.followup["focusRefs"] == ["e1"]
        web.worker.call.return_value = {"status": "ok", "targetId": "T", "value": {"opensNewTab": True}}
        await web.call(click("e1"))
        assert web.followup == {"kind": "tabs"}
        await web.call('{"kind":"switch","targetId":"U","recordQuery":{"kind":"row","limit":10}}')
        assert web.followup["domWatch"] == "records"
    asyncio.run(run())


def test_tabs_do_not_revive_old_pages_and_review_is_bounded():
    from types import SimpleNamespace

    from computer_use_agent.async_agent.progress import stable
    from computer_use_agent.async_agent.wire import View

    h = History()
    old = message("report" * 3000)
    h.messages = [old, {"role": "assistant", "content": "fact read"}]
    state = {"界面": {"browser_action": {"status": "ok", "value": [{"targetId": "other"}]}}, "本轮": "read"}
    tabs = {"role": "user", "content": [{"type": "text", "text": json.dumps(state, ensure_ascii=False)}]}
    assert "report" not in str(h.request({}, tabs)[1])
    view = View("fast", 1, SimpleNamespace(web={}), [{}, old])
    review = stable(view)
    assert len(str(review.messages)) < 3000
    assert len(str(view.messages)) > 18000


def test_review_tolerates_null_records():
    short = message("summary", records=None)
    assert brief_web(short, web_state(short), review=True) is short
    long = message("x" * 2000, records=None)
    excerpt = brief_web(long, web_state(long), review=True)
    assert len(web_state(excerpt)[1]["text"]) < 1800
    assert len(web_state(long)[1]["text"]) == 2000
