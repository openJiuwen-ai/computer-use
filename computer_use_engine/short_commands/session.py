# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Serial, synchronous task state shared by iterable and queue-driven hosts."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import replace

from .protocol import Command, Parser


def steps(command: Command) -> Iterator[Command]:
    """Expand repetitions lazily so the host can stop between effects."""
    if command.repeat == 1:
        yield command
        return
    for i in range(command.repeat):
        yield replace(command, repeat=1, end=command.end if i + 1 == command.repeat else "|")


class CommandSession:
    """One task over an existing CommandExecutor. Only done or a quoted answer ends it."""

    def __init__(self, executor):
        self.executor = executor
        self.index = 0

    def reset(self):
        self.executor.reset()
        self.index = 0

    def failure(self, op, error):
        self.index += 1
        receipt = {"index": self.index, "op": op, "ok": False, "error": str(error)}
        for key in ("code", "effect", "target", "detail", "action_receipt", "impact", "scope_cleanup"):
            value = getattr(error, key, None)
            if value is not None:
                receipt[key] = value
        return receipt

    def execute(self, step: Command) -> dict:
        """Perform exactly one step and expose its outcome before any further work."""
        try:
            if step.op == "observe":
                self.executor.observe()
                data = {"status": "observed", "observed": True}
            elif step.op in ("answer", "finish"):
                data = {"answer": step.value}
            else:
                data = self.executor.execute(step)
        except Exception as exc:  # noqa: BLE001 - preserve SDK errors alongside the committed prefix
            return self.failure(step.op, exc)
        self.index += 1
        return {"ok": True, **data, "op": step.op, "index": self.index}

    def dispatch(self, command: Command) -> Iterator[dict]:
        for step in steps(command):
            receipt = self.execute(step)
            yield receipt
            if not receipt["ok"]:
                return
        if command.end == "observe" and not receipt.get("observed"):
            yield self.execute(Command("observe", end="observe"))

    def run(self, chunks: Iterable[str]) -> Iterator[dict]:
        """Consume one decision, retaining prior effects on malformed input or disconnection."""
        parser = Parser()
        terminal = False

        def commands():
            for chunk in chunks:
                yield from parser.feed(chunk)
            yield from parser.finish()

        try:
            for command in commands():
                terminal = command.end == "finish"
                for receipt in self.dispatch(command):
                    yield receipt
                    if not receipt["ok"]:
                        return
        except ValueError as error:
            yield self.failure("protocol", error)
        finally:
            if terminal:
                self.reset()
            else:
                self.executor.abort_stream()
