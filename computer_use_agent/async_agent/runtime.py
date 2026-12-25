"""Concurrent agents, one physical foreground, one append-only timeline."""

from __future__ import annotations

import asyncio
import json

from . import DEFAULT_FAST_EFFORT, DEFAULT_FAST_TARGETING, FORMAT_VERSION, fast_protocol_for
from .commands import commands as device_commands
from .common import error, pack
from .coordination import Publication
from .device import Actions, Observer
from .fast_chat import MODES, FastChat, Uploads
from .fast_window import METER
from .model import generate, new_trace
from .policy import BASELINE, BRIEF, INTENT_CUES, chat_mode, fast_output
from .views import project, visible

PROGRESS = {
    "user",
    "receipt",
    "observation",
    "help",
    "finish",
    "sync",
    "finding",
    "control",
}


def same_evidence(events, *, derived=None):
    """No new source evidence between a Main decision and a voluntary join."""
    changes = {
        "observation",
        "user",
        "submitted",
        "receipt",
        "error",
        "assignment",
        "control",
        "help",
        "finish",
        "fact",
        "finding",
        "side_answer",
        "stopped",
    }
    for e in events:
        if e.kind not in changes:
            continue
        if e.kind == "fact" and e.actor == "fast" and derived is not None:
            v = e.value
            if (v["call"], v["frame"], v["through"]) == derived:
                continue
        return False
    return True


def can_join(events, fast, frame, through, rules):
    """Called only for a voluntary help next without any device commands."""
    if fast["frame"] != frame:
        return False
    # A same-call fact can be a new interpretation of the same evidence.
    # Keep it in all views. No other call or later input gets this exception.
    derived = None
    if rules.reuse_derived and fast["through"] <= through:
        derived = (fast["id"], frame, fast["through"])
    return same_evidence(events, derived=derived)


def review_reason(events, *, handback):
    """A handback by itself does not invalidate a verified public answer."""
    for e in events:
        if e.kind == "user":
            return "user"
    for e in events:
        if e.kind == "receipt" and e.value.get("status") == "waited":
            continue
        if e.kind == "help" and e.value["text"] == "next":
            continue
        if e.kind in {
            "receipt",
            "submitted",
            "error",
            "fact",
            "finding",
            "help",
            "finish",
            "assignment",
        }:
            return e.kind
        if handback and e.kind == "observation":
            return e.kind
    return None


async def rows(commands):
    for command in commands:
        yield command


class Lines:
    """Publish whole commands as they arrive. A handback can span multiple lines."""

    # In the untagged format, a missing first line must never eat the first command.
    verbs = frozenset(
        [
            "click",
            "click_xy",
            "double",
            "scroll",
            "wait",
            "key",
            "type",
            "open",
            "focus_window",
            "list_apps",
            "list_windows",
            "paste_result",
            "overwrite_with_result",
            "finish",
            "help",
            "fact",
            "intent",
        ]
    )

    def __init__(self, on_fact=None, *, on_intent=None, on_brief=None):
        self.on_fact = on_fact
        self.on_intent = on_intent
        self.on_brief = on_brief
        self.pending = asyncio.Queue()
        self.tail = ""
        self.report = None
        self.count = 0

    def publish(self, _, text):
        self.tail += text
        while "\n" in self.tail and self.report is None:
            line, self.tail = self.tail.split("\n", 1)
            self.put(line)
        return not self.pending.empty()

    def put(self, line):
        if not line.strip():
            return
        word = line.split()[0]
        brief, self.on_brief = self.on_brief, None
        if (
            brief
            and word.lower().rstrip(":：") not in self.verbs
            and not word.startswith(("<", "`", "{", "[", "fact:", "fact："))
            and "DSML" not in line
            and not (word.isascii() and word.isidentifier() and (line.strip() == word or "_" in word))
            and any(c.isalpha() for c in line)
        ):
            brief(line.strip())
            return
        if word == "intent" and self.on_intent:
            self.on_intent(line.strip())
        elif word.rstrip(":：") == "fact" or line.startswith(("fact：", "fact:")):
            if self.on_fact:
                self.on_fact(line.strip())
        elif word in ("finish", "help"):
            self.report = line
        else:
            self.pending.put_nowait(line.rstrip("\r"))
            self.count += 1

    def close(self, complete):
        if complete:
            if self.report is None:
                self.put(self.tail)
            else:
                self.report += "\n" + self.tail
        self.pending.put_nowait(None)

    async def read(self):
        while (line := await self.pending.get()) is not None:
            yield line


