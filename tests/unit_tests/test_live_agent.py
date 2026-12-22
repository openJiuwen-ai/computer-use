# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
from types import SimpleNamespace


def test_prompt_disambiguates_bare_ids_from_model_json_default():
    import io

    from PIL import Image

    from computer_use_agent.live.agent import messages

    image = io.BytesIO()
    Image.new("RGB", (24, 24)).save(image, format="PNG")
    prompt = messages("继续", SimpleNamespace(png=image.getvalue()), {}, ["一个选项"])
    assert "禁止 JSON" in prompt[0]["content"]


def test_do_not_execute_truncated_number_or_reply():
    from computer_use_agent.live.agent import lines

    assert list(lines(["1", "2\n", "4"], {"finish_reason": "length"})) == ["12"]
    assert list(lines(["1", "2\n", "4"], {"finish_reason": "stop"})) == ["12", "4"]


def test_no_click_if_screen_changes_after_status_notification():
    import threading
    from unittest.mock import Mock

    import pytest

    from computer_use_agent.live.agent import LiveAgent, Replan
    from computer_use_agent.live.window import Control

    window = Mock()
    window.controls = {"next": Control("next", 1, (0, 0, 20, 20), False)}
    picture = SimpleNamespace(digest="stable", number=1)
    window.frames.current.return_value = picture
    agent = LiveAgent(None, window, threading.Event(), {"actions": []}, lambda _: setattr(picture, "digest", "changed"))
    agent.expected = "stable"
    with pytest.raises(Replan):
        agent.click("next")
    window.click.assert_not_called()


def test_revision_will_not_resume_a_cancelled_plan_when_pixels_return():
    import threading

    from computer_use_agent.live.agent import Revision

    frames = SimpleNamespace(latest=SimpleNamespace(digest="current"))
    agent = SimpleNamespace(cancel=threading.Event(), win=SimpleNamespace(frames=frames), expected="current")
    revision = Revision(agent)
    assert not revision.is_set()
    frames.latest.digest = "other"
    assert revision.is_set()
    frames.latest.digest = "current"
    assert revision.is_set()


def test_complete_line_can_be_used_while_decoding():
    from computer_use_agent.live.agent import lines

    seen = []

    def chunks():
        yield "1"
        yield "2\n3"
        seen.append(True)
        yield "4"

    actions = lines(chunks(), {"finish_reason": "stop"})
    assert next(actions) == "12" and not seen
    assert list(actions) == ["34"]


def test_cancel_or_duplicate_during_click_never_replays():
    import threading
    from unittest.mock import Mock

    import pytest

    from computer_use_agent.live.agent import LiveAgent, Replan
    from computer_use_agent.live.window import Control

    window = Mock()
    window.controls = {"next": Control("next", 1, (0, 0, 20, 20), False)}
    window.frames.current.return_value = SimpleNamespace(digest="stable", number=1)
    event = threading.Event()
    agent = LiveAgent(None, window, event, {"actions": []})
    agent.expected = "stable"

    def click(*_):
        event.set()
        return SimpleNamespace(status="dispatched", detail="delivered")

    window.click.side_effect = click
    with pytest.raises(InterruptedError):
        agent.click("next")
    assert agent.trace["actions"][0]["status"] == "dispatched"
    event.clear()
    with pytest.raises(Replan):
        agent.click("next")
    assert window.click.call_count == 1


def test_overlap_starts_planning_but_gates_new_write_on_matching_observation():
    import io
    import threading
    from unittest.mock import Mock

    import pytest
    from PIL import Image

    from computer_use_agent.live.agent import LiveAgent, Replan
    from computer_use_agent.live.window import Control

    ready = threading.Event()
    png = io.BytesIO()
    Image.new("RGB", (20, 20)).save(png, format="PNG")
    sample = SimpleNamespace(number=2, digest="old", png=png.getvalue())
    window = Mock()
    window.frames.current.return_value = sample
    window.controls = {"next": Control("next", 1, (0, 0, 20, 20), False)}

    def update():
        assert ready.wait(timeout=2)
        return SimpleNamespace(digest="new")

    def generate(*args, **kwargs):
        ready.set()
        yield "1\n"

    window.refresh.side_effect = update
    trace = {"calls": [], "actions": [], "reads": []}
    agent = LiveAgent(SimpleNamespace(stream=generate), window, threading.Event(), trace)
    agent.expected = "old"
    with pytest.raises(Replan, match="窗口内容"):
        agent._decide("next", True)
    window.click.assert_not_called()
    assert trace["reads"] and trace["calls"]


def test_full_plan_covers_actions_even_when_result_already_visible():
    from unittest.mock import patch

    from computer_use_agent.live.agent import messages

    with patch("computer_use_agent.live.agent.encode_jpeg", return_value=b"frame"):
        prompt = messages("打开并查看", SimpleNamespace(png=b""), {}, [])
    rules = prompt[0]["content"]
    assert "包括最后一个动作" in rules
    assert "需要观察后再决定时停止输出" in rules
    assert "点击后不能在本次回复中报告完成" in rules


def test_momentary_button_requires_change_in_bound_output():
    from threading import Event
    from unittest.mock import Mock

    import pytest

    from computer_use_agent.live.agent import LiveAgent, Replan
    from computer_use_agent.live.window import Control

    key, display = (2, 20, 15, 40), (0, 0, 100, 15)
    win = Mock()
    win.controls = {"next": Control("next", 1, key, False, feedback=display)}
    before = Mock(number=1, digest="old")
    after = Mock(number=2, digest="new", at=0.2)
    for changed in (display, key):
        before.matches.side_effect = lambda other, box, area=changed: box != area
        win.frames.current.side_effect = [before, before, after, after]
        agent = LiveAgent(None, win, Event(), {"actions": []})
        agent.expected = "old"
        if changed == key:
            with pytest.raises(Replan):
                agent.click("next")
        else:
            agent.click("next")
        win.origin.matches.assert_called_with(before, key)
        before.matches.assert_called_with(after, display)
