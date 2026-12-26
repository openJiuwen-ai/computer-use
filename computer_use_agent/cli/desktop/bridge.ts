// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import { randomUUID } from "node:crypto";

export type Frame = Record<string, unknown>;
type Send = (msg: Frame) => void;
export interface Ports {
  host: Send;
  view: Send;
  native: Send;
  releaseFocus(): void;
  foreground(): Promise<Frame>;
}

// The Python host owns model selection. The window keeps one active task and one microphone session.
export class Bridge {
  private generation?: string;
  private switching?: string;
  private revision = 0;
  private token = "";
  private pending = 0;
  private stopping = false;
  private busy = false;
  private capture = "";
  private preparing = false;
  private lastPhrase = 0;
  private currentPhrase = 0;
  private speaking = false;
  private utterance = "";
  private text = "";
  private waiting = false;
  private grants: Frame = {};
  private local: Frame = {};
  private opening?: Promise<void>;
  private realtime: boolean;
  constructor(
    private ports: Ports,
    private dev: boolean,
    realtime = false,
    private windows = false,
  ) {
    this.realtime = realtime;
  }

  private write(frame: Frame) {
    const message: Frame = { ...frame, generation: this.generation };
    const oversized = () => Buffer.byteLength(JSON.stringify(message)) >= 65536;
    if (oversized() && message.frontWindow && message.frontPid) delete message.frontTitle;
    if (oversized()) {
      const text = "指令或窗口信息过长，请缩短后重试。";
      if (message.action === "start" || message.type === "text") {
        this.busy = this.linked = false;
        if (message.type === "text") this.revision--;
        this.ports.view({ type: "error", id: this.token, text });
        this.token = "";
        if (this.capture) this.mute();
      } else this.ports.view({ type: "error", text });
      return;
    }
    this.ports.host(message);
  }

  private listen(error?: string) {
    this.ports.view({
      type: "voice",
      active: !!this.capture && !this.preparing,
      preparing: this.preparing,
      speaking: this.speaking,
      recordingFirst: this.realtime && this.speaking && !this.utterance,
      text: this.dev ? this.text : undefined,
      error,
      remaining: this.waiting ? 5 : undefined,
    });
  }

  private clearDeadline() {
    if (this.waiting && this.capture) this.ports.native({ action: "resume", capture: this.capture });
    this.waiting = false;
  }

  private followUp() {
    if (!this.capture || this.speaking || this.waiting) return;
    this.waiting = true;
    this.listen();
    this.ports.native({ action: "deadline", capture: this.capture });
  }

  private mute(error?: string) {
    this.linked = false;
    if (this.capture) {
      this.ports.native({ action: "mute", capture: this.capture });
      if (this.realtime && this.busy) {
        if (this.speaking && !this.utterance) {
          this.pending++;
          this.write({ action: "cancel", id: this.token });
          this.busy = false;
          this.ports.view({ type: "cancelled", id: this.token });
          this.token = "";
        } else this.write({ action: "end_listening", id: this.token });
      }
    }
    this.capture = this.utterance = "";
    this.preparing = false;
    this.speaking = false;
    this.clearDeadline();
    this.listen(error);
    this.text = "";
  }

  private async begin(text?: string, voice = false) {
    if ((this.busy && this.realtime) || this.switching) {
      this.ports.view({ type: "error", text: "请等待当前会话结束。" });
      return;
    }
    if (this.capture && this.realtime && !voice && !this.waiting) {
      this.ports.native({ action: "resume", capture: this.capture });
    }
    this.clearDeadline();
    this.busy = true;
    this.stopping = false;
    this.linked = !!this.capture;
    this.ports.releaseFocus();
    const id = (this.token = this.realtime ? randomUUID() : String(++this.revision));
    const kind = voice ? "voice" : "text";
    this.ports.view({ type: "started", id, kind, text: !voice || this.dev ? text : undefined });
    if (!this.realtime) {
      this.write({ type: "text", text });
      return;
    }
    const serial = ++this.pending;
    const target = await this.ports.foreground();
    if (serial !== this.pending) return;
    this.write({ action: "start", id, kind, text, listening: !!this.capture, ...target });
  }

  private stop() {
    this.pending++;
    if (!this.busy || this.stopping) return;
    this.stopping = true;
    if (this.realtime) {
      this.write({ action: "cancel", id: this.token });
      this.busy = false;
      this.ports.view({ type: "cancelled", id: this.token });
      this.token = "";
      if (this.capture) this.mute();
    } else {
      if (this.windows && this.speaking) {
        this.lastPhrase = this.currentPhrase;
        this.speaking = false;
        this.text = "";
        this.listen();
      }
      this.revision++;
      this.write({ type: "stop" });
    }
  }

  command(msg: Frame) {
    const { action, request } = msg;
    switch (action) {
      case "check_permissions":
      case "open_permission_guide":
        this.ports.native({ action: "permissions" });
        this.ports.host({ action, request });
        break;
      case "switch_mode":
      case "switch_model":
      case "new_session":
        if (this.busy || this.capture || this.switching || typeof request !== "string") {
          this.ports.view({
            type: action === "new_session" ? "session" : "mode",
            request,
            success: false,
            text: "请等待任务结束并关麦。",
          });
          return;
        }
        this.switching = request;
        this.write({ action, request, mode: msg.mode, modelId: msg.modelId });
        break;
      case "submit":
        if (typeof msg.text !== "string" || !msg.text.trim()) return;
        if (Buffer.byteLength(JSON.stringify(msg)) > 65000) {
          this.ports.view({ type: "error", text: "指令过长，请分段提交。" });
          return;
        }
        this.opening = this.begin(msg.text);
        break;
      case "interrupt":
        this.text = "";
        this.mute();
        this.stop();
        break;
      case "stop":
        this.stop();
        break;
      case "mic":
        if (this.windows && this.realtime) return;
        if (this.capture) {
          this.ports.releaseFocus();
          return this.mute();
        }
        if (this.switching) return;
        this.ports.releaseFocus();
        this.capture = randomUUID();
        this.preparing = this.windows;
        this.currentPhrase = this.lastPhrase = 0;
        this.listen();
        if (this.busy && this.realtime) this.write({ action: "monitor_on", id: this.token });
        this.ports.native({ action: "listen", realtime: this.realtime, activeTask: this.busy, capture: this.capture });
        break;
      case "finish_voice":
        this.ports.releaseFocus();
        if (this.capture) this.ports.native({ action: "finish", capture: this.capture });
        break;
    }
  }

