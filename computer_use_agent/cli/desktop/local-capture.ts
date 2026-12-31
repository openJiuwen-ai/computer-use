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
  private recovering = false;
  private quietMs = 0;
  private pauseEnd = 0;
  private decodedEnd = 0;
  private points: { at: number; kind: string; text: string; reason: string; quietMs: number; version: number }[] = [];
  speaking = false;
  guarded = false;
  discarded = false;
  draft = "";

  constructor(
    readonly id: string,
    private dev = false,
  ) {}

  // The assistant uses one caption for both the submitted clause and the unfinished tail.
  get caption() {
    return this.draft && !this.discarded ? this.phrase.transcript : "";
  }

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
    this.quietMs = this.pauseEnd = this.decodedEnd = 0;
    this.draft = "";
  }

  accept(msg: Frame): { frame: Frame; changed: boolean } | undefined {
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
      this.quietMs = this.pauseEnd = this.decodedEnd = 0;
      this.draft = "";
    }
    // The capture clock can be ahead of the selected voice. Only apply a pause
    // to a hypothesis that covers its audio, in samples from this phrase's start.
    const pause = msg.type === "pause";
    const progress = msg.type === "progress";
    const end = typeof msg.endSample === "number" ? msg.endSample : 0;
    if (pause) {
      if (end && end < this.pauseEnd) return;
      this.quietMs = Number(msg.quietMs) || 0;
      this.pauseEnd = end;
      this.mark("pause");
      if (id && end) this.utterance = id;
    } else if (progress || msg.type === "transcript") {
      if (end && end < this.decodedEnd && !msg.final) return;
      if (msg.resetHypothesis) {
        this.phrase.resetHypothesis();
        this.draft = "";
      }
      this.decodedEnd = end;
    }
    const quiet = this.decodedEnd >= this.pauseEnd ? this.quietMs : 0;
    const boundary = pause || progress;
    if (boundary && (!quiet || !this.utterance || quiet >= 1200)) return;
    const final = !boundary && (msg.type !== "transcript" || msg.final === true);
    if (!this.utterance) this.utterance = id || randomUUID();
    const text = String(msg.text || "");
    if (!final && !boundary) {
      this.activity();
      this.mark("partial", text);
    }
    const previous = this.phrase.submittedVersion;
    const interrupted = msg.type === "failure" || msg.limitReached === true;
    const change = interrupted ? this.phrase.interrupt()
      : boundary ? this.phrase.pause(quiet) : this.phrase.advance(text, final, quiet);
    if (!boundary || change.event) this.draft = change.draft;
    const event = change.event ?? (final && this.guarded && this.speaking ? "failed" : undefined);
    // A drain after a failed recognition ends the capture, not another phrase.
    if (this.recovering && event === "failed") return;
    // A failure invalidates the submitted instructions. A transcript arriving
    // after that failure can restore them even at the same version.
    const changed = event === "failed" || change.version !== previous || (this.recovering && event === "final");
    if (event === "update") this.recovering = false;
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
    const delivery = frame && { frame, changed };
    if (final) {
      this.quietMs = this.pauseEnd = this.decodedEnd = 0;
      this.speaking = this.discarded = false;
      if (frame?.event === "failed") {
        this.recovering = true;
        this.draft = "";
        return delivery;
      }
      if (id) this.completed.add(id);
      if (!frame) this.points = [];
      this.seq = 0;
      this.utterance = "";
      this.phrase = new Dictation();
      this.recovering = false;
    }
    return delivery;
  }
}