class Runtime:
    guidance = BASELINE
    progress_events = PROGRESS

    def __init__(
        self,
        port,
        http,
        journal,
        goal,
        stop,
        notify,
        *,
        period=0.18,
        fast_protocol=None,
        fast_effort=DEFAULT_FAST_EFFORT,
    ):
        self.journal, self.stop, self.notify = journal, stop, notify
        self.t = new_trace(http, goal, fast_effort=fast_effort)
        self.fast_protocol = fast_protocol_for(getattr(port, "observation", "ax"), fast_protocol)
        self.t.log.update(
            format=f"next-gen-async-v{FORMAT_VERSION}",
            fast_meter=METER,
            scope=port.scope,
            guidance=self.guidance.name,
            fast_protocol=self.fast_protocol,
            fast_targeting=DEFAULT_FAST_TARGETING,
            observation=getattr(port, "observation", "ax"),
        )
        mode = chat_mode(self.fast_protocol)
        self.chat = FastChat(mode) if mode in MODES else None
        self.uploads = Uploads(self.t) if mode == "chat-images" else None
        journal.begin(self.t)
        self.stage = journal.add("user", "user", text=goal).seq
        self.observer = Observer(port, journal, period)
        self.actions = Actions(port, journal, self.observer, stop)
        self.owner = "fast"
        self.assignment = None
        self.workers = {}
        self.questions = set()
        self.background = set()
        self.summarizer = None
        self.yield_requested = False
        self.new_stage = False
        self.active = False
        self.inbox = []

    @property
    def issued(self):
        return self.actions.issued

    def start(self, coroutine, name):
        task = self.group.create_task(coroutine, name=name)
        self.background.add(task)
        task.add_done_callback(self.background.discard)
        return task

    def view(self, actor, question=None):
        decision = self.guidance.apply(
            project(
                self.journal,
                self.observer.current,
                actor=actor,
                owner=self.owner,
                scope=self.actions.port.scope,
                stage=self.stage,
                assignment=self.assignment,
                dialogue=self.chat is not None,
                dialogue_since=self.chat.last_cut if self.chat else 0,
                question=question,
                workers={key: ("done" if task.done() else "running") for key, task in self.workers.items()},
            )
        )

        decision = fast_output(decision, self.fast_protocol)
        if actor == "fast" and self.chat:
            if self.uploads:
                self.uploads.expire()
            cid = len(self.t.log["calls"])
            result = self.chat.apply(decision, self.t.log, self.stage, cid)
            if decision.frame.image:
                self.t.log.setdefault("fast_window", {})[str(cid)] = self.chat.window.stats
            return result
        return decision

    def user(self, text, *, question=False):
        """Append an instruction, or ask a concurrent read-only question."""
        if not text.strip() or self.stop.is_set():
            raise ValueError("Empty message or stopped conversation")
        e = self.journal.add("user", "question" if question else "user", text=text)
        if question:
            if self.active:
                self.ask(e)
            else:
                self.inbox.append(e)
        self.notify("accepted", seq=e.seq, question=question)

    def ask(self, event):
        name = f"reply-{event.seq}"
        task = self.start(self.analyze(name, event.value["text"], event.seq), name)
        self.questions.add(task)
        task.add_done_callback(self.questions.discard)

    async def analyze(self, name, question, reply_to=None):
        decision = self.view(name, question)
        try:
            call = await generate(self.t, self.journal, decision)
            result = {"text": self.t.text(call["pieces"]), "call": call["id"]}
        except Exception as exc:  # noqa: BLE001 - publish a failed analysis to its caller
            result = {"error": error(exc)}
        kind = "side_answer" if reply_to else "finding"
        event = self.journal.add(
            name,
            kind,
            through=decision.cut,
            question=question,
            reply_to=reply_to,
            **result,
        )
        if reply_to:
            self.notify("side_answer", **event.value)
        return event

    async def state_loop(self):
        # Drain changes into the next available snapshot, never a FIFO of obsolete frames.
        last = None
        while True:
            cut = self.journal.cut
            if self.owner == "fast":
                update = next(
                    e.seq
                    for e in reversed(self.journal.events(cut))
                    if e.kind in {"user", "receipt", "assignment", "observation"}
                )
                if last != update:
                    last = update
                    d = self.view("state")
                    cid = len(self.t.log["calls"])
                    publication = Publication(self.journal, d, cid)
                    try:
                        await generate(self.t, self.journal, d, publication.publish)
                        publication.finish()
                    except Exception as exc:  # noqa: BLE001 - a background job must report failure without cancelling foreground input
                        self.journal.add("state", "error", call=cid, through=d.cut, reason=error(exc))
                    continue
            await self.journal.wait(cut, {"assignment", "user", "receipt", "observation"})

    async def summarize(self, job):
        # Yield the uplink to the current action request. The reverse wait
        # does not exist, including when the hard cut precedes completion.
        await self.t.fast_sent.wait()
        window = self.chat.window
        if window.pending is not job or self.stage != window.scope[0]:
            return
        if any(e.kind == "user" for e in self.journal.events(self.journal.cut, job.through)):
            return
        cid = len(self.t.log["calls"])
        d = job.request(cid, self.journal, self.observer.current, self.owner)
        try:
            call = await generate(self.t, self.journal, d)
        except Exception as exc:  # noqa: BLE001 - a background job must report failure without cancelling foreground input
            self.journal.add("summary", "summary_error", call=cid, reason=error(exc))
            window.finish(cid, "")
        else:
            window.finish(cid, self.t.text(call["pieces"]))

    async def operate_fast(self):
        """One worker per grant. No changes of operator inside a batch."""
        while self.owner == "fast":
            d = self.view("fast")
            cid = len(self.t.log["calls"])

            def record(kind, text, *, call=cid, through=d.cut, frame=d.frame.seq):
                self.journal.add("fast", kind, call=call, through=through, frame=frame, text=text)

            lines = Lines(
                lambda text: record("fact", text),
                on_intent=(lambda text: record("intent", text)) if self.fast_protocol in INTENT_CUES else None,
                on_brief=(lambda text: record("brief", text)) if self.fast_protocol == BRIEF else None,
            )
            consumer = self.start(
                self.actions.execute("fast", cid, d.frame, lines.read(), d.product),
                "fast-device",
            )
            complete = False
            try:
                if self.uploads:
                    self.uploads.submit(d.frame)
                job = self.chat.window.pending if self.chat else None
                if job and job.cid is None and (self.summarizer is None or self.summarizer.done()):
                    self.summarizer = self.start(self.summarize(job), "summary")
                call = await generate(self.t, self.journal, d, lines.publish)
                if self.chat:
                    self.chat.remember(d, self.t.text(call["pieces"]), cid)
                complete = True
            finally:
                lines.close(complete)
            results = await consumer
            if self.yield_requested:
                if lines.report and lines.report.strip() not in {
                    "help next",
                    "help sync",
                }:
                    verb, *body = lines.report.split(maxsplit=1)
                    self.release(verb, cid, body[0].strip() if body else "")
                else:
                    self.release("control", cid, "Returned after the current batch")
                return
            if any(row["status"] in ("error", "not sent") or row.get("reason") for row in results):
                # The actual failure and new observation are now available to Fast.
                continue
            if lines.report:
                # A streamed report can put its text on the next line.
                verb, *body = lines.report.split(maxsplit=1)
                report = body[0].strip() if body else ""
                if verb == "help" and report == "next" and not lines.count:
                    # The Fast call can finish on either side of a parallel update.
                    changes = self.journal.events(self.journal.cut, d.cut)
                    grant = next((e for e in reversed(changes) if e.kind == "assignment"), None)
                    if grant is not None:
                        source = self.t.log["calls"][grant.value["call"]]
                        # A grant already received is visible on the next Fast request.
                        tail = self.journal.events(self.journal.cut, source["through"])
                        if can_join(
                            (e for e in tail if e.seq != grant.seq),
                            self.t.log["calls"][cid],
                            source["frame"],
                            source["through"],
                            self.guidance,
                        ):
                            self.journal.add("fast", "joined", call=cid, assignment=grant.seq)
                            continue
                        self.release("help", cid, report)
                    else:
                        self.release("sync", cid, report)
                    return
                if verb == "help" and report.strip() == "sync" and self.assignment:
                    # A real delegation can arrive during the initial Fast decode.
                    if not any(e.kind == "assignment" for e in self.journal.events(self.journal.cut, d.cut)):
                        self.release("help", cid, report)
                        return
                    continue
                if verb == "help" and report.strip() == "sync":
                    verb = "sync"
                self.release(verb, cid, report)
                return
            if not lines.count:
                self.journal.add(
                    "fast",
                    "error",
                    call=cid,
                    reason="No complete command. End with a device command, finish plus report, or help plus question."
                    if self.fast_protocol == BRIEF
                    else "No complete command. A fact alone is not an action. End with a device command, finish plus report, or help plus question.",
                )

    def release(self, kind, call, text):
        self.owner = "main"
        self.yield_requested = False
        self.new_stage = kind == "finish"
        self.journal.add("fast", kind, call=call, text=text)
        self.assignment = None

    def delegate(self, name, args, call):
        instruction = args.get("instruction")
        product = args.get("product", "")
        if not isinstance(instruction, str) or not instruction.strip() or not isinstance(product, str):
            raise ValueError("Expected instruction and optional literal product")
        if set(args) - {"instruction", "product"}:
            raise ValueError("Unknown assignment field")
        if name == "update_assignment" and self.owner != "fast":
            return {"status": "Fast already handed back control. Review its report."}
        self.assignment = {"instruction": instruction, "product": product}
        block = self.journal.add("main", "assignment", call=call, **self.assignment)
        if self.new_stage:
            self.stage, self.new_stage = block.seq, False
        if self.owner != "fast":
            self.owner = "fast"
            self.start(self.operate_fast(), "fast")
        return {"assignment": block.seq, "owner": self.owner}

    async def invoke(self, decision, call, fn):
        name = fn["name"]
        schema = next(
            (t["function"] for t in decision.tools if t["function"]["name"] == name),
            None,
        )
        if schema is None:
            raise ValueError("Tool unavailable in this decision")
        args = json.loads(fn["arguments"])
        params = schema["parameters"]
        if (
            not isinstance(args, dict)
            or set(args) - params["properties"].keys()
            or set(params["required"]) - args.keys()
        ):
            raise ValueError(f"Incorrect arguments for {name}")
        cid = call["id"]
        if name == "operate":
            commands = device_commands(call["native_message"])
            result = await self.actions.execute("main", cid, decision.frame, rows(commands))
            return {"receipts": result}
        if name in ("delegate", "update_assignment"):
            # A stage-specific reply must not become a *new* grant after a
            # handback. An initial "help sync" joins the pending assignment.
            if any(e.kind in {"finish", "help"} for e in self.journal.events(self.journal.cut, decision.cut)):
                return {"status": "Stage returned during this request. No assignment applied. Review the report."}
            events = self.journal.events(self.journal.cut, decision.cut)
            joining = next(
                (e for e in events if e.kind == "sync" and e.actor == "fast" and e.value["text"] == "next"),
                None,
            )
            if joining is not None:
                fast = self.t.log["calls"][joining.value["call"]]
                if not can_join(events, fast, decision.frame.seq, decision.cut, self.guidance):
                    return {
                        "status": "Evidence changed during this request. Review the latest observation and handoff."
                    }
                # Only this explicit rendezvous can turn an outstanding update into
                # the assignment that resumes Fast. A finish still ends the stage.
                result = self.delegate("delegate", args, cid)
                self.journal.add(
                    "main",
                    "joined",
                    call=cid,
                    assignment=result["assignment"],
                    sync=joining.seq,
                )
                return result
            return self.delegate(name, args, cid)
        if name == "get_progress":
            if self.owner == "fast":
                await self.journal.wait(decision.cut, self.progress_events)
            return {"through": self.journal.cut, "owner": self.owner}
        if name == "request_control":
            if self.owner == "fast":
                self.yield_requested = True
                await self.journal.wait(decision.cut, {"control", "finish", "help", "sync"})
            return {"owner": self.owner}
        if name == "recall":
            e = self.journal.get(args["event"], decision.cut)
            if e.kind != "observation":
                raise ValueError("Expected an observation event")
            return {"event": e.seq, "evidence": visible(e.value, False)}
        if name == "publish":
            text = args["text"]
            if not isinstance(text, str) or not text.strip():
                raise ValueError("Expected a public finding")
            event = self.journal.add("main", "finding", text=text, call=cid, through=decision.cut)
            return {"event": event.seq}
        if name == "spawn":
            question = args["question"]
            if not isinstance(question, str) or not question.strip():
                raise ValueError("Expected a nonempty question")
            block = self.journal.add("main", "spawn", question=question, call=cid)
            key = f"worker-{block.seq}"
            self.workers[key] = self.start(self.analyze(key, question), key)
            return {"worker": key}
        if name == "join":
            worker = args["worker"]
            if not isinstance(worker, str) or worker not in self.workers:
                raise ValueError("Unknown worker")
            return (await self.workers[worker]).public()
        raise ValueError("Unknown tool")

    async def final_reply(self, d, call, content):
        """Plain text requests a batch-boundary handback. Never preempt input."""
        changes = self.journal.events(self.journal.cut, d.cut)
        if self.owner == "fast" and not any(e.kind == "user" for e in changes):
            self.yield_requested = True
            self.t.event("answer_handoff", call=call)
            await self.journal.wait(self.journal.cut, {"control", "finish", "help", "sync"})
            changes = self.journal.events(self.journal.cut, d.cut)
        reason = review_reason(changes, handback=d.owner == "fast")
        if self.owner == "main" and reason is None:
            self.journal.add("main", "answer", text=content, call=call)
            self.notify("reply", text=content, final=True)
            return True
        # Make an already-written public answer available during verification.
        # It cannot end the turn or replace the answer to a changed request.
        self.journal.add("main", "note", text=content, call=call, through=d.cut, review=reason)
        if reason != "user":
            self.notify("reply", text=content, final=False)
        return False

    async def main(self):
        while True:
            d = self.view("main")
            call = await generate(self.t, self.journal, d)
            msg = call["native_message"]
            tools = msg.get("tool_calls", [])
            if not tools:
                content = msg["content"]
                if content.strip() and await self.final_reply(d, call["id"], content):
                    return content
                if not content.strip():
                    self.journal.add("main", "error", call=call["id"], reason="Empty answer")
                continue
            group = [msg]
            for tool in tools:
                try:
                    if len(tools) != 1:
                        raise ValueError("Choose one tool per call. No operations sent.")
                    output = await self.invoke(d, call, tool["function"])
                except (ValueError, KeyError, TypeError) as exc:
                    output = {
                        "error": str(exc),
                        "request": tool["function"],
                        "effect": "none",
                    }
                    self.journal.add("main", "error", call=call["id"], **output)
                    await self.observer.refresh()
                group.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool["id"],
                        "content": pack(output),
                    }
                )
            thought = self.t.native.memory[call["id"]]
            self.journal.add(
                "main",
                "exchange",
                call=call["id"],
                messages=group,
                private_bytes=len(thought.encode()),
            )

    async def run(self):
        try:
            async with asyncio.TaskGroup() as group:
                self.group = group
                await self.observer.refresh()
                self.active = True
                self.start(self.observer.run(), "observer")
                self.start(self.state_loop(), "state")
                for e in self.inbox:
                    self.ask(e)
                if self.owner == "fast":
                    self.start(self.operate_fast(), "fast")
                answer = await self.main()
                self.active = False
                self.notify("closing")
                # Read-only questions accepted during the turn get their replies.
                if self.questions:
                    await asyncio.gather(*self.questions)
                for task in self.background:
                    task.cancel()
            return {
                "status": "reported",
                "answer": answer,
                "issued": self.issued,
                "elapsed": self.t.now(),
            }
        finally:
            self.active = False
            self.t.native.memory.clear()
            if self.uploads:
                await self.uploads.close()
