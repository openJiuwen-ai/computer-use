// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import { randomUUID } from "node:crypto";
import { LocalCapture } from "./local-capture";

export type Frame = Record<string, unknown>;
type Send = (msg: Frame) => void;
const voiceDirectoryKey = "JIUWEN_CUA_ASR_MODEL_DIR";
export interface Ports {
  host: Send;
  view: Send;
  native: Send;
  releaseFocus(): void;
  passive?(active: boolean): void;
  foreground(): Promise<Frame>;
}

// The Python host owns model selection. The window keeps one active task and one microphone session.
export class Bridge {
  // Shared only by this panel's local decoders. Each spawn takes a fresh snapshot.
  readonly dictationEnv = { ...process.env };
  private pickedDirectory?: string;
  private voiceRequest?: { request: string; op: string };
  private generation?: string;
  private switching?: string;
  private revision = 0;
  private token = "";
  private taskStart = 0;
  private pending = 0;
  private stopping = false;
  private running = false;
  private get busy() { return this.running; }
  private set busy(active: boolean) {
    if (active === this.running) return;
    this.running = active;
    if (this.asyncAgent && !this.background) this.ports.passive?.(active);
  }
  private capture = "";
  private micTest = "";
  private drainingDraft = "";
  private preparing = false;
  private preparationText = "";
  private downloading = false;
  private speaking = false;
  private utterance = "";
  private text = "";
  private recordings = new Map<string, LocalCapture>();
  private queuedText = "";
  private waiting = false;
  private opening?: Promise<void>;
  private realtime: boolean;
  private asyncAgent = false;
  private background = false;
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
      if (message.action === "start" || message.type === "text" || message.start) {
        this.busy = this.linked = false;
        if (!this.realtime) this.revision--;
        this.ports.view({ type: "error", id: this.token, text });
        this.token = "";
        if (this.capture) this.mute();
      } else {
        if (message.type === "speech") {
          // A lost correction or final would leave the host waiting on the old version.
          // Keep the capture so a later smaller transcript of the same sentence can replace the failure.
          delete message.text;
          message.event = "failed";
          if (!oversized()) this.ports.host(message);
        }
        this.ports.view({ type: "error", text });
      }
      return;
    }
    this.ports.host(message);
  }

  private listen(error?: string, draft?: string) {
    this.ports.view({
      type: "voice",
      active: !!this.capture && !this.preparing,
      preparing: this.preparing,
      speaking: this.speaking,
      recordingFirst: this.realtime && this.speaking && !this.utterance,
      text: this.text,
      preparationText: this.preparationText,
      error,
      ...(draft ? { draft } : {}),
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

  private cancelLocal(keepMic = false) {
    this.queuedText = "";
    for (const [id, recording] of this.recordings) {
      recording.discard();
      if (keepMic && id === this.capture) continue;
      this.ports.native({ action: "mute", capture: id });
      this.recordings.delete(id);
    }
    this.text = "";
  }

  private discardCurrentCapture() {
    // Drop only this recording. Older captures can still finish their own drains.
    const recording = this.recordings.get(this.capture);
    this.ports.native({ action: "mute", capture: this.capture });
    if (recording) void this.dictationEvent(recording, { type: "drained" });
  }

  private mute(error?: string) {
    if (!this.realtime) this.cancelLocal();
    this.linked = false;
    if (this.capture && this.realtime) {
      this.ports.native({ action: "mute", capture: this.capture });
      if (this.busy) {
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
    this.preparationText = "";
    this.clearDeadline();
    this.listen(error);
    this.text = "";
  }

  private async begin(text?: string, voice = false, speech?: Frame) {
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
    this.linked = !!this.capture || !!speech;
    if (!this.background) this.ports.releaseFocus();
    const id = (this.token = this.realtime ? randomUUID() : String(++this.revision));
    this.taskStart = performance.now();
    const kind = voice ? "voice" : "text";
    this.ports.view({
      type: "started", id, kind, text,
      capture: speech?.capture, utterance: speech?.utterance,
    });
    if (!this.realtime) {
      if (speech) {
        const guards = [...this.recordings.values()].filter((r) => r.guarded).map((r) => r.id);
        this.write({ ...speech, id, start: true, guards });
      } else this.write({ type: "text", text });
      return;
    }
    const serial = ++this.pending;
    const target = this.asyncAgent && !this.background ? {} : await this.ports.foreground();
    if (serial !== this.pending) return;
    this.write({ action: "start", id, kind, text, listening: !!this.capture, ...target });
  }

  private stop() {
    this.pending++;
    this.queuedText = "";
    if (!this.busy || this.stopping) return;
    this.stopping = true;
    if (this.asyncAgent) this.ports.view({ type: "stopping", id: this.token });
    if (this.realtime) {
      this.write({ action: "cancel", id: this.token });
      this.busy = false;
      this.ports.view({ type: "cancelled", id: this.token });
      this.token = "";
      if (this.capture) this.mute();
    } else {
      this.cancelLocal(true);
      this.revision++;
      this.write({ type: "stop" });
    }
  }

  pickedVoiceDirectory(directory: string) {
    this.pickedDirectory = directory;
  }

  private voiceCommand(msg: Frame) {
    const { request, op, source, directory } = msg;
    const reject = (text: string) => this.ports.view({ type: "voice_settings", request, op, success: false, text });
    if (typeof request !== "string" || !request || typeof op !== "string" ||
        !["status", "check", "save", "import"].includes(op)) return reject("语音设置请求无效。");
    const change = op === "save" || op === "import";
    if (this.switching || (change && (this.busy || this.capture || this.recordings.size)))
      return reject("请等待任务结束并关麦。");
    const frame: Frame = { action: "voice_settings", request, op };
    if (op !== "status") {
      if (source === "local") {
        // Only the native picker and the saved configuration authorize local file access.
        if (typeof directory !== "string" || !directory ||
            (directory !== this.pickedDirectory && directory !== this.dictationEnv[voiceDirectoryKey]))
          return reject("请先选择本地模型目录。");
        frame.directory = directory;
      } else if (source !== "default" || op === "import") return reject("请选择本地模型目录。");
      frame.source = source;
    }
    if (Buffer.byteLength(JSON.stringify(frame)) > 65000) return reject("模型目录路径过长。");
    this.voiceRequest = { request, op };
    if (change) this.switching = request;
    this.write(frame);
  }

  private voiceResult(msg: Frame) {
    const pending = this.voiceRequest;
    if (!pending || pending.request !== msg.request || pending.op !== msg.op || msg.generation !== this.generation) return;
    this.voiceRequest = undefined;
    const change = pending.op === "save" || pending.op === "import";
    if (change) this.switching = undefined;
    this.ports.view(msg);
    if (!change || msg.success !== true) return;
    if (msg.source === "local" && typeof msg.directory === "string") this.dictationEnv[voiceDirectoryKey] = msg.directory;
    else delete this.dictationEnv[voiceDirectoryKey];
    if (this.realtime) return;
    this.downloading = false;
    this.ports.native({ action: "unload" });
    this.ports.view({ type: "voice_model", downloading: false, loading: true });
    this.ports.native({ action: "warm" });
  }

  private testMicrophone(msg: Frame) {
    const { request, op } = msg;
    if ((!this.windows && this.realtime) || typeof request !== "string" || !request) return;
    if (op === "start") {
      if (this.busy || this.switching || this.capture || this.recordings.size || this.micTest) {
        return this.ports.view({type: "mic_sample", capture: request, error: "请等待任务结束并关麦。"});
      }
      this.micTest = request;
      this.ports.native({action: "listen", testMic: true, capture: request});
    } else if (request === this.micTest && (op === "stop" || op === "replay")) {
      if (op === "stop") this.micTest = "";
      this.ports.native({action: op === "stop" ? "mute" : "replay", testMic: true, capture: request});
    }
  }

  command(msg: Frame) {
    const { action, request } = msg;
    switch (action) {
      case "mic_test":
        return this.testMicrophone(msg);
      case "voice_settings":
        return this.voiceCommand(msg);
      case "model_capabilities":
        if (this.asyncAgent) this.write({action, request, model:msg.model, baseUrl:msg.baseUrl, protocol:msg.protocol});
        break;
      case "activity_logs":
        if (this.asyncAgent) this.write({action, op:msg.op});
        break;
      case "open_diagnostics":
      case "export_diagnostics":
        if (this.asyncAgent && !this.switching && !this.busy) this.write({ action });
        break;
      case "check_permissions":
      case "open_permission_guide":
        this.ports.host({ action, request });
        break;
      case "set_reasoning":
        if (!this.asyncAgent || this.busy || this.capture || this.recordings.size || this.switching ||
            typeof request !== "string" || !["high", "fast"].includes(String(msg.stage)) || typeof msg.enabled !== "boolean") {
          this.ports.view({ type: "reasoning", request, success: false, text: "请等待任务结束并关麦。" });
          return;
        }
        this.switching = request;
        this.write({action, request, stage:msg.stage, enabled:msg.enabled});
        break;
      case "switch_execution":
        if (!this.asyncAgent || this.busy || this.capture || this.recordings.size || this.switching ||
            typeof request !== "string" || !["foreground", "background"].includes(String(msg.executionMode))) {
          this.ports.view({ type: "execution", request, success: false, text: "请等待任务结束并关麦。" });
          return;
        }
        this.switching = request;
        this.write({ action, request, executionMode: msg.executionMode });
        break;
      case "switch_mode":
      case "switch_model":
      case "new_session":
      case "save_model":
      case "test_model":
      case "default_model":
      case "delete_model": {
        const saveProfile = this.asyncAgent && action === "save_model" && msg.protocol === "realtime";
        const management = saveProfile || action === "test_model" || action === "default_model" || action === "delete_model";
        const type = management ? "model_result" : action === "new_session" ? "session" : "mode";
        if (this.busy || this.capture || this.recordings.size || this.switching || typeof request !== "string") {
          this.ports.view({ type, request, success: false, text: "请等待任务结束并关麦。" });
          return;
        }
        const frame: Frame = { action, request, modelId: msg.modelId };
        if (action === "save_model" || action === "test_model") {
          for (const field of ["label", "baseUrl", "model", "protocol", "apiKey", "clearKey", "provider", "region", "workspaceId"]) {
            if (field in msg) frame[field] = msg[field];
          }
        } else if (!management) {
          frame.mode = msg.mode;
          if (action === "new_session" && this.asyncAgent && msg.diagnostics === true) frame.diagnostics = true;
        }
        if (Buffer.byteLength(JSON.stringify(frame)) > 65000) {
          this.ports.view({ type, request, success: false, text: "模型配置过长，请缩短后重试。" });
          return;
        }
        this.switching = request;
        this.write(frame);
        break;
      }
      case "submit":
        if (typeof msg.text !== "string" || !msg.text.trim()) return;
        if (Buffer.byteLength(JSON.stringify(msg)) > 65000) {
          this.ports.view({ type: "error", text: "指令过长，请分段提交。" });
          return;
        }
        if (this.draining) {
          this.queuedText = msg.text;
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
      case "insert_quiet":
        if (!this.realtime && this.capture && this.capture === msg.capture && !this.speaking)
          this.discardCurrentCapture();
        return;
      case "mic":
        if (this.micTest) return;
        if (this.capture) {
          if (!this.background) this.ports.releaseFocus();
          if (this.realtime) return this.mute();
          if (this.preparing) return this.discardCurrentCapture();
          this.drainingDraft = this.capture;
          this.ports.native({ action: "drain", capture: this.capture });
          this.capture = this.text = "";
          this.preparing = this.speaking = this.waiting = false;
          return this.listen();
        }
        if (this.switching || this.downloading) return;
        if (!this.background) this.ports.releaseFocus();
        this.drainingDraft = "";
        this.capture = randomUUID();
        this.preparing = this.windows;
        if (!this.realtime) {
          this.write({ type: "mic_open", capture: this.capture });
          const recording = new LocalCapture(this.capture, this.dev);
          if (this.recordings.size || (this.busy && this.linked && !this.stopping)) {
            recording.guard(() => this.releaseGuard(recording));
            if (this.busy && !this.stopping) {
              this.write({ type: "speech_gate", id: this.token, capture: recording.id, waiting: true });
            }
          }
          this.recordings.set(recording.id, recording);
        }
        this.listen();
        if (this.busy && this.realtime) this.write({ action: "monitor_on", id: this.token });
        this.ports.native({ action: "listen", realtime: this.realtime, activeTask: this.busy, capture: this.capture });
        break;
      case "finish_voice":
        if (!this.background) this.ports.releaseFocus();
        if (this.capture) this.ports.native({ action: "finish", capture: this.capture });
        break;
    }
  }

  private get draining() {
    return this.recordings.size > (this.capture ? 1 : 0);
  }

  private flushText() {
    if (!this.queuedText || this.draining || this.busy) return;
    const text = this.queuedText;
    this.queuedText = "";
    this.opening = this.begin(text);
  }

  private releaseGuard(recording: LocalCapture) {
    if (!recording.guarded) return;
    recording.release();
    if (this.busy && !this.stopping) {
      this.write({ type: "speech_gate", id: this.token, capture: recording.id, waiting: false });
    }
  }

  private async dictationEvent(recording: LocalCapture, msg: Frame) {
    const active = recording.id === this.capture;
    if (msg.type === "quiet_draft" || msg.type === "low_input") {
      if (active || (msg.type === "quiet_draft" && recording.id === this.drainingDraft)) this.ports.view(msg);
      return;
    }
    if (msg.type === "preparing" && active) {
      this.preparing = true;
      return this.listen();
    }
    if (msg.type === "ready") {
      if (active && this.preparing) {
        this.preparing = false;
        this.listen();
      }
      if (recording.guarded && !recording.speaking) recording.guard(() => this.releaseGuard(recording), 300);
      return;
    }
    if (msg.type === "expired") {
      if (active && this.waiting) this.mute();
      return;
    }
    if (msg.type === "activity") recording.activity();
    const end = msg.type === "drained" || msg.type === "failure";
    // Stop discards a particular utterance. A new capture can precede the next task.
    const discarded = recording.discarded;
    const draft = msg.type === "failure" && !discarded && (active || recording.id === this.drainingDraft)
      && typeof msg.draft === "string" ? msg.draft.trim() : "";
    let error: string | undefined;
    if (msg.type === "transcript" || msg.type === "skipped" || msg.type === "pause" || msg.type === "progress" || end) {
      const delivery = recording.accept(msg);
      const frame = delivery?.frame;
      if (!frame && msg.type === "progress" && !msg.resetHypothesis) return;
      if (!discarded) {
        if ((msg.selectionFailed || end) && msg.error) error = String(msg.error);
        else if (frame?.event === "failed") error = "听写未完成，已执行的操作可能生效。";
        else if (msg.error && frame?.event !== "final" && frame?.event !== "update") error = String(msg.error);
      }
      if (delivery && !this.stopping && (this.busy || (this.token && this.linked))) {
        // A model error may precede the final transcript. The host still needs
        // the confirmation, but it won't run again or emit another terminal status.
        if (this.busy || delivery.changed) {
          this.busy = this.linked = true;
          const { text, capture, utterance } = delivery.frame;
          this.ports.view({ type: "resumed", id: this.token, text, capture, utterance });
        }
        this.write({ ...delivery.frame, id: this.token });
      } else if (frame?.text) await this.begin(String(frame.text), true, frame);
    }
    if (this.dev && this.busy && !this.stopping) {
      const points = recording.takePoints(this.taskStart);
      if (points.length) this.ports.view({ type: "dictation", id: this.token, points });
    }
    if (end) {
      this.releaseGuard(recording);
      this.recordings.delete(recording.id);
      if (active) {
        this.capture = "";
        this.preparing = false;
      }
      if (!this.busy && !this.recordings.size) this.linked = false;
    }
    if (active) {
      this.text = this.dev ? recording.draft : this.asyncAgent ? recording.caption : "";
      this.speaking = recording.speaking;
      this.clearDeadline();
    }
    if (active || error) this.listen(error, draft);
    if (end) this.flushText();
    if (!this.busy && this.linked && !this.stopping) this.followUp();
  }

  // Consume native messages in order, including buffered audio while resolving the initial foreground.
  async native(msg: Frame) {
    // On Mac, losing the native helper also ends the test. Windows tests own a separate worker.
    if (!this.windows && this.micTest && msg.type === "unavailable") {
      this.ports.view({ type: "mic_sample", capture: this.micTest, error: "麦克风测试中断，请重试。" });
      this.micTest = "";
    }
    if (msg.type === "mic_sample") {
      if (!this.micTest || msg.capture !== this.micTest) return;
      if (msg.error) this.micTest = "";
      return this.ports.view(msg);
    }
    if (msg.type === "voice_model") {
      if (!this.realtime) {
        this.downloading = msg.downloading === true;
        // A long download must not leave a pending request that opens the mic much later.
        if (this.downloading && this.capture && this.preparing) this.discardCurrentCapture();
        this.ports.view(msg);
      }
      return;
    }
    if (msg.type === "unavailable" && !this.realtime) {
      this.downloading = false;
      this.ports.view({ type: "voice_model", downloading: false, error: "听写模型准备中断，请重新开麦。" });
    }
    if (!this.realtime) {
      if (msg.type === "unavailable") {
        for (const recording of this.recordings.values()) {
          await this.dictationEvent(recording, { type: "failure", error: "本机语音组件不可用。" });
        }
      }
      const recording = this.recordings.get(String(msg.capture));
      if (recording) await this.dictationEvent(recording, msg);
      return;
    }
    if (msg.type === "unavailable" && this.capture) return this.mute("本机语音组件不可用。");
    if (msg.type === "start" && this.opening) await this.opening;
    if (!this.capture || msg.capture !== this.capture) return;
    switch (msg.type) {
      case "ready":
        this.preparing = false;
        this.preparationText = "";
        this.listen();
        break;
      case "prepare":
        this.preparing = true;
        this.preparationText = String(msg.text || "正在准备本机语音模型。");
        this.listen();
        break;
      case "expired":
        if (this.waiting) this.mute();
        break;
      case "failure":
        this.mute(String(msg.error));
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
    if (msg.type === "voice_settings") return this.voiceResult(msg);
    // Python sends one receipt contiguously. Delay rendering until its final fragment.
    if (msg.type === "trace" && this.dev && typeof msg.text === "string") {
      if (msg.more) {
        this.parts.push(msg.text);
        return;
      }
      if (this.parts.length) msg = { ...msg, text: this.parts.join("") + msg.text };
    }
    this.parts = [];
    if (msg.type === "permissions") return this.ports.view(msg);
    if (msg.type === "execution") {
      if (!this.switching || msg.request !== this.switching || msg.generation !== this.generation) return;
      this.switching = undefined;
      if (msg.success) {
        this.background = msg.executionMode === "background";
        this.token = "";
        this.linked = this.stopping = false;
      }
      return this.ports.view(msg);
    }
    if (msg.type === "model_result" || msg.type === "reasoning") {
      if (!this.switching || msg.request !== this.switching || msg.generation !== this.generation) return;
      this.switching = undefined;
      return this.ports.view(msg);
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
          if (this.realtime) {
            this.downloading = false;
            this.ports.view({ type: "voice_model", downloading: false });
          }
          this.ports.native({ action: this.realtime ? "unload" : "warm" });
        }
      }
    }
    if (msg.generation !== this.generation) return;
    if ((msg.type === "mode" && msg.success) || (msg.type === "status" && !msg.id) || msg.type === "config") {
      this.asyncAgent = msg.asyncAgent === true;
      this.background = this.asyncAgent && msg.executionMode === "background";
    }
    if (msg.type === "status" && !msg.id && msg.configured === false) {
      // The user may have submitted while the host was still constructing its first client.
      if (this.capture || this.recordings.size) this.mute();
      if (this.busy) {
        this.ports.view({ type: "error", id: this.token, text: msg.configError, restoreDraft: true });
        this.busy = this.linked = this.stopping = false;
        this.token = "";
      }
    }
    if (msg.type === "trace" && !this.dev) return;
    if (msg.id) {
      if (msg.type === "answer_delta" && (!this.busy || this.stopping)) return;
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
          // The host's physical stop shortcut bypasses command("stop"). Its late
          // transcript must not restart the stopped instruction.
          if (this.asyncAgent && !this.realtime && msg.outcome === "stopped") this.cancelLocal(true);
          this.linked = !!this.capture || !!this.recordings.size;
          this.followUp();
        }
      }
    }
    this.ports.view(msg);
    this.flushText();
  }
}
