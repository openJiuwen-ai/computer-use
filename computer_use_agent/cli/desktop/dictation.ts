// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import { softBoundary, unfinishedTail } from "./clause-boundary";

type Change = {
  draft: string;
  event?: "update" | "hold" | "resume" | "final" | "failed";
  text?: string;
  version: number;
};

const quotes = new Map([
  ["“", "”"],
  ["‘", "’"],
  ["「", "」"],
  ["『", "』"],
  ['"', '"'],
  ["'", "'"],
]);
// Keep URL paths and queries together, including those after a bare domain.
const tokens = /(?:https?:\/\/|www\.|\.[a-z]{2,}(?=[/?#]))[^\s，。！？；“”‘’「」『』"']+(?<![,.!?;])|./gisu;
const meaningful = /[\p{L}\p{N}\p{S}]/u;
type Hypothesis = { key: string; boundaries: Set<number> };

function isPause(mark: string, before: string, after: string) {
  if (mark === "." && after && !/\s/u.test(after)) return false; // decimal, domain or filename
  if ((mark === "," || mark === "，") && /\d/.test(before) && /\d/.test(after)) return false;
  return /^[，。！？；,.!?;]$/u.test(mark);
}

// The decoder replaces the whole transcript. Compare spoken content but keep offsets in
// the original text, since spacing and pause marks may move across updates.
function scan(words: string, sent: string, previous?: Hypothesis) {
  let key = "";
  const boundaries = new Set<number>();
  let complete = "";
  let end = 0;
  let tail = words.length;
  let closing: string | undefined;
  for (const match of words.matchAll(tokens)) {
    const token = match[0];
    const index = match.index;
    const before = words[index - 1] ?? "";
    const after = words[index + 1] ?? "";
    if (closing) {
      const apostrophe = (token === "'" || token === "’") && /[a-z]/i.test(before) && /[a-z]/i.test(after);
      if (token === closing && !apostrophe) closing = undefined;
    } else {
      if (/^\s$/u.test(token)) continue;
      if (isPause(token, before, after)) {
        // The next partial can turn "3." or "1," into "3.14" or "1,000".
        if (!after && /\d/.test(before) && (token === "." || token === ",")) continue;
        // SenseVoice can append several marks to a truncated recording.
        // A second mark is not evidence that the next clause has started.
        const continued = after && meaningful.test(words.slice(index + 1));
        if (!continued && unfinishedTail(key, token)) continue;
        boundaries.add(key.length);
        // A shorter replacement (e.g. 李明 after 李明华) needs its own
        // confirmation, even if the next clause has already started.
        const aligned = key.startsWith(sent) || previous?.boundaries.has(key.length);
        if (key === previous?.key || (continued && aligned && previous?.key.startsWith(key))) {
          complete = key;
          end = index + 1;
        }
        continue;
      }
      if (token !== "'" || !/[a-z]/i.test(before)) closing = quotes.get(token);
    }
    if (key.length === sent.length) tail = index;
    key += token;
  }
  return { key, boundaries, complete, end, tail };
}

export class Dictation {
  private sent = "";
  private sentText = "";
  private version = 0;
  private held = false;
  private hypothesis?: Hypothesis;
  private words = "";
  private previous = "";
  reason = "";

  // Hypotheses from different voice selections cannot confirm one another.
  // Keep the submitted prefix, its revision and any outstanding correction.
  resetHypothesis() {
    this.hypothesis = undefined;
    this.words = this.previous = "";
  }

  // A silence notification is not another ASR hypothesis. It may advance a
  // stable phrase but must never validate a provisional rewrite.
  pause(quietMs: number): Change {
    this.reason = "";
    const { tail } = scan(this.words, this.sent);
    if (!this.words || this.held || quietMs < 200 || quietMs >= 1200)
      return { draft: this.words.slice(tail), version: this.version };
    return this.infer(tail, quietMs) ?? { draft: this.words.slice(tail), version: this.version };
  }

  private infer(from: number, quietMs: number): Change | undefined {
    const cut = softBoundary(this.words, this.previous, from, quietMs);
    if (!cut) return;
    const text = this.words.slice(0, cut.end).trimEnd();
    const { key } = scan(text, this.sent);
    if (!meaningful.test(key.slice(this.sent.length))) return;
    this.reason = cut.reason;
    return this.commit("update", key, text, this.words.slice(cut.end).trimStart());
  }

  get submitted() {
    return this.version > 0;
  }

  get submittedVersion() {
    return this.version;
  }

  get transcript() {
    return this.words;
  }

  interrupt(): Change {
    return { event: this.submitted ? "failed" : undefined, draft: "", version: this.version };
  }

  advance(words: string, final: boolean, quietMs = 0): Change {
    this.previous = this.words;
    this.words = words = words.trim();
    this.reason = final ? "终稿" : "标点";
    const current = scan(words, this.sent, this.hypothesis);
    this.hypothesis = current;
    const { key, complete, end, tail } = current;
    const version = this.version;
    // A blank preview breaks consecutive evidence above. It says nothing
    // about the submitted text, so it cannot start or release a hold.
    if (!meaningful.test(key)) {
      // Missing audio cannot resolve a disputed prefix. Keep it on hold in
      // case a late transcript arrives for this same utterance.
      if (final && this.held) return this.interrupt();
      if (final && this.submitted) {
        return { event: "final", text: this.sentText, draft: "", version: this.version };
      }
      return { draft: "", version };
    }
    if (final) return this.commit("final", key, words, "");

    const held = this.held;
    const draft = words.slice(end).trimStart();
    if (!key.startsWith(this.sent)) {
      // Confirm the changed clause, independent of a growing tail. A break
      // before the changed words cannot confirm an incomplete correction.
      const changed = !this.sent.startsWith(complete) || key === complete;
      if (held && changed && meaningful.test(complete)) {
        this.reason = "稳定更正";
        return this.commit("update", complete, words.slice(0, end), draft);
      }
      if (held && !complete) {
        const cut = softBoundary(words, this.previous, 0, 0);
        if (cut && this.previous.startsWith(words.slice(0, cut.end))) {
          const text = words.slice(0, cut.end);
          const replacement = scan(text, this.sent).key;
          if (!this.sent.startsWith(replacement) || replacement === key) {
            this.reason = "稳定更正";
            return this.commit("update", replacement, text, words.slice(cut.end).trimStart());
          }
        }
      }
      this.held = true;
      return held ? { draft, version } : { event: "hold", draft, version };
    }
    this.held = false;
    if (meaningful.test(complete.slice(this.sent.length))) {
      return this.commit("update", complete, words.slice(0, end), draft);
    }
    const inferred = this.infer(Math.max(end, tail), quietMs);
    if (inferred) return inferred;
    const remaining = meaningful.test(key.slice(this.sent.length)) ? words.slice(tail) : "";
    return held ? { event: "resume", draft: remaining, version } : { draft: remaining, version };
  }

  private commit(event: "update" | "final", key: string, text: string, draft: string): Change {
    this.held = false;
    if (this.sent !== key) this.version++;
    this.sent = key;
    this.sentText = text;
    return { event, text, draft, version: this.version };
  }
}
