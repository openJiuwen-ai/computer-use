"""Local contract tests. No live session, network, keyboard, or pointer."""

from __future__ import annotations

import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

from computer_use import ClickOption, Frame
from PIL import Image

from interface_adapter.realtime_interface import Action, Runtime, parse
from interface_adapter.realtime_interface.desktop import Screen
from interface_adapter.realtime_interface.protocol import lines

MODULE = "interface_adapter.realtime_interface"
SENT = SimpleNamespace(status="dispatched", detail="input accepted", impact="native progress")


def pixels(seq, *, origin=(-8.0, 10.0), confirmed=None):
    now = time.time()
    return Frame(
        str(seq),
        now,
        now if confirmed is None else confirmed,
        True,
        "desktop",
        0,
        0,
        8,
        4,
        origin,
        (2.0, 1.0),
        (),
        bytes([0, 0, 255, 255]) * 32,
    )


def connection():
    client = MagicMock()
    client.__enter__.return_value = client
    for method in ("click", "press_key", "paste", "type_text", "drag", "scroll"):
        getattr(client, method).return_value = SENT
    return client


@contextmanager
def rig(mode="hybrid", **options):
    def latest(**_options):
        return pixels(1)

    writer, reader, camera = connection(), connection(), connection()
    clients = [writer]
    if mode != "image":
        clients.append(reader)
    if mode != "ax":
        clients.append(camera)
    reader.list_apps.return_value = [SimpleNamespace(display_name="A", is_running=True, visible_window_count=1)]
    window = SimpleNamespace(app_is_foreground=True, app_id=7)
    reader.list_windows.return_value.windows = (window,)
    reader.app.return_value.read.return_value.text = "Window 1\nTree: full\n0 button Test"
    camera.watch.return_value.latest.side_effect = latest
    options.setdefault("interval", 60)
    options.setdefault("action_gap", 0)
    with patch(MODULE + ".desktop.Computer", side_effect=clients) as factory:
        runtime = Runtime(mode, max_side=4, **options)
        yield runtime, writer, reader, camera
        if factory.call_count != len(clients):
            raise AssertionError(f"Expected {len(clients)} SDK connections, got {factory.call_count}")
        factory.assert_has_calls([call(allow_global_input=True, input_mode="foreground")] * len(clients))
        for client in clients:
            client.__exit__.assert_called_once()


class ProtocolTests(unittest.TestCase):
    def test_default_page_count_is_float(self):
        self.assertIsInstance(Action("scroll", direction="down").pages, float)
        self.assertEqual(parse("scroll down"), Action("scroll", direction="down"))

    def test_text_deltas_and_data(self):
        self.assertEqual(
            list(lines(["ty", 'pe "A\\nB"\r', "\nkey enter\n\nke", "y tab"])), ['type "A\\nB"', "key enter", "key tab"]
        )
        self.assertEqual(parse('type " A\\nB "').text, " A\nB ")
        self.assertEqual(parse("type 北京 站").text, "北京 站")
        self.assertEqual(parse("key cmd + a").text, "cmd+a")
        self.assertEqual(parse("click 0").ref, 0)
        self.assertEqual(parse("click_xy 1 2"), parse("click 1 2"))
        self.assertEqual(parse("scroll 0 left pages=0.5").pages, 0.5)
        self.assertEqual(parse("scroll down 3").pages, 3)
        self.assertEqual(parse("drag 0 1 2 3").end, (2, 3))

    def test_malformed_is_not_an_action(self):
        for line in (
            "",
            "think",
            "click_xy 12",
            "click 1 2 3",
            "key X\nkey Y",
            'type "truncated',
            "scroll down nan",
            "scroll -1 down",
            "drag 1 2",
            "click 2.0",
        ):
            with self.subTest(line=line), self.assertRaises(ValueError):
                parse(line)


