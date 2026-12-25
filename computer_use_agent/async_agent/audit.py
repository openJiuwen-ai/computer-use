"""Rebuild public requests solely from earlier journal entries, without a model or SDK."""

import argparse
import base64
import json
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from . import FAST_EFFORTS
from .common import digest, load, pack
from .device import Frame
from .fast_chat import MODES, FastChat
from .fast_summary import SUMMARY_LIMIT
from .fast_window import METER
from .journal import Journal
from .model import compose
from .policy import BASELINE, BRIEF, CORE, INTENT_CUES, LINK, READY, SCOPE2, chat_mode, fast_output
from .runtime import Lines, can_join
from .views import project
from .wire import Part


def verify(logs, *, guidance=None):
    journal = Journal()
    count = actions = 0
    for log in logs:
        if (
            log["format"]
            not in (
                "next-gen-async-v2",
                "next-gen-async-v3",
                "next-gen-async-v4",
                "next-gen-async-v5",
                "next-gen-async-v6",
                "next-gen-async-v7",
                "next-gen-async-v8",
            )
            or log["prior_cut"] != journal.cut
        ):
            raise ValueError("Provide consecutive turns of one conversation from the start")
        journal.turn += 1
        version = int(log["format"][-1])
        stamps = {}
        if version >= 4:
            last = None
            for event in log["events"]:
                if event["kind"] == "capture":
                    last = event["frame"], event["observed_ms"]
                elif event["kind"] == "published" and event["topic"] == "request":
                    stamps[event["seq"]] = last
        owner = "fast"
        assignment, stage, new_stage, frame = None, None, False, None
        workers, authors = {}, {}
        segments = {}
        protocol = log.get("fast_protocol", "lines")
        # Runs predating the selector always had Fast thinking disabled.
        fast_effort = log.get("fast_effort", "off")
        if fast_effort not in FAST_EFFORTS:
            raise ValueError("Unknown Fast reasoning effort in log")
        mode = chat_mode(protocol)
        # Transitional v6 sessions recorded the window size before and
        # after enabling the first AX delta format.
        layout = None
        if version == 6:
            initial = next(iter(log.get("fast_window", {}).values()), {})
            layout = "verbatim" if initial.get("context") == 1_000_000 else "whole_work"
        elif version >= 7 and "fast_meter" not in log:
            layout = "byte_upper"
        elif version >= 7 and log["fast_meter"] != METER:
            raise ValueError("Unknown Fast context estimator")
        chat = FastChat(mode, archive_layout=layout) if mode in MODES else None
        pending = {}
        for item in log["journal"]:
            seq, actor, kind, data = (item[k] for k in ("seq", "actor", "kind", "data"))
            if seq != journal.cut + 1 or item["turn"] != journal.turn:
                raise ValueError("Broken journal order")
            if kind == "user" and stage is None:
                stage = seq
            elif kind == "observation":
                source = log.get("frame_images", {}).get(str(seq))
                image = ""
                if source:
                    key = source["checksum"]
                    image = log["screens"][key]
                    if digest(base64.b64decode(image, validate=True)) != key:
                        raise ValueError("Invalid observation image")
                frame = Frame(seq, SimpleNamespace(text=pack(data)), image)
            elif kind == "assignment":
                owner = "fast"
                assignment = {k: data[k] for k in ("instruction", "product")}
                if new_stage:
                    stage, new_stage = seq, False
            elif kind in ("finish", "sync", "help", "control") or (
                # Legacy release() split only at a space. A newline immediately
                # after the verb transferred control without resetting the stage.
                actor == "fast" and kind.split()[:1] in (["finish"], ["help"])
            ):
                owner, assignment, new_stage = "main", None, kind == "finish"
            elif kind == "spawn":
                workers[f"worker-{seq}"] = "running"
            elif kind == "finding" and actor in workers:
                workers[actor] = "done"
            elif kind == "request":
                if data["through"] != journal.cut or not frame or frame.seq != data["frame"]:
                    raise ValueError(f"Invalid snapshot at {seq}")
                question = None
                if actor.startswith(("worker-", "reply-")):
                    src = journal.get(int(actor.split("-")[1]), journal.cut)
                    question = src.value["question" if src.kind == "spawn" else "text"]
                if version >= 4:
                    ts = data["observed_ms"]
                    if stamps.get(seq) != (frame.seq, ts) or log["calls"][data["call"]]["observed_ms"] != ts:
                        raise ValueError("Request does not use its latest observed frame")
                    frame = replace(frame, observed_ms=ts)
                decision = project(
                    journal,
                    frame,
                    actor=actor,
                    owner=owner,
                    scope=log["scope"],
                    stage=stage,
                    assignment=assignment,
                    workers=workers,
                    question=question,
                    version=version,
                    dialogue=chat is not None,
                    dialogue_since=chat.last_cut if chat else 0,
                    # Pre-S v4 logs used ID-first prompts, including in chat-images.
                    fast_targeting=log.get("fast_targeting", "id"),
                )
                if version >= 3:
                    versions = {x.name: x for x in (CORE, READY, SCOPE2, LINK, BASELINE)}
                    rules = guidance or versions.get(log["guidance"])
                    if rules is None or rules.name != log["guidance"]:
                        raise ValueError("Missing exact guidance for replay")
                    decision = rules.apply(decision)
                decision = fast_output(decision, protocol)
                cid = data["call"]
                if actor == "fast" and chat:
                    decision = chat.apply(decision, log, stage, cid)
                    pending[cid] = decision
                    if version >= 7 and frame.image and (log.get("fast_window", {}).get(str(cid)) != chat.window.stats):
                        raise ValueError("Fast window differs from earlier usage")
                elif actor == "summary":
                    job = chat and chat.window.pending
                    if (
                        not job
                        or stage != chat.window.scope[0]
                        or any(e.kind == "user" for e in journal.events(journal.cut, job.through))
                    ):
                        raise ValueError("Missing or obsolete Fast summary source")
                    decision = job.request(cid, journal, frame, owner)
                call = log["calls"][cid]
                if cid in authors or call["actor"] != actor or call["frame"] != frame.seq:
                    raise ValueError("Mismatched request origin")
                authors[cid] = (actor, frame.seq, owner)
                role = {"main": "strategy", "fast": "consider"}.get(actor, "solve")
                payload = decision.inputs()
                body = compose(
                    role,
                    [Part("inputs", payload, ())],
                    (),
                    SUMMARY_LIMIT if actor == "summary" else None,
                    "",
                    fast_effort=fast_effort,
                )
                if (
                    call["body"] != body.decode()
                    or digest(body) != call.get("public_request", call["request"])
                    or tuple(call.get("private_sources", ())) != decision.private_sources
                ):
                    raise ValueError(f"Public request differs at turn {journal.turn}, call {cid}")
                count += 1
            elif kind == "response" and actor == "fast" and chat:
                cid = data["call"]
                source = log["calls"][cid]
                d = pending.pop(cid)
                if source.get("finish") != "stop" or data["through"] != d.cut:
                    raise ValueError("Invalid Fast history origin")
                chat.remember(d, "".join(log["records"][i]["text"] for i in source["pieces"]), cid)
            elif actor == "summary" and kind in ("response", "summary_error"):
                cid = data["call"]
                source = log["calls"][cid]
                if authors.get(cid, ("",))[0] != actor:
                    raise ValueError("Invalid Fast summary source")
                result = ""
                if kind == "response":
                    if source.get("finish") != "stop" or source["through"] != data["through"]:
                        raise ValueError("Incomplete Fast summary")
                    result = "".join(log["records"][i]["text"] for i in source["pieces"])
                chat.window.finish(cid, result)
            elif kind in ("fact", "intent", "brief"):
                if kind == "intent" and (protocol not in INTENT_CUES or data["text"].split()[0] != "intent"):
                    raise ValueError("Unexpected intent event")
                cid = data["call"]
                source = log["calls"][cid]
                if kind == "brief":
                    notes = []
                    lines = Lines(on_brief=notes.append)
                    for k in source["pieces"]:
                        lines.publish(k, log["records"][k]["text"])
                    lines.close(source.get("finish") == "stop")
                    if protocol != BRIEF or notes != [data["text"]]:
                        raise ValueError("Unexpected Fast opening description")
                if (
                    actor != "fast"
                    or authors.get(cid, ())[:2] != ("fast", data["frame"])
                    or data["through"] != source["through"]
                    or data["text"]
                    not in [
                        line.strip()
                        for line in "".join(log["records"][i]["text"] for i in source["pieces"]).splitlines()
                    ]
                ):
                    raise ValueError(f"{kind.title()} not from the recorded Fast output")
            elif kind in ("segment", "sealed"):
                cid = data["call"]
                call = log["calls"][cid]
                if (
                    actor != "state"
                    or call["actor"] != actor
                    or data["through"] != call["through"]
                    or data["frame"] != call["frame"]
                    or cid not in authors
                ):
                    raise ValueError("Wrong origin for a work record")
                source = "".join(log["records"][idx]["text"] for idx in call["pieces"])
                lines = [line for line in source.split("\n") if line.strip()]
                index = segments.get(cid, 0)
                if kind == "segment":
                    if index >= len(lines) or data["index"] != index or data["text"] != lines[index]:
                        raise ValueError("Work segment differs from public output")
                    segments[cid] = index + 1
                elif call.get("finish") != "stop" or data["lines"] != index or index != len(lines):
                    raise ValueError("Unexpected seal on a work record")
            elif kind == "joined":
                grant = journal.get(data["assignment"], journal.cut)
                if grant.kind != "assignment" or actor not in {"main", "fast"} or owner != "fast":
                    raise ValueError("Join lacks an active assignment")
                if actor == "main":
                    sync = journal.get(data["sync"], journal.cut)
                    if sync.kind != "sync" or sync.value["text"] != "next" or data["call"] != grant.value["call"]:
                        raise ValueError("Not a requested join")
                    fast_id = sync.value["call"]
                else:
                    fast_id = data["call"]
                fast = log["calls"][fast_id]
                planner = log["calls"][grant.value["call"]]
                result = Lines(
                    on_intent=(lambda _: None) if protocol in INTENT_CUES else None,
                    on_brief=(lambda _: None) if protocol == BRIEF else None,
                )
                for k in fast["pieces"]:
                    result.publish(k, log["records"][k]["text"])
                result.close(True)
                if (
                    result.count
                    or (result.report or "").split() != ["help", "next"]
                    or fast["actor"] != "fast"
                    or planner["actor"] != "main"
                    or fast["frame"] != planner["frame"]
                    or not can_join(
                        (e for e in journal.events(journal.cut, planner["through"]) if e.seq != grant.seq),
                        fast,
                        planner["frame"],
                        planner["through"],
                        rules,
                    )
                ):
                    raise ValueError("Joined request does not match the evidence")
            elif version >= 4 and kind == "receipt" and data["status"] == "waited":
                cid = data["call"]
                clock = log["calls"][cid]["observed_ms"] if actor == "fast" else data["started_ms"]
                duration = data["command"].get("ms", 1000)
                remaining = round(max(0, clock + duration - data["started_ms"]), 3)
                if (
                    authors.get(cid) != (actor, data["frame"], actor)
                    or data["command"]["op"] != "wait"
                    or data["anchor_ms"] != clock
                    or data["requested_ms"] != duration
                    or data["remaining_ms"] != remaining
                ):
                    raise ValueError("Wait differs from the decision clock")
            elif kind == "submitted":
                if authors.get(data["call"]) != (actor, data["frame"], actor) or actor != owner:
                    raise ValueError(f"Wrong operator or observation at {seq}")
                actions += 1
            journal.add(actor, kind, **data)
        if len(authors) != len(log["calls"]):
            raise ValueError("Unattributed model call")
    return {"turns": journal.turn, "requests": count, "submitted": actions}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chat", type=Path, help="parent of the numbered turn folders")
    root = parser.parse_args().chat
    paths = sorted(root.glob("*/session.json.gz"), key=lambda p: int(p.parent.name))
    if not paths:
        parser.error("No sessions found")
    sys.stdout.write(json.dumps(verify(load(p) for p in paths)) + "\n")


if __name__ == "__main__":
    main()
