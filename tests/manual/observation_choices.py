# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Prepare and score blinded, text-only first choices from observation_replay reports.

Use one sequence of frames per run, with answers fixed independently of rendering.
Give the evaluator only prompts.json and an identical task description for each
independent interaction. Keep key.json private until the first answers are final.
Default answers have the form [element number or null, state or value, next action].
With --field, ask for a single property as plain text. The key retains all three
reference answers and records which property the evaluator was asked to return.
Number answers against the first run or an explicit reference report. Pair
only by each original frame's identity, never by display order or label.
Missing answers and malformed output always count against the original denominator.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import random
from pathlib import Path

FIELDS = ("target", "state", "action")


def valid(answer):
    return (
        isinstance(answer, list)
        and len(answer) == 3
        and (answer[0] is None or type(answer[0]) is int and answer[0] >= 0)
        and isinstance(answer[1], str)
        and isinstance(answer[2], str)
    )


def _sources(frames):
    """Require one canonical number per original node, including non-displayed sources."""
    identities, aliases = [], []
    for row in frames:
        source, refs = row["input"], row["refs"]
        by_node = {}
        for ref, node in refs.items():
            if not isinstance(node, str) or not node or node in by_node or not isinstance(ref, str):
                raise ValueError("Expected one element number per recorded node")
            if not ref.isascii() or not ref.isdecimal() or str(int(ref)) != ref:
                raise ValueError("Expected canonical nonnegative element numbers")
            by_node[node] = int(ref)
        if not source.get("sha256"):
            raise ValueError("Require paired source frames")
        identities.append((source["sha256"], frozenset(source.get("capabilities", ())), frozenset(by_node)))
        aliases.append(by_node)
    return identities, aliases


def prepare(versions, questions, *, seed, field=None, reference=None):
    """Translate answer numbers via the identical source node within each paired frame."""
    if len(versions) < 2 or not questions or len({q["id"] for q in questions}) != len(questions):
        raise ValueError("Expected at least two versions and uniquely identified questions")
    if reference is None:
        reference = next(iter(versions.values()))
    baseline, _ = _sources(reference)
    aliases = {}
    for version, frames in versions.items():
        identity, aliases[version] = _sources(frames)
        if identity != baseline:
            raise ValueError("Require paired source frames, driver capabilities and identical original nodes")
    if field is not None and field not in FIELDS:
        raise ValueError("Unknown choice field")
    # The random stream fixes order but repeats across runs with a shared seed.
    # Also bind each blind ID to the presented history and original numbering.
    # Never include the answer or the annotated target in its derivation.
    rng = random.Random(seed if field is None else f"{field}/{seed}")
    prompts, key, contexts = [], {}, {}
    for question in questions:
        index, answer = question["frame"], question["answer"]
        if type(index) is not int or not 0 <= index < len(baseline) or not valid(answer):
            raise ValueError(f"Invalid frame or answer for question {question['id']}")
        node = reference[index]["refs"].get(str(answer[0]))
        if answer[0] is not None and node is None:
            raise ValueError(f"Unknown answer reference in question {question['id']}")
        prompt = question["question"]
        if field is not None:
            prompt = question.get("prompts", {}).get(field, prompt)
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError(f"Missing question text for {question['id']}")
        for version, frames in versions.items():
            history = frames[index]["retained"]
            if (version, index) not in contexts:
                digest, capabilities, _ = baseline[index]
                context = (digest, sorted(capabilities), frames[index]["refs"], history)
                contexts[version, index] = hashlib.sha256(json.dumps(context, sort_keys=True).encode())
            identity = contexts[version, index].copy()
            identity.update(rng.getrandbits(128).to_bytes(16, "big"))
            identity.update(prompt.encode("utf-8"))
            token = identity.hexdigest()[:32]
            prompts.append({"id": token, "history": history, "question": prompt})
            target = aliases[version][index][node] if node is not None else None
            expected = [target, *answer[1:]]
            key[token] = {"version": version, "task": question["id"], "frame": index, "answer": expected}
            evidence = frames[index].get("targets")
            if target is not None and evidence is not None:
                key[token].update(
                    prepared_target=str(target) in evidence["prepared"],
                    observed_target=str(target) not in evidence["unobserved"],
                    outside_window=str(target) in evidence["outside_window"],
                )
            if field is not None:
                key[token]["field"] = field
    rng.shuffle(prompts)
    return prompts, key