class DesktopTests(unittest.TestCase):
    def test_old_ax_session_survives_foreground_switch(self):
        with rig("ax", interval=0.01) as (rt, _, reader, _):
            first, second = MagicMock(), MagicMock()
            first.read.return_value.text = "0 button A"
            second.read.return_value.text = "0 button B"
            reader.app.side_effect = [first] + [second] * 100
            with rt:
                old = rt.observe(timeout=2)
                self.assertEqual(rt.observe(after=old, timeout=2).text, "0 button B")
                receipt = rt.execute("double 0", frame=old)
                self.assertTrue(receipt.ok)
                first.read.return_value.read_details.assert_called_once_with(element=0, length=1)
                first.element.assert_called_once_with(0)
                second.element.assert_not_called()
                reader.click.assert_called_once_with(ClickOption(count=2), target=first.element.return_value)
                self.assertEqual(receipt.frame_id, old.id)

    def test_missing_reference_does_not_use_later_frame(self):
        with rig("ax") as (rt, _, reader, _), rt:
            old = rt.observe(timeout=2)
            reader.app.return_value.read.return_value.read_details.side_effect = ValueError("Absent from original")
            r = rt.execute("click 99", frame=old)
            self.assertEqual((r.dispatch_ns, r.effect, r.detail), (None, "none", "Absent from original"))
            reader.app.return_value.element.assert_not_called()
            reader.click.assert_not_called()

    def test_image_binding_and_coordinates(self):
        with rig("image", interval=0.01) as (rt, writer, _, camera):
            camera.watch.return_value.latest.side_effect = [pixels(1)] + [pixels(2, origin=(50, 100))] * 100
            with rt:
                old = rt.observe(timeout=2)
                self.assertEqual(Image.open(BytesIO(old.image.jpeg)).size, (4, 2))
                self.assertEqual(old.image.frame.pixels, b"")
                self.assertEqual(rt.observe(after=old, timeout=2).image.frame.origin, (50, 100))
                results = rt.execute_stream(["right_click 3 1\nscroll down 3\ndrag 0 0 3 1\nclick 4 0"], frame=old)
                writer.click.assert_called_once_with(ClickOption(button="right"), at=(-5.0, 12.0))
                writer.scroll.assert_called_once_with("down", at=(-6.0, 12.0), pages=3)
                writer.drag.assert_called_once_with((-8.0, 10.0), (-5.0, 12.0))
                self.assertIn("outside", results[-1].detail)
                self.assertIsNone(results[-1].dispatch_ns)

    def test_hybrid_survives_one_unavailable_channel(self):
        with rig() as (rt, writer, reader, _):
            reader.list_apps.side_effect = RuntimeError("AX unavailable")
            with rt:
                obs = rt.observe(timeout=2)
                self.assertIn("AX unavailable", obs.issues[0])
                self.assertFalse(rt.execute("click 0", frame=obs).ok)
                self.assertTrue(rt.execute("click 0 0", frame=obs).ok)
                writer.click.assert_called_once()
        with rig() as (rt, _, reader, camera):
            camera.watch.side_effect = RuntimeError("No stream")
            with rt:
                obs = rt.observe(timeout=2)
                self.assertIn("No stream", obs.issues[0])
                self.assertIsNone(obs.image)
                self.assertTrue(rt.execute("click 0", frame=obs).ok)
                reader.click.assert_called_once()

    def test_confirmation_advances_on_unchanged_pixels(self):
        camera = connection()
        slot = pixels(2, confirmed=20)
        camera.watch.return_value.latest.side_effect = [slot, slot, replace(slot, confirmed_at=24)]
        screen = Screen(camera, 4)
        old = screen.read(20)
        new = screen.read(23)
        self.assertIs(new.jpeg, old.jpeg)
        self.assertEqual(new.frame.confirmed_at, 24)
        screen.close()

    def test_stalled_ring_is_reopened_once_and_stale_frame_is_not_returned(self):
        camera = connection()
        camera.watch.return_value.latest.return_value = pixels(2, confirmed=10)
        screen = Screen(camera, 4)
        with self.assertRaisesRegex(RuntimeError, "confirmed"):
            screen.read(20)
        self.assertEqual(camera.watch.call_count, 2)
        self.assertIsNone(screen.stream)


