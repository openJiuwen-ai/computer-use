"""The loading grace belongs to possible page loads. Untimed input stays untouched."""

import unittest

from computer_use_agent.async_agent.commands import read_action
from computer_use_agent.async_agent.replies import output_lines
from computer_use_agent.async_agent.stability import Stability
from computer_use_agent.async_agent.wait import loading_guard, local_input


class TestLoadingGuard(unittest.TestCase):
    def test_page_keys_remain_local_after_reply_normalization(self):
        for key in (
            "Page_Up",
            "Page_Down",
            "Page+Down",
            "page up",
            "Page-Up",
            "pageup",
            "pagedown",
            "pgup",
            "pgdn",
            "pgdown",
        ):
            with self.subTest(key=key):
                (line,) = output_lines("key " + key)
                self.assertTrue(local_input(read_action(line, None)))
        for key in ("page_up", "page_down"):
            self.assertTrue(local_input(read_action("key " + key, None)))
        for key in ("ctrl+page_down", "shift+pageup", "enter"):
            self.assertFalse(local_input(read_action("key " + key, None)))

    def test_native_and_ambiguous(self):
        click = [{"op": "click", "ref": 7}]
        native = {"tree": "0 window\n7 button Select"}
        self.assertFalse(loading_guard(native, click))
        self.assertTrue(loading_guard({}, click))
        self.assertTrue(loading_guard(native, []))
        self.assertTrue(loading_guard(native, [{"op": "open"}]))
        self.assertTrue(loading_guard({"tree": "Region: 3 web area Documentation\n7 link Articles"}, click))
        self.assertTrue(loading_guard({"tree": "3 document Main\n7 button Submit"}, click))

    def test_no_grace_does_not_skip_quiet_or_unchanged(self):
        state = Stability(0, guard=False)
        state.earliest = 1000
        state.motion = 100
        state.displaced = True
        state.confirmed = 249
        self.assertIsNone(state.result(300))
        state.confirmed = 250
        self.assertEqual(state.result(300), "settled")
        state.guard = True
        self.assertIsNone(state.result(300))
        state.guard = False
        state.displaced = False
        self.assertIsNone(state.result(439))
        self.assertEqual(state.result(440), "unknown")

    def test_idle_deadlines_do_not_restart(self):
        for guard, local, deadline in [(False, False, 440), (True, True, 440), (True, False, 900)]:
            timer = Stability(300, local=local, guard=guard)
            self.assertIsNone(timer.result(300 + deadline - 1))
            self.assertEqual(timer.result(300 + deadline), "unknown")

    def test_transition_has_one_shared_deadline(self):
        for guard in (False, True):
            timer = Stability(79.09, guard=guard)
            timer.displaced = True
            timer.motion = timer.confirmed = 1070
            self.assertIsNone(timer.result(1079))
            self.assertEqual(timer.result(1079.09), "limit")

    def test_missing_or_embedded(self):
        click = [{"op": "click", "ref": 1}]
        self.assertTrue(loading_guard({"tree": None}, click))
        self.assertTrue(loading_guard({"tree": "Region: 3 document Main"}, click))
        self.assertTrue(loading_guard({"tree": "0 window", "accessibility": "unavailable"}, click))
