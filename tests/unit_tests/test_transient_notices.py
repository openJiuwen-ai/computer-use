# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Temporary app content is feedback only. Never turn it into an input target."""

import asyncio
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
from computer_use.interaction.read.views import notices
from computer_use.session.capture_options import visual_text_requested
from computer_use.session.interfaces import WindowIdentity


def surface(ref, **changes):
    return dict({
        "window": ref, "surface": "s" + ref, "instance": "i" + ref, "kind": "window",
        "content": {"kind": "unknown"}, "title": "", "node": "root", "accessibility": True,
        "nativeWindow": True, "parentState": "none", "parent": None, "modal": False,
    }, **changes)


MAIN = surface("main", title="Editor", content={"kind": "window"})
TIP = surface("tip", nativeWindow=False)


def directory(*items):
    return {"session": "s", "application": "app", "platform": "macos", "surfaces": (MAIN, *items), "focusedWindow": "main"}


def tree(*nodes):
    return NS(source_tokens=range(len(nodes)), capture=NS(node_view=lambda token, fields: nodes[token]))


def controller(snapshot):
    port = NS(connection=NS(session_identity=1), calls=NS(retired=False))
    reader = NS(reader=NS(read=AsyncMock(return_value=snapshot)), images=NS(window=AsyncMock()))
    return NS(reader=reader, port=port, transport=NS(capabilities={"nativeVisualText"}, session="s"))


def sample(sdk, current, *, view="both", fixed=False, expanded=()):
    request = NS(view=view, explicit_window=fixed)
    plan = NS(principal="main", order=tuple(map(WindowIdentity.of, (MAIN, *expanded))), strict_window=fixed)
    return asyncio.run(notices.collect_notices(sdk, NS(directory=current), current, request, plan))


def test_new_unexpanded_ax_notice_survives_button_resampling_without_rebinding():
    state = tree({"role": "window"}, {"role": "static_text", "control_value": {"value": "文件已被修改"}})
    sdk = controller(state)
    with notices.notice_feedback(notices.baseline(directory())):
        result = sample(sdk, directory(TIP))
        assert len(result) == 1 and "文件已被修改" in str(result[0]) and "AX" in str(result[0])
        assert sample(sdk, directory()) == result
        assert sample(sdk, directory(TIP)) == result
    assert not sample(sdk, directory(TIP))
    sdk.reader.reader.read.assert_awaited_once()
    assert sdk.reader.reader.read.call_args.args[0].root_window == "tip"
    sdk.reader.images.window.assert_not_awaited()


def test_ocr_uses_only_the_new_window_and_never_modifies_the_main_capture_policy(monkeypatch):
    sdk = controller(tree({"role": "window"}))

    async def pixels(target, **options):
        assert target.root_window == "tip" and visual_text_requested()
        return NS(image=object(), scope_changed=False)

    sdk.reader.images.window.side_effect = pixels
    monkeypatch.setattr(notices, "capture_metadata", lambda _: {
        "windowState": {"onScreen": True}, "visualText": {"lines": ({"text": "网络暂时不可用"},)},
    })
    with notices.notice_feedback(notices.baseline(directory())):
        result = sample(sdk, directory(TIP))
        assert "网络暂时不可用" in str(result) and "OCR" in str(result)
        assert not visual_text_requested()
    sdk.reader.images.window.assert_awaited_once()


@pytest.mark.parametrize("case", ["old", "other-app", "other-session", "fixed", "expanded", "named", "modal"])
def test_outside_the_action_scope_never_probes(case):
    sdk = controller(tree())
    current = directory(surface("tip", title="Document" if case == "named" else "", modal=case == "modal"))
    if case == "other-app":
        current["application"] = "different"
    if case == "other-session":
        current["session"] = "different"
    before = current if case == "old" else directory()
    with notices.notice_feedback(notices.baseline(before)):
        assert not sample(sdk, current, fixed=case == "fixed", expanded=(TIP,) if case == "expanded" else ())
    sdk.reader.reader.read.assert_not_awaited()
    sdk.reader.images.window.assert_not_awaited()


def stamp(sequence):
    return {"session": "s", "application": "app", "incarnation": "inc", "token": f"inc:{sequence}"}


def test_vanished_ax_window_uses_created_event_once_only_within_observation_interval():
    sdk = controller(tree())
    before = {**directory(), "appChange": stamp(21)}
    after = {
        **directory(), "appChange": stamp(23),
        "appNotices": [
            {"token": key, "text": message}
            for key, message in (("inc:21", "旧"), ("inc:22", "已保存"), ("inc:22", "已保存"), ("a:2", "其他"))
        ],
    }
    with notices.notice_feedback(notices.baseline(before)):
        result = sample(sdk, after)
        assert len(result) == 1 and "已保存" in str(result[0])
    with notices.notice_feedback(notices.baseline(after)):
        assert not sample(sdk, after)
    sdk.reader.images.window.assert_not_awaited()


def test_tree_only_skips_pixel_fallback_and_list_does_not_become_a_notice():
    sdk = controller(tree({"role": "window"}))
    with notices.notice_feedback(notices.baseline(directory())):
        assert not sample(sdk, directory(TIP), view="tree")
    sdk.reader.reader.read.return_value = tree(
        {"role": "list"}, {"role": "static_text", "name": "列表示例"},
    )
    with notices.notice_feedback(notices.baseline(directory())):
        assert not sample(sdk, directory(TIP))
    sdk.reader.images.window.assert_not_awaited()


def test_ocr_timeout_retains_only_the_captured_app_notice_image(monkeypatch):
    sdk = controller(tree({"role": "window"}))
    sdk.reader.images.window.return_value = NS(image=b"tip")
    monkeypatch.setattr(notices, "capture_metadata", lambda _: {
        "windowState": {"onScreen": True}, "visualText": {"status": "unavailable", "lines": ()},
    })
    with notices.notice_feedback(notices.baseline(directory())):
        assert sample(sdk, directory(TIP))
        assert notices.pending_image() == b"tip"
    assert notices.pending_image() is None