class RuntimeTests(unittest.TestCase):
    def test_sampling_and_action_intervals(self):
        for value in (0, -1, float("nan"), float("inf")):
            with self.subTest(interval=value), self.assertRaisesRegex(ValueError, "interval"):
                Runtime(interval=value)
        for value in (-1, float("nan"), float("inf")):
            with self.subTest(action_gap=value), self.assertRaisesRegex(ValueError, "gap"):
                Runtime(action_gap=value)

    def test_observe_rejects_foreign_frames_and_receipts(self):
        with rig("ax") as (source, _, _, _), source:
            frame = source.observe(timeout=2)
            receipt = source.execute("key a", frame=frame)
        with rig("ax") as (other, _, _, _), other:
            for reference in (frame, receipt):
                with self.assertRaisesRegex(ValueError, "another runtime"):
                    other.observe(after=reference, timeout=0)

    def test_stream_starts_before_next_delta_and_keeps_one_decision_frame(self):
        with rig(action_gap=0.01) as (rt, writer, _, _), rt:
            obs = rt.observe(timeout=2)

            def chunks():
                yield "ty"
                writer.type_text.assert_not_called()
                yield "pe 北京站\nke"
                writer.type_text.assert_called_once_with("北京站")
                yield 'y enter\ntype "one\\nkey tab"'

            receipts = rt.execute_stream(chunks(), frame=obs)
            self.assertEqual([r.frame_id for r in receipts], [obs.id] * 3)
            writer.press_key.assert_called_once_with("enter")
            writer.paste.assert_called_once_with("one\nkey tab")
            self.assertGreaterEqual(receipts[1].dispatch_ns - receipts[0].finished_ns, 9_000_000)
            newer = rt.observe(after=receipts[-1], timeout=2)
            self.assertGreaterEqual(newer.started_ns, receipts[-1].finished_ns)
            self.assertEqual([e.receipt for e in rt.events_since() if e.kind == "receipt"], list(receipts))

    def test_complete_command_batch_and_open_receipt(self):
        with rig("image") as (rt, writer, _, _), rt:
            frame = rt.observe(timeout=2)
            writer.app.return_value.read.return_value.preparation = {"foreground": True}
            results = rt.execute_batch(['open "Example App"', 'type "keep spaces  "', "key tab"], frame=frame)
            self.assertEqual([r.status for r in results], ["requested", "dispatched", "dispatched"])
            writer.app.assert_called_once_with("Example App")
            writer.type_text.assert_called_once_with("keep spaces  ")
            with self.assertRaises(TypeError):
                rt.execute_batch("key a", frame=frame)
            self.assertEqual(rt.execute_stream([], frame=frame), ())

    def test_failure_exposes_partial_effect_and_no_replay(self):
        with rig("ax") as (rt, writer, _, _), rt:
            error = RuntimeError("lost connection")
            error.effect, error.code, error.impact = "partial", "transport", "3 events"
            writer.press_key.side_effect = error
            frame = rt.observe(timeout=2)
            first, failed = rt.execute_stream(["type a\nkey enter\nkey tab\n"], frame=frame)
            self.assertEqual((first.status, first.impact), ("dispatched", "native progress"))
            self.assertEqual(
                (failed.code, failed.detail, failed.effect, failed.impact),
                ("transport", "lost connection", "partial", "3 events"),
            )
            self.assertEqual(failed.request, "key enter")
            writer.press_key.assert_called_once_with("enter")
            self.assertGreater(rt.observe(timeout=2).id, frame.id)

    def test_source_failure_does_not_send_partial_tail(self):
        def broken():
            yield "key a\ntype some"
            raise ConnectionError("stream lost")

        with rig("ax") as (rt, writer, _, _), rt:
            with self.assertRaises(ConnectionError):
                rt.execute_stream(broken(), frame=rt.observe(timeout=2))
            writer.press_key.assert_called_once_with("a")
            writer.type_text.assert_not_called()
            self.assertEqual([e.request for e in rt.events_since() if e.receipt], ["key a"])

    def test_crossed_capture_cannot_be_used_as_feedback(self):
        entered, release = threading.Event(), threading.Event()
        with rig("ax", interval=0.01) as (rt, _, reader, _):
            n = 0

            def capture(**kwargs):
                nonlocal n
                n += 1
                if n == 2:
                    entered.set()
                    release.wait(2)
                return SimpleNamespace(text=str(n))

            reader.app.return_value.read.side_effect = capture
            with rt:
                old = rt.observe(timeout=2)
                self.assertTrue(entered.wait(2))
                r = rt.execute("key tab", frame=old)
                release.set()
                new = rt.observe(after=r, timeout=2)
                self.assertGreaterEqual(int(new.text), 3)
                self.assertIn("crossed", [e.kind for e in rt.events_since()])

    def test_batches_do_not_interleave(self):
        entered, release = threading.Event(), threading.Event()
        with rig("ax", interval=0.01) as (rt, writer, _, _), rt, ThreadPoolExecutor(2) as pool:
            frame = rt.observe(timeout=2)

            def batch():
                yield "key a\n"
                entered.set()
                release.wait(2)
                yield "key b"

            left = pool.submit(rt.execute_stream, batch(), frame=frame)
            self.assertTrue(entered.wait(2))
            right = pool.submit(rt.execute, "key c", frame=frame)
            self.assertGreater(rt.observe(after=frame, timeout=2).id, frame.id)
            release.set()
            self.assertTrue(right.result(timeout=2).ok)
            self.assertEqual(len(left.result(timeout=2)), 2)
            self.assertEqual(writer.press_key.call_args_list, [call("a"), call("b"), call("c")])

    def test_observation_history_does_not_replace_decision_binding(self):
        with rig("ax", frame_history=2) as (rt, _, reader, _), rt:
            original = rt.observe(timeout=2)
            a = rt.execute("key a", frame=original)
            middle = rt.observe(after=a, timeout=2)
            b = rt.execute("key b", frame=middle)
            latest = rt.observe(after=b, timeout=2)
            self.assertEqual(rt.frames_since(), (middle, latest))
            self.assertEqual(rt.frames_since(middle.id), (latest,))
            self.assertEqual(rt.execute("click 0", frame=original).frame_id, original.id)
            reader.click.assert_called_once()

    def test_capture_error_is_not_silently_replaced_by_old_state(self):
        with rig("ax") as (rt, _, reader, _), rt:
            first = rt.observe(timeout=2)
            reader.list_windows.side_effect = RuntimeError("unavailable")
            r = rt.execute("key a", frame=first)
            with self.assertRaisesRegex(RuntimeError, "unavailable"):
                rt.observe(after=r, timeout=2)
            self.assertEqual(rt.events_since()[-1].kind, "capture_error")

    def test_close_wakes_waiter_without_waiting_for_network(self):
        with rig("ax") as (rt, writer, _, _), rt, ThreadPoolExecutor(2) as pool:
            first = rt.observe(timeout=2)
            started, resume = threading.Event(), threading.Event()

            def source():
                yield "key a\n"
                started.set()
                resume.wait(2)
                yield "key b\n"

            sending = pool.submit(rt.execute_stream, source(), frame=first)
            self.assertTrue(started.wait(2))
            frame = rt.observe(timeout=2)
            waiter = pool.submit(rt.observe, after=frame, timeout=3)
            rt.close()
            resume.set()
            with self.assertRaises(RuntimeError):
                waiter.result(timeout=1)
            with self.assertRaises(RuntimeError):
                sending.result(timeout=1)
            writer.press_key.assert_called_once_with("a")

    def test_ownership_history_and_timeout(self):
        with rig("ax", history=3) as (rt, _, _, _), rt:
            frame = rt.observe(timeout=2)
            with self.assertRaises(TimeoutError):
                rt.observe(after=frame, timeout=0)
            with self.assertRaises(ValueError):
                rt.execute("key a", frame=replace(frame, _owner=object()))
            r = rt.execute("key a", frame=frame)
            rt.observe(after=r, timeout=2)
            events = rt.events_since()
            self.assertEqual(len(events), 3)
            self.assertEqual(rt.events_since(events[-2].seq), (events[-1],))
        with self.assertRaises(RuntimeError):
            rt.execute("key b", frame=frame)
