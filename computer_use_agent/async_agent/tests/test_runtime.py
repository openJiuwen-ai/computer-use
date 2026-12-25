"""Deterministic protocol/concurrency checks. No desktop, network, or key."""

import asyncio
import json
import unittest
from dataclasses import replace
from unittest.mock import patch

import httpx
from fixtures_async import Local, response, stream

from computer_use_agent.async_agent import POLICIES
from computer_use_agent.async_agent.audit import verify
from computer_use_agent.async_agent.common import pack
from computer_use_agent.async_agent.coordination import WORK
from computer_use_agent.async_agent.journal import Journal
from computer_use_agent.async_agent.model import new_trace
from computer_use_agent.async_agent.policy import LINK, SCOPE2
from computer_use_agent.async_agent.runtime import Runtime


def tool(name, **args):
    return response((name, pack(args)))


def state(body):
    return json.loads(body["messages"][-1]["content"])


class Screen(Local):
    sdk_tree = True


class Checks(unittest.IsolatedAsyncioTestCase):
    async def test_reconnect_only_before_headers(self):
        class Broken(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield b'data: {"choices":[{"delta":{"content":"click 1\\n"}}]}\n\n'
                raise httpx.RemoteProtocolError("during stream")

        bodies = []

        async def respond(request):
            bodies.append(request.content)
            if len(bodies) == 1:
                raise httpx.RemoteProtocolError("before headers")
            if len(bodies) == 2:
                return stream("click 1")
            return httpx.Response(200, stream=Broken())

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
            t = new_trace(http, "x")
            rid = t.record(
                "inputs",
                pack({"messages": [{"role": "user", "content": "x"}], "tools": []}),
            )
            sources = [("inputs", (rid,))]
            c = await t.call("consider", sources, limit=None)
            self.assertEqual(bodies[0], bodies[1])
            self.assertEqual(len(c["header_retries"]), 1)
            emitted = []
            with self.assertRaises(httpx.RemoteProtocolError):
                await t.call(
                    "consider",
                    sources,
                    limit=None,
                    publish=lambda _, s: emitted.append(s),
                )
            self.assertEqual(emitted, ["click 1\n"])
            self.assertEqual(len(bodies), 3)

    def runtime(self, answer, device=None, *, hand_back=False, **options):
        self.bodies, self.out = [], []
        self.device = device or Screen()

        async def handle(request):
            body = json.loads(request.content)
            if body["messages"][0]["content"].endswith(WORK):
                self.assertEqual(body["reasoning_effort"], "high")
                return stream("Current evidence")
            if hand_back:
                if not body.get("tools"):
                    return stream("help sync")
                if state(body)["owner"] == "fast":
                    return tool("get_progress")
            self.bodies.append(body)
            if not body.get("tools"):
                self.assertNotIn("PRIVATE-SENTINEL", pack(body))
            return await answer(body)

        http = httpx.AsyncClient(transport=httpx.MockTransport(handle))
        self.addAsyncCleanup(http.aclose)
        return Runtime(
            self.device,
            http,
            Journal(),
            "Select West.",
            asyncio.Event(),
            lambda kind, **data: self.out.append((kind, data)),
            **options,
        )

    async def finish(self, rt):
        result = await asyncio.wait_for(rt.run(), 3)
        self.assertEqual(result["status"], "reported")
        self.assertNotIn("PRIVATE-SENTINEL", pack(rt.t.log))
        self.assertFalse(rt.background)
        self.assertEqual(verify([rt.t.log])["requests"], len(rt.t.log["calls"]))
        for event in rt.t.log["journal"]:
            if event["kind"] == "request":
                self.assertLessEqual(event["data"]["frame"], event["data"]["through"])
                self.assertLess(event["data"]["through"], event["seq"])
        return result

    async def test_main_original_frame_and_native_history(self):
        class Moved(Screen):
            reverse = False

            async def read(self):
                view = await super().read()
                if self.reverse:
                    return replace(
                        view,
                        targets={2: view.targets[1], 1: view.targets[2]},
                        text=view.text.replace("2 button West", "2 button East"),
                    )
                return view

        async def answer(b):
            self.assertEqual(b["reasoning_effort"], "high")
            self.assertTrue({"operate", "recall"} <= {t["function"]["name"] for t in b["tools"]})
            if self.device.sent:
                self.assertIn("PRIVATE-SENTINEL", pack(b))
                self.assertIn("tool_call_id", pack(b))
                return response(text="Done")
            self.device.reverse = True
            await rt.observer.refresh()
            return tool("operate", commands=["click 2"])

        rt = self.runtime(answer, hand_back=True, device=Moved())
        await self.finish(rt)
        self.assertEqual(self.device.sent, ["West"])
        self.assertNotIn("2 button East", pack(self.bodies[0]))

    async def test_shared_fact_source_and_instruction_boundary(self):
        from computer_use_agent.async_agent.coordination import HYBRID

        self.assertIn("更新已有事实或完成判断", HYBRID)
        self.assertIn("必要中间值", HYBRID)
        rt = self.runtime(None)
        await rt.observer.refresh()
        before = rt.view("fast")
        self.assertIn(HYBRID, before.messages[0]["content"])

        def facts(d):
            return [x["data"] for x in json.loads(d.messages[-1]["content"])["history"] if x["kind"] == "fact"]

        def add(d, text):
            return rt.journal.add("fast", "fact", frame=d.frame.seq, through=d.cut, call=0, text=text)

        event = add(before, "fact known")
        self.assertEqual(facts(before), [])
        for role in ("main", "fast", "state"):
            self.assertEqual(facts(rt.view(role)), [event.value])
        rt.stage = rt.journal.add("main", "assignment", instruction="Review", product="").seq
        for role in ("fast", "state"):
            self.assertEqual(facts(rt.view(role)), [event.value])
        rt.user("New request")
        add(before, "fact late")
        for role in ("fast", "state"):
            self.assertEqual(facts(rt.view(role)), [])
        self.assertEqual(len(facts(rt.view("main"))), 2)

    async def test_fact_recorded_before_dispatch_and_reused(self):
        async def answer(b):
            if b.get("tools"):
                return tool("get_progress") if state(b)["owner"] == "fast" else response(text="Done")
            if self.device.sent:
                self.assertIn("fact target West", pack(state(b)["history"]))
                return stream("finish West")
            return stream("fact target West\nclick 2")

        rt = self.runtime(answer)
        await self.finish(rt)
        items = rt.t.log["journal"]
        self.assertLess(
            next(e["seq"] for e in items if e["kind"] == "fact"),
            next(e["seq"] for e in items if e["kind"] == "submitted"),
        )
        self.assertEqual(self.device.sent, ["West"])

    async def test_multiline_finish_releases_exact_stage(self):
        async def answer(body):
            if not body.get("tools"):
                return stream("finish\nDone with this part.\nEvidence.")
            if state(body)["owner"] == "fast":
                return tool("get_progress")
            return response(text="Done")

        rt = self.runtime(answer)
        await self.finish(rt)
        releases = [e for e in rt.t.log["journal"] if e["kind"] == "finish"]
        self.assertEqual([e["data"]["text"] for e in releases], ["Done with this part.\nEvidence."])
        self.assertTrue(rt.new_stage)

    async def test_fast_scout_yields_then_main_operates(self):
        async def answer(b):
            if not b.get("tools"):
                self.assertEqual(b["thinking"]["type"], "disabled")
                return stream("help sync")
            if state(b)["owner"] == "fast":
                self.assertNotIn("2 button West", pack(b))
                return tool("get_progress")
            if not self.device.sent:
                return tool("operate", commands=["click 2"])
            return response(text="Done")

        rt = self.runtime(answer)
        await self.finish(rt)
        self.assertEqual(self.device.sent, ["West"])
        self.assertEqual(len(POLICIES), 1)

    async def test_device_starts_before_stream_finishes(self):
        first = asyncio.Event()

        class Chunks(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield b'data: {"choices":[{"delta":{"content":"click 2\\n"}}]}\n\n'
                await first.wait()
                yield b'data: {"choices":[{"delta":{"content":"click 1"},"finish_reason":"stop"}]}\n\n'

        async def answer(b):
            if b.get("tools"):
                return tool("get_progress") if state(b)["owner"] == "fast" else response(text="Done")
            if self.device.sent:
                return stream("finish Completed.")
            return httpx.Response(200, stream=Chunks())

        rt = self.runtime(answer)
        self.device.first = first
        await self.finish(rt)
        self.assertEqual(self.device.sent, ["West", "East"])

    async def test_worker_and_question_overlap_main_and_fast(self):
        ready, release = asyncio.Event(), asyncio.Event()

        async def answer(b):
            view = state(b)
            if "question" in view:
                if view["question"] == "Status?":
                    self.assertEqual(view["owner"], "fast")
                    return stream("Still working")
                ready.set()
                await release.wait()
                return stream("West")
            if b.get("tools"):
                if not view["workers"]:
                    return tool("spawn", question="What is requested?")
                if "running" in view["workers"].values():
                    return tool("join", worker=next(iter(view["workers"])))
                if view["owner"] == "fast":
                    return tool("get_progress")
                return response(text="All done")
            await release.wait()
            return stream("finish West selected." if self.device.sent else "click 2")

        rt = self.runtime(answer)
        task = asyncio.create_task(self.finish(rt))
        await asyncio.wait_for(ready.wait(), 1)
        rt.user("Status?", question=True)
        async with asyncio.timeout(1):
            while not any(x[0] == "side_answer" for x in self.out):
                await asyncio.sleep(0)
        self.assertFalse(task.done())
        rt.user("Tell me what was selected.")
        release.set()
        await task
        self.assertIn("Tell me what was selected.", pack(self.bodies[-1]))
        self.assertIn("finding", pack(self.bodies[-1]))
        self.assertEqual(self.device.sent, ["West"])

    async def test_outstanding_answer_cannot_close_over_a_new_request(self):
        async def answer(b):
            if len(self.bodies) == 1:
                rt.user("Additional message")
                return response(text="Earlier")
            self.assertIn("Additional message", pack(b))
            return response(text="Latest")

        rt = self.runtime(answer, hand_back=True)
        result = await self.finish(rt)
        self.assertEqual(result["answer"], "Latest")
        self.assertEqual(len(self.bodies), 2)

    async def test_wait_only_handoff_accepts_public_answer_and_audits_origin(self):
        async def answer(body):
            if body.get("tools"):
                await rt.journal.wait(0, {"help", "control"})
                return response(text="Verified")
            return stream("wait 100\nhelp next")

        rt = self.runtime(answer)
        result = await self.finish(rt)
        self.assertEqual(result["answer"], "Verified")
        self.assertEqual(sum(bool(b.get("tools")) for b in self.bodies), 1)
        self.assertEqual(self.device.sent, [])
        receipt = next(e["data"] for e in rt.t.log["journal"] if e["kind"] == "receipt")
        self.assertEqual(receipt["status"], "waited")
        receipt["anchor_ms"] += 1
        with self.assertRaisesRegex(ValueError, "decision clock"):
            verify([rt.t.log])

    async def test_active_control_transfer_is_at_batch_boundary(self):
        proceed = asyncio.Event()

        async def answer(b):
            view = state(b)
            if b.get("tools"):
                if view["owner"] == "fast":
                    proceed.set()
                    return tool("request_control")
                if len(self.device.sent) == 2:
                    return tool("operate", commands=["click 1"])
                return response(text="Done")
            await proceed.wait()
            return stream("click 1\nclick 2")

        rt = self.runtime(answer)
        await self.finish(rt)
        self.assertEqual(self.device.sent, ["East", "West", "East"])
        receipts = [e["actor"] for e in rt.t.log["journal"] if e["kind"] == "receipt"]
        self.assertEqual(receipts, ["fast", "fast", "main"])

    async def test_error_has_actual_request_and_no_replay(self):
        class Unknown(Screen):
            async def issue(self, cmd, target, gate, started):
                self.sent.append(target.label[0])
                raise RuntimeError("No confirmation")

        async def answer(b):
            if not self.device.sent:
                return tool("operate", commands=["click 2", "click 1"])
            for phrase in ("No confirmation", "unknown", "click 2", "not sent"):
                self.assertIn(phrase, pack(b))
            return response(text="Effect uncertain")

        rt = self.runtime(answer, hand_back=True, device=Unknown())
        await self.finish(rt)
        self.assertEqual(self.device.sent, ["West"])

    async def test_model_requested_repeat_is_honored(self):
        async def answer(b):
            if len(self.device.sent) < 2:
                return tool("operate", commands=["click 2"])
            return response(text="Done")

        await self.finish(self.runtime(answer, hand_back=True))
        self.assertEqual(self.device.sent, ["West", "West"])

    async def test_invalid_reference_returned_to_fast(self):
        async def answer(b):
            if b.get("tools"):
                return tool("get_progress") if state(b)["owner"] == "fast" else response(text="Done")
            if self.device.sent:
                return stream("finish Done")
            if "missing reference" in pack(b):
                self.assertIn("click 94", pack(b))
                return stream("click 2")
            return stream("click 94")

        await self.finish(self.runtime(answer))
        self.assertEqual(self.device.sent, ["West"])

    async def test_journal_snapshot_and_late_recall(self):
        journal = Journal()
        source = {"x": 1}
        one = journal.add("user", "user", details=source)
        source["x"] = 2
        later = journal.add("observer", "observation", tree="unseen")
        self.assertEqual(one.value["details"]["x"], 1)
        self.assertEqual(journal.events(one.seq), [one])
        with self.assertRaises(ValueError):
            journal.get(later.seq, one.seq)
        self.assertEqual(await journal.wait(one.seq, {"observation"}), later)

    async def test_new_assignment_after_sync_and_fast_help(self):
        async def answer(body):
            view = state(body)
            if "tools" not in body:
                if not view["assignment"]:
                    return stream("help sync")
                self.assertEqual(view["assignment"]["product"], "exact text")
                return stream("help Which item?")
            if self.device.sent:
                return response(text="Done")
            if any(e["kind"] == "help" for e in view["history"]):
                return tool("operate", commands=["click 2"])
            if view["assignment"]:
                return tool("get_progress")
            return tool("delegate", instruction="Consult on selection", product="exact text")

        rt = self.runtime(answer)
        await self.finish(rt)
        self.assertEqual(self.device.sent, ["West"])
        self.assertIn("Which item?", pack(self.bodies[-1]))

    async def test_voluntary_join_on_both_sides_of_high_response(self):
        for order in (
            "high",
            "fast",
            "changed",
            "question",
            "finished",
            "updated_fact",
            "derived",
        ):
            with self.subTest(order=order):
                await self._check_join(order)

    async def _check_join(self, order):
        started = asyncio.Event()
        ready = asyncio.Event()
        primed = asyncio.Event()
        updates = []

        async def answer(body):
            v = state(body)
            grant = v["assignment"]
            instruction = (grant or {}).get("instruction")
            if not body.get("tools"):
                if not grant:
                    return stream("help sync")
                if instruction == "read":
                    source = next(e["seq"] for e in v["history"] if e["kind"] == "assignment")
                    started.set()
                    await ready.wait()
                    if order == "high":
                        await rt.journal.wait(source, {"assignment"})
                    if order == "question":
                        return stream("help What should I select?")
                    if order == "finished":
                        return stream("finish Reviewed")
                    if order in ("updated_fact", "derived"):
                        return stream("fact a correction\nhelp next")
                    return stream("help next")
                self.assertEqual(instruction, "select West")
                if order == "derived":
                    self.assertIn("fact a correction", pack(v["history"]))
                return stream("finish done" if self.device.sent else "click 2")
            if instruction == "read":
                await started.wait()
                if order in ("updated_fact", "derived") and not primed.is_set():
                    # The next Main snapshot will include the Fast request.
                    primed.set()
                    return tool("recall", event=v["current"]["event"])
                first = next(e for e in rt.journal.events(rt.journal.cut) if e.kind == "assignment")
                ready.set()
                if order != "high":
                    await rt.journal.wait(first.seq, {"finish", "sync", "help"})
                if order == "changed":
                    rt.user("Leave the selection unchanged.")
                updates.append(1)
                return tool("update_assignment", instruction="select West")
            if instruction == "select West":
                return tool("get_progress")
            if not any(e["kind"] == "assignment" for e in v["history"]):
                return tool("delegate", instruction="read")
            return response(text="Done")

        with patch.object(Runtime, "guidance", SCOPE2 if order == "updated_fact" else LINK):
            rt = self.runtime(answer)
            rt.guidance = Runtime.guidance
        await self.finish(rt)
        self.assertEqual(updates, [1])
        join = order in ("fast", "high", "derived")
        self.assertEqual(self.device.sent, ["West"] if join else [])
        self.assertEqual(sum(x["kind"] == "joined" for x in rt.t.log["journal"]), int(join))

    async def test_concurrent_finish_does_not_restart_stage(self):
        async def answer(body):
            if not body.get("tools"):
                return stream("finish Current page inspected.")
            if state(body)["owner"] == "fast":
                await rt.journal.wait(0, {"finish"})
                return tool("delegate", instruction="Inspect current view.")
            self.assertIn("No assignment applied", pack(body))
            return response(text="Done")

        rt = self.runtime(answer)
        await self.finish(rt)
        self.assertFalse(self.device.sent)
        self.assertFalse(any(e["kind"] == "assignment" for e in rt.t.log["journal"]))

    async def test_different_futures_have_identical_first_requests(self):
        async def trial(suffix):
            class Future(Screen):
                async def read(self):
                    view = await super().read()
                    if self.sent:
                        return replace(view, text=view.text.replace("text West", "text " + suffix))
                    return view

            async def answer(body):
                if not self.device.sent:
                    return tool("operate", commands=["click 2"])
                return response(text="Done")

            rt = self.runtime(answer, hand_back=True, device=Future())
            await self.finish(rt)
            log = rt.t.log
            main = [
                c
                for c in log["calls"]
                if c["actor"] == "main"
                and json.loads(json.loads(c["body"])["messages"][-1]["content"])["owner"] == "main"
            ]
            result = [c["body"] for c in main]
            main[0]["body"] = result[1]
            with self.assertRaisesRegex(ValueError, "Public request differs"):
                verify([log])
            return result

        a, b = await trial("Value_A"), await trial("Value_B")
        self.assertEqual(a[0], b[0])
        self.assertNotEqual(a[1], b[1])
        self.assertNotIn("Value_A", a[0])
        self.assertIn("Value_A", a[1])

    async def test_recall_uses_only_captured_observation(self):
        async def answer(body):
            if len(self.bodies) == 1:
                return tool("recall", event=state(body)["current"]["event"])
            if len(self.bodies) == 2:
                evidence = json.loads(next(m["content"] for m in reversed(body["messages"]) if m["role"] == "tool"))[
                    "evidence"
                ]
                self.assertIn("button West", evidence["tree"])
                self.assertNotIn("2 button", evidence["tree"])
                return tool("recall", event=9999)
            self.assertIn("visible prefix", pack(body))
            return response(text="Done")

        await self.finish(self.runtime(answer, hand_back=True))

    async def test_observer_keeps_reading_while_main_thinks(self):
        updated = asyncio.Event()

        class Changing(Screen):
            count = 0

            async def read(self):
                self.count += 1
                if self.count == 2:
                    self.selected = "West"
                    updated.set()
                return await super().read()

        async def answer(body):
            if len(self.bodies) == 1:
                await updated.wait()
                return tool("recall", event=state(body)["current"]["event"])
            self.assertIn("text West", state(body)["current"]["tree"])
            return response(text="Done")

        await self.finish(self.runtime(answer, hand_back=True, device=Changing(), period=0.001))
        self.assertGreaterEqual(self.device.count, 2)

    async def test_two_analysts_run_independently(self):
        first, second = asyncio.Event(), asyncio.Event()

        async def answer(body):
            view = state(body)
            if "question" in view:
                if view["question"] == "Read the visible names.":
                    first.set()
                    await second.wait()
                else:
                    await first.wait()
                    second.set()
                return stream("Observed")
            if "tools" not in body:
                return stream("help sync")
            workers = view["workers"]
            if not workers:
                return tool("spawn", question="Read the visible names.")
            if len(workers) == 1:
                return tool("spawn", question="Read current selection.")
            if "running" in workers.values():
                return tool("join", worker=next(k for k, v in workers.items() if v == "running"))
            return response(text="Ready")

        rt = self.runtime(answer)
        await self.finish(rt)
        self.assertEqual(sum(e["kind"] == "finding" for e in rt.t.log["journal"]), 2)

    async def test_stop_during_explicit_wait_is_responsive(self):
        async def answer(body):
            return tool("operate", commands=["wait 60000", "click 2"])

        rt = self.runtime(answer, hand_back=True)
        task = asyncio.create_task(rt.run())
        async with asyncio.timeout(1):
            while not rt.actions.lock.locked():
                await asyncio.sleep(0)
            await asyncio.sleep(0)
            rt.stop.set()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertFalse(self.device.sent)


class WorkTests(unittest.TestCase):
    def test_lines_are_separate_from_device_commands(self):
        from computer_use_agent.async_agent.runtime import Lines

        facts = []
        lines = Lines(facts.append)
        lines.publish(0, "fa")
        lines.publish(1, "ct a=3\nclick 4\nfinish selected")
        lines.close(True)
        self.assertEqual(facts, ["fact a=3"])
        self.assertEqual(lines.pending.get_nowait(), "click 4")
        self.assertIsNone(lines.pending.get_nowait())
        self.assertEqual(lines.report, "finish selected")

    def test_stream_cut_and_previous_record(self):
        from types import SimpleNamespace

        from computer_use_agent.async_agent.coordination import Publication, work_notes

        j = Journal()
        j.add("user", "user", text="select")

        def snapshot():
            return work_notes(j.events(j.cut), 1, j.turn)

        def publish(cid):
            return Publication(j, SimpleNamespace(cut=j.cut, frame=SimpleNamespace(seq=j.cut)), cid)

        a = publish(1)
        a.publish(0, "first")
        self.assertEqual(snapshot(), {})
        a.finish()
        b = publish(2)
        b.publish(1, "ab")
        self.assertNotIn("partial", snapshot())
        b.publish(2, "c\nnot complete")
        saved = snapshot()
        self.assertEqual(saved["complete"]["text"], "first")
        self.assertEqual(saved["partial"]["text"], "abc")
        b.finish()
        self.assertEqual(snapshot()["complete"]["text"], "abc\nnot complete")
        self.assertNotIn("partial", snapshot())
        self.assertEqual(saved["partial"]["text"], "abc")
        c = publish(3)
        c.publish(1, "another\n")
        j.add("state", "error", call=3, reason="transport")
        self.assertNotIn("partial", snapshot())
        self.assertIn("complete", snapshot())
        d = publish(4)
        j.add("user", "user", text="changed")
        d.publish(1, "out of date\n")
        d.finish()
        self.assertEqual(snapshot(), {})
