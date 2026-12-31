# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""One ordered set of spoken instructions for an ordinary panel task."""

import asyncio
from dataclasses import dataclass


@dataclass
class Phrase:
    seq: int = 0
    version: int = 0
    text: str = ""
    holding: bool = False
    final: bool = False
    failed: bool = False
    interjection: bool = False
    seen: int = 0

    def describe(self, number):
        if self.failed:
            pause = "暂停此前可能受影响的待执行操作，等用户澄清。" if self.interjection else ""
            return (
                f"第{number}句识别失败。保留已有进度，禁止按本句未确认的内容继续操作。{pause}必要时只追问缺少的信息。"
            )
        phase = "终稿" if self.final else "未定稿"
        if self.seen and self.version != self.seen:
            phase += f"，替代第{self.seen}版"
        return f"第{number}句第{self.version}版（{phase}）{self.text}"


class SpeechInput:
    """The session owns one ordered instruction set. Decisions consume it at model boundaries."""

    def __init__(self, typed=""):
        self.typed = typed
        self._supplements = {}
        self.phrases = {}
        self._opening = set()
        self._ready = asyncio.Event()
        self._ready.set()
        self._updated = asyncio.Event()
        self.changed = False
        self.confirmed = False

    @classmethod
    def start(cls, event):
        guards = event.get("guards", [])
        if not isinstance(guards, list) or not all(isinstance(k, str) and k for k in guards):
            return None
        inputs = cls()
        if event.get("event") not in ("update", "final") or not inputs.receive(event):
            return None
        for capture in guards:
            inputs.gate(capture, True)
        return inputs

    def append(self, text):
        # Keep typed supplements in their original position when a phrase is corrected.
        self._supplements.setdefault(len(self.phrases), []).append(text)
        self.changed = True
        self._updated.set()

    @property
    def held(self):
        return not self._ready.is_set()

    @property
    def unfinished(self):
        return self.held or any(not (p.final or p.failed) for p in self.phrases.values())

    @property
    def blocked(self):
        # A confirmation with no change to the input does not supersede a running decision.
        return self.held or self.changed

    async def wait_ready(self):
        while self.held:
            await self._ready.wait()

    async def wait_settled(self):
        """Keep a provisional answer open until confirmation or a replacement decision."""
        while self.held or (self.unfinished and not self.changed):
            self._updated.clear()
            await self._updated.wait()

    def release(self):
        self._ready.set()
        self._updated.set()

    def gate(self, capture, waiting):
        if waiting:
            self._opening.add(capture)
        else:
            self._opening.discard(capture)
        if self._opening or any(p.holding for p in self.phrases.values()):
            self._ready.clear()
        else:
            self._ready.set()
        self._updated.set()

    def receive(self, event):
        """Return None for stale duplicates, False for malformed frames."""
        capture, key = event.get("capture"), event.get("utterance")
        seq, version = event.get("seq"), event.get("version")
        if not all(isinstance(k, str) and k for k in (capture, key)):
            return False
        if not all(isinstance(n, int) and not isinstance(n, bool) for n in (seq, version)):
            return False
        phrase = self.phrases.get((capture, key)) or Phrase(interjection=capture in self._opening)
        if phrase.final:
            return None
        if seq <= phrase.seq or version < phrase.version:
            return None
        kind = event.get("event")
        recovered = phrase.failed
        # A later transcript of the same sentence replaces the failure notice.
        if recovered and kind not in ("update", "final"):
            return None
        if kind in ("hold", "resume"):
            if not phrase.text or version != phrase.version:
                return False
            phrase.holding = kind == "hold"
        elif kind == "failed":
            phrase.failed = True
            phrase.holding = False
            self.changed = True
        elif kind in ("update", "final"):
            text = event.get("text")
            if not isinstance(text, str) or not text.strip() or version < 1:
                return False
            if version > phrase.version or recovered:
                self.changed = True
            elif kind == "final":
                self.confirmed = True
            else:
                return None
            phrase.failed = False
            phrase.text = text.strip()
            phrase.final = kind == "final"
            phrase.holding = False
        else:
            return False
        phrase.seq, phrase.version = seq, version
        self.phrases[capture, key] = phrase
        self.gate(capture, False)
        return True

    def take(self):
        if not (self.changed or self.confirmed):
            return ""
        lines = [self.typed] if self.typed else []
        lines.extend(self._supplements.get(0, ()))
        for number, phrase in enumerate(self.phrases.values(), 1):
            lines.append(phrase.describe(number))
            lines.extend(self._supplements.get(number, ()))
            phrase.seen = phrase.version
        self.changed = self.confirmed = False
        return "当前有效指令（同一句只采用最新版，先核对已有操作，不重复执行）\n" + "\n".join(lines)