  // Consume native messages in order, including buffered audio while resolving the initial foreground.
  async native(msg: Frame) {
    if (msg.type === "ready" && !this.windows) this.ports.native({ action: "permissions" });
    if (msg.type === "permissions") {
      this.local = { microphone: msg.microphone, speech: msg.speech };
      if (this.grants.type) this.ports.view({ ...this.grants, ...this.local, request: undefined });
      return;
    }
    if (msg.type === "unavailable" && this.capture) return this.mute("本机语音组件不可用。");
    if (msg.type === "start" && this.opening) await this.opening;
    if (!this.capture || msg.capture !== this.capture) return;
    if (this.windows && typeof msg.phrase === "number") {
      if (msg.phrase <= this.lastPhrase) return;
      this.currentPhrase = msg.phrase;
    }
    switch (msg.type) {
      case "ready":
        if (!this.preparing) return;
        this.preparing = false;
        this.listen();
        break;
      case "expired":
        if (this.waiting) this.mute();
        break;
      case "failure":
        this.mute(String(msg.error));
        break;
      case "activity":
        this.speaking = true;
        this.clearDeadline();
        this.listen();
        break;
      case "skipped":
        this.speaking = false;
        this.text = "";
        this.listen(String(msg.error));
        if (!this.busy && this.linked) this.mute(String(msg.error));
        break;
      case "transcript":
        this.text = String(msg.text || "");
        this.speaking = !msg.final;
        this.clearDeadline();
        if (msg.final) {
          if (typeof msg.phrase === "number") this.lastPhrase = msg.phrase;
          const text = this.text.trim();
          this.text = "";
          if (text && !this.stopping && (this.busy || (this.token && this.linked))) {
            this.busy = true;
            this.ports.view({ type: "resumed", id: this.token });
            this.write({ type: "speech", id: this.token, text, utterance: randomUUID() });
          } else if (text) await this.begin(text, true);
          else if (!this.busy && this.linked) this.mute();
        }
        this.listen();
        break;
      case "start":
        this.speaking = true;
        this.clearDeadline();
        if (!this.busy) await this.begin(undefined, true);
        else {
          this.ports.view({ type: "resumed", id: this.token });
          this.utterance = randomUUID();
          this.write({ action: "speech_start", id: this.token, utterance: this.utterance, capturedAt: msg.capturedAt });
        }
        this.listen();
        break;
      case "pcm":
        if (this.speaking)
          this.write({
            action: this.utterance ? "speech_audio" : "audio",
            id: this.token,
            utterance: this.utterance,
            pcm: msg.pcm,
          });
        break;
      case "finish":
        this.write({ action: this.utterance ? "speech_finish" : "finish", id: this.token, utterance: this.utterance });
        this.speaking = false;
        this.utterance = "";
        this.listen();
        break;
    }
  }

  private linked = false;
  private parts: string[] = [];

  host(msg: Frame) {
    // Python sends one receipt contiguously. Delay rendering until its final fragment.
    if (msg.type === "trace" && this.dev && typeof msg.text === "string") {
      if (msg.more) {
        this.parts.push(msg.text);
        return;
      }
      if (this.parts.length) msg = { ...msg, text: this.parts.join("") + msg.text };
    }
    this.parts = [];
    if (msg.type === "permissions") {
      this.grants = msg;
      this.ports.view({ ...msg, ...this.local });
      return;
    }
    if (msg.type === "mode" || msg.type === "session") {
      if (!this.switching || msg.request !== this.switching) return;
      this.switching = undefined;
      if (msg.success) {
        this.generation = String(msg.generation);
        this.revision = 0;
        this.linked = false;
        this.token = "";
        if (msg.type === "mode") {
          this.realtime = msg.mode === "realtime";
          if (this.windows) this.ports.native({ action: this.realtime ? "unload" : "warm" });
        }
      }
    }
    if (msg.generation !== this.generation) return;
    if (msg.type === "trace" && !this.dev) return;
    if (msg.id) {
      if (!this.realtime && this.stopping) {
        if (msg.id !== String(this.revision)) return;
        this.linked = false;
        msg = { ...msg, id: this.token, outcome: "stopped" };
      } else if (msg.id !== this.token) return;
      if (
        !this.stopping &&
        ((msg.type === "status" && msg.busy) || (msg.type === "speech" && msg.accepted) || msg.type === "replanning")
      ) {
        this.busy = true;
        if (this.waiting) {
          this.clearDeadline();
          this.listen();
        }
      }
      if (msg.type === "result") this.followUp();
      if (msg.type === "speech" && msg.accepted === false && !this.realtime) this.followUp();
      if (
        msg.type === "done" ||
        msg.type === "cancelled" ||
        msg.type === "error" ||
        (msg.type === "status" && !msg.busy)
      ) {
        this.busy = false;
        if (this.realtime && this.capture) this.mute();
        else if (!this.stopping) {
          this.linked = !!this.capture;
          this.followUp();
        }
      }
    }
    this.ports.view(msg);
  }
}
