// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import { randomUUID } from "node:crypto";
import { Dictation } from "./dictation";
import type { Frame } from "./bridge";

// One capture can produce multiple phrases after its microphone has already closed.
export class LocalCapture {
  private phrase = new Dictation();
  private utterance = "";
  private completed = new Set<string>();
  private seq = 0;
  private timer?: NodeJS.Timeout;
  private discarded = false;
  private recovering = false;
  private quietMs = 0;
  private points: { at: number; kind: string; text: string; reason: string; quietMs: number; version: number }[] = [];
  speaking = false;
  guarded = false;
  draft = "";

  constructor(
    readonly id: string,
    private dev = false,
    private finalOnly = false,
  ) {}

  private mark(kind: string, text = "", reason = "", version = 0) {
    if (!this.dev || this.discarded) return;
    if (this.points.length >= 128) this.points.shift();
    this.points.push({ at: performance.now(), kind, text, reason, quietMs: this.quietMs, version });
  }

  // Pre-submit points belong to this capture, even if a different mic is draining.
  takePoints(origin: number) {
    return this.points.splice(0).map(({ at, ...point }) => ({ ...point, atMs: Math.round(at - origin) }));
  }

  // Start the short grace period only once audio is available. An absent
  // readiness callback must not suspend the earlier turn forever.
  guard(release: () => void, milliseconds = 4000) {
    this.guarded = true;
    clearTimeout(this.timer);
    this.timer = setTimeout(release, milliseconds);
    this.timer.unref();
  }

  release() {
    clearTimeout(this.timer);
    this.guarded = false;
  }

  activity() {
    if (!this.speaking) this.mark("activity");
    this.speaking = true;
    clearTimeout(this.timer);
  }

  discard() {
    this.release();
    this.points = [];
    this.discarded = this.speaking;
    this.recovering = false;
    this.draft = "";
  }

  accept(msg: Frame): Frame | undefined {
    const id = typeof msg.utterance === "string" ? msg.utterance : "";
    if (id && this.completed.has(id)) return;
    if (this.utterance && id && id !== this.utterance) {
      // A failed phrase stays open for a later transcript of the same sentence.
      // The next sentence closes that failure and starts a new phrase.
      if (!this.recovering) return;
      this.completed.add(this.utterance);
      this.utterance = "";
      this.seq = 0;
      this.phrase = new Dictation();
      this.recovering = false;
      this.draft = "";
    }
    const pause = msg.type === "pause";
    if (pause) {
      this.quietMs = Number(msg.quietMs) || 0;
      this.mark("pause");
      if (!this.quietMs || !this.utterance || this.quietMs >= 1200) return;
    }
    const final = !pause && (msg.type !== "transcript" || msg.final === true);
    if (!this.utterance) this.utterance = id || randomUUID();
    const text = String(msg.text || "");
    if (!final && !pause) {
      this.activity();
      this.mark("partial", text);
    }
    if (this.finalOnly && !final) {
      if (!pause) this.draft = text;
      return;
    }
    const change = pause ? this.phrase.pause(this.quietMs) : this.phrase.advance(text, final, this.quietMs);
    if (!pause || change.event) this.draft = change.draft;
    const event = change.event ?? (final && this.guarded && this.speaking ? "failed" : undefined);
    let frame: Frame | undefined;
    if (event && !this.discarded) {
      this.mark(event, change.text ?? "", event === "update" ? this.phrase.reason : "", change.version);
      frame = {
        type: "speech",
        capture: this.id,
        utterance: this.utterance,
        seq: ++this.seq,
        event,
        version: change.version,
        text: change.text,
      };
      this.release();
    }
    if (final) {
      this.quietMs = 0;
      this.speaking = this.discarded = false;
      if (frame?.event === "failed") {
        this.recovering = true;
        this.draft = "";
        return frame;
      }
      if (id) this.completed.add(id);
      if (!frame) this.points = [];
      this.seq = 0;
      this.utterance = "";
      this.phrase = new Dictation();
      this.recovering = false;
    }
    return frame;
  }
}