def _choice(text, field):
    if not isinstance(text, str):
        return None, False
    if field is None:
        try:
            decoded = json.loads(text)
        except (ValueError, RecursionError):
            return None, False
        return decoded, valid(decoded)
    if field == "target":
        if text == "null":
            return None, True
        if text.isascii() and text.isdecimal() and (text == "0" or not text.startswith("0")):
            try:
                return int(text), True
            except ValueError:
                pass
        return text, False
    if field == "state" and text == '""':
        return "", True
    return text, bool(text) and "\n" not in text and "\r" not in text


def score(key, replies):
    """Use the first choice only. Retain per-field accuracy to distinguish failure causes."""
    responses = {}
    for result in replies:
        token = result["id"]
        if token not in key or token in responses:
            raise ValueError("Unknown or duplicate reply ID")
        responses[token] = result["text"]
    rows = []
    for token, task in key.items():
        field = task.get("field")
        choice, accepted = _choice(responses.get(token), field)
        if field is None:
            matches = [accepted and choice[i] == task["answer"][i] for i in range(3)]
            correct = all(matches)
        else:
            index = FIELDS.index(field)
            correct = accepted and choice == task["answer"][index]
            matches = [correct if name == field else None for name in FIELDS]
        rows.append(
            {
                **task,
                "id": token,
                "missing": token not in responses,
                "valid": accepted,
                "choice": choice,
                "correct": correct,
                "target": matches[0],
                "state": matches[1],
                "action": matches[2],
            }
        )
    return rows


def paired_summary(rows, baseline):
    """Compare the same annotated tasks, including malformed and absent replies."""
    by_version = {}
    for row in rows:
        table = by_version.setdefault(row["version"], {})
        if row["task"] in table:
            raise ValueError("Duplicate task in a version")
        table[row["task"]] = row
    reference = by_version.get(baseline)
    if not reference or len(by_version) < 2:
        raise ValueError("Expected a baseline and at least one comparison")
    field = next(iter(reference.values())).get("field")
    versions = {}
    for version, table in by_version.items():
        if table.keys() != reference.keys():
            raise ValueError("Unpaired task set")
        gained, lost = [], []
        for task, old in reference.items():
            new = table[task]
            if new["frame"] != old["frame"] or new.get("field") != field or new["answer"][1:] != old["answer"][1:]:
                raise ValueError("Mismatched task, field or expected result")
            if old["correct"] != new["correct"]:
                (gained if new["correct"] else lost).append(task)
        versions[version] = {
            **{k: sum(row[k] for row in table.values()) if field in (None, k) else None for k in FIELDS},
            "correct": sum(row["correct"] for row in table.values()),
            "missing": sum(row["missing"] for row in table.values()),
            "invalid": sum(not row["missing"] and not row["valid"] for row in table.values()),
            "gained": gained,
            "lost": lost,
        }
    return {"baseline": baseline, "tasks": len(reference), "versions": versions}


def load(path):
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if data.startswith(b"\x1f\x8b") else data)


def save(path, data):
    with path.open("x", encoding="utf-8") as out:
        json.dump(data, out, ensure_ascii=False, indent=2)
        out.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("prepare")
    create.add_argument("questions", type=Path)
    create.add_argument("runs", type=Path, nargs="+")
    create.add_argument("--seed", type=int, required=True)
    create.add_argument("--field", choices=FIELDS, help="Evaluate one field with literal, one-line replies")
    create.add_argument("--reference", type=Path, help="Answer-number reference report (default: first run)")
    create.add_argument("--output", type=Path, required=True)
    check = commands.add_parser("score")
    check.add_argument("key", type=Path)
    check.add_argument("replies", type=Path)
    check.add_argument("--output", type=Path, required=True)
    check.add_argument("--summary", type=Path, help="Pair gains and losses against the first evaluated run")
    args = parser.parse_args()
    if args.command == "prepare":
        reports = {str(index): load(path) for index, path in enumerate(args.runs)}
        reference = load(args.reference) if args.reference is not None else None
        prompts, key = prepare(reports, load(args.questions), seed=args.seed, field=args.field, reference=reference)
        args.output.mkdir(parents=True)
        save(args.output / "prompts.json", prompts)
        save(args.output / "key.json", key)
    else:
        rows = score(load(args.key), load(args.replies))
        if args.summary:
            save(args.summary, paired_summary(rows, "0"))
        save(args.output, rows)


if __name__ == "__main__":
    main()
