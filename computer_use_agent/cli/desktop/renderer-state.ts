// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

type PanelEvent = Record<string, unknown>;
interface Window {
  panel: {
    dev: boolean;
    windows: boolean;
    voice: boolean;
    material: "translucent" | "solid";
    dropdown?(menu?: import("./dropdown").Dropdown): void;
    onMenuAction(callback: (action: string) => void): void;
    chooseVoiceDirectory(): Promise<string | undefined>;
    send(message: PanelEvent): void;
    onEvent(handler: (message: PanelEvent) => void): void;
    resize(width: number, height: number): void;
    close(): void;
    copy(text: string): void;
  };
}

interface ModelChoice {
  id: string;
  mode: string;
  label?: string;
  model?: string;
  protocol?: string;
  provider?: string;
  region?: string;
  workspaceId?: string;
  baseUrl?: string;
  hasKey?: boolean;
  editable?: boolean;
  capabilities?: PanelEvent;
}
interface ToolCall {
  id: string;
  name: string;
  args?: string;
  result?: string;
  state?: string;
}
interface Round {
  number: number;
  at: number;
  output: string;
  summary: string;
  tokens?: number;
  calls: Map<string, ToolCall>;
}
interface Timing {
  round: number;
  call?: ToolCall;
  start: number;
  end?: number;
  interrupted?: boolean;
}

const bridge = window.panel;
const dev = bridge.dev;
const drafts = new Map<string, string>();
const settings = {
  asyncAgent: false,
  diagnostics: false,
  incompleteLog: false,
  catalog: false,
  manageModels: false,
  execution: "foreground",
  reasoning: { high: true, fast: false },
  logStats: {} as PanelEvent,
  logPending: "",
  chatOnly: false,
  defaultModel: "",
  models: [] as ModelChoice[],
  current: { id: "", mode: "normal" } as ModelChoice,
  globalInput: undefined as unknown,
  configured: false,
  conversation: "",
  switching: "",
  checking: "",
  permissions: {} as PanelEvent,
  configError: "",
  notice: "",
};
const voiceState = {
  downloading: false,
  modelStatus: "",
  modelError: "",
  modelNotice: "",
  modelNoticeDismissed: false,
  lowInput: undefined as PanelEvent | undefined,
  quietDraft: "",
  quietCapture: "",
  draftNotice: "",
  active: false,
  preparing: false,
  preparationText: "",
  speaking: false,
  recordingFirst: false,
  transcript: "",
  remaining: 0,
};
const ui = { folded: false, debug: false, tab: 0, round: null as number | null, menu: "", editing: false };
const livePanel = () => !dev && settings.asyncAgent;
const phases = new Map([
  ["observing", "观察中"], ["waiting", "等待响应"], ["thinking", "思考中"],
  ["slowLink", "连接较慢"], ["slowModel", "模型响应较慢"], ["slowStream", "输出较慢"],
  ["acting", "操作中"], ["checking", "核对中"], ["updated", "已收到补充"], ["answering", "生成回复中"],
]);
const asText = (value: unknown) => (typeof value === "string" ? value : "");
const isRealtime = () => settings.current.mode === "realtime";
const desktopRealtime = (model: ModelChoice) =>
  settings.asyncAgent && (model.mode === "realtime" || model.protocol === "realtime");
const voiceEnabled = () => bridge.voice;
const modelName = (model: ModelChoice) => model.label?.trim() || model.model || "—";

function readReasoning(value: unknown) {
  const modes = value as PanelEvent | undefined;
  settings.reasoning = { high: modes?.high !== false, fast: modes?.fast === true };
}

function configure(event: PanelEvent) {
  readReasoning(event.reasoning);
  settings.asyncAgent = event.asyncAgent === true;
  settings.execution = settings.asyncAgent && event.executionMode === "background" ? "background" : "foreground";
  settings.diagnostics = settings.asyncAgent && event.diagnostics === true;
  settings.incompleteLog = false;
  const mode = asText(event.mode) || (event.type === "config" ? "realtime" : "normal");
  settings.manageModels = event.manageModels === true;
  settings.chatOnly = event.chatOnly === true;
  settings.defaultModel = asText(event.defaultModel);
  settings.catalog = Array.isArray(event.models) && (settings.manageModels || event.models.length > 0);
  settings.models = settings.catalog
    ? (event.models as ModelChoice[])
    : [
        { id: "normal", mode: "normal", model: asText(event.model), label: asText(event.model) || t("对话模型") },
        { id: "realtime", mode: "realtime", label: asText(event.profile) || t("语音对话模型") },
      ];
  const id = asText(event.modelId ?? mode);
  settings.current = settings.models.find((m) => m.id === id) ?? { id, mode };
  settings.globalInput = event.globalInput;
  settings.configured = event.configured !== false;
  settings.configError = hostText(event.configError);
  settings.conversation = asText(event.conversation) || asText(event.sessionId) || asText(event.generation);
}

const eventNames = new Map(
  Object.entries({
    started: t("任务开始"),
    resumed: t("继续任务"),
    ready: t("连接就绪"),
    thinking: t("思考中"),
    model_start: t("模型请求开始"),
    tool_start: t("工具计时开始"),
    executing: t("工具开始"),
    tool_finished: t("工具返回"),
    checking: t("核对中"),
    responding: t("回复中"),
    replanning: t("重新规划"),
    listening: t("正在听"),
    speech: t("补充指令"),
    cancelled: t("已停止"),
    error: t("异常"),
    done: t("结束"),
    result: t("返回结果"),
    status: t("状态更新"),
    call: t("工具调用"),
    output: t("模型输出"),
    summary: t("推理摘要"),
    text: t("回复片段"),
  }),
);
type PanelEventRow = { at: number; name: string; detail: string };

function speechPoint(point: PanelEvent): PanelEventRow | undefined {
  const { kind, atMs, quietMs, version } = point;
  if (typeof atMs !== "number" || !Number.isFinite(atMs)) return;
  const labels: Record<string, string> = {
    mic_open: t("开麦"),
    warm_start: t("预热开始"),
    warm_wait: t("首句等待预热"),
    warm_end: t("预热结束"),
    warm_skip: t("跳过预热"),
    warm_failed: t("预热失败"),
    cache_use: t("正式请求缓存"),
    activity: t("检测到人声"),
    partial: t("中间稿"),
    pause: quietMs ? t("停顿") : t("继续说话"),
    update: t("提前提交"),
    final: t("终稿"),
    hold: t("疑似改写"),
    resume: t("恢复原稿"),
    failed: t("识别失败"),
  };
  const name = labels[asText(kind)];
  if (!name) return;
  const parts = [
    asText(point.reason),
    version ? "v" + version : "",
    kind === "pause" && quietMs ? quietMs + "ms" : "",
    asText(point.text),
  ];
  return { at: atMs / 1000, name, detail: parts.filter(Boolean).join(" · ") };
}

const outcomes = new Map(
  Object.entries({
    completed: dev ? "模型核对通过" : "已完成",
    answered: "已回复",
    partial: "部分完成",
    blocked: "任务受阻",
    needs_input: "需要补充",
    unverified: "结果未核实",
    cancelled: "已停止",
    stopped: "已停止",
    error: "任务异常",
  }),
);

class PanelTask {
  private readonly dashscopeRealtime =
    desktopRealtime(settings.current) && settings.current.provider?.toLowerCase() === "dashscope";
  start = performance.now();
  collapsed = false;
  stopping = false;
  readonly rounds: Round[] = [];
  readonly timings: Timing[] = [];
  lastTimingAt = 0;
  lastTimingMs = 0;
  readonly events: PanelEventRow[] = [];
  readonly speech: PanelEventRow[] = [];
  end?: number;
  dismissed = false;
  reply = "";
  partial = "";
  progress = "";
  stepTitle = "";
  outcome = "";
  lastVoice = "";
  private readonly instructions = new Map<string, string>();
  source = "";
  vision = "";
  missingAX = false;
  uploadSlow = false;
  reason = "";
  frames?: number;
  calls?: number;
  corrections?: number;
  tokens?: number;
  invoked = 0;
  constructor(
    readonly id: string,
    message: PanelEvent,
  ) {
    this.addInstruction(message);
    if (dev) this.source = asText(message.frontApp);
    this.record(message);
  }
  get question() {
    return [...this.instructions.values()].join("\n");
  }
  private addInstruction(message: PanelEvent) {
    const text = asText(message.text);
    if (!text) return;
    if (message.kind === "voice" || message.utterance) this.lastVoice = text;
    // Windows numbers phrases from one every time the microphone opens.
    const key = message.utterance ? JSON.stringify([message.capture, message.utterance]) : String(this.instructions.size);
    this.instructions.set(key, text);
  }
  get elapsed() {
    return ((this.end ?? performance.now()) - this.start) / 1000;
  }
  get running() {
    return this.end === undefined;
  }
  get count() {
    return this.calls ?? (this.invoked || (this.rounds.length ? 0 : undefined));
  }
  get phase() {
    if (this.running) return this.vision === "unavailable" ? t("画面中断") : t("操作中");
    return t(outcomes.get(this.outcome) ?? (this.reply ? "已回复" : "已结束"));
  }
  get warning() {
    if (this.running) return this.vision === "unavailable";
    return !!this.outcome && !["completed", "answered"].includes(this.outcome);
  }
  get stopped() {
    return this.outcome === "stopped" || (this.dashscopeRealtime && this.outcome === "cancelled");
  }
  get activityResult() {
    if (this.stopped) return t("已停止");
    if (!this.warning) return t("已完成");
    if (!this.dashscopeRealtime || !outcomes.has(this.outcome)) return t("未完成");
    return this.outcome === "error" ? t("会话异常") : this.phase;
  }
  get selected() {
    return this.rounds.find((round) => round.number === ui.round) ?? this.rounds.at(-1);
  }

  private timing(message: PanelEvent, round: number, call?: ToolCall) {
    const { atMs, kind } = message;
    if (typeof atMs !== "number" || !Number.isFinite(atMs) || atMs < 0) return;
    const open = this.timings.find(
      (step) => step.round === round && step.call === call && step.end === undefined && !step.interrupted,
    );
    if (kind === "model_start" || kind === "tool_start") {
      if (open) open.interrupted = true;
      this.timings.push({ round, call, start: atMs });
    } else if (open && atMs >= open.start) open.end = atMs;
    else return;
    this.lastTimingAt = performance.now();
    this.lastTimingMs = atMs;
  }

  private trace(message: PanelEvent) {
    const number = message.round;
    if (typeof number !== "number") return;
    let round = this.rounds.find((item) => item.number === number);
    if (message.kind === "model_start") return this.timing(message, number);
    if (message.kind === "tool_start") {
      const call = round?.calls.get(asText(message.callId));
      if (call) this.timing(message, number, call);
      return;
    }
    if (!round) {
      round = { number, at: this.elapsed, output: "", summary: "", calls: new Map() };
      this.rounds.push(round);
    }
    const text = asText(message.text);
    if (message.kind === "output") {
      this.timing(message, number);
      round.output += text;
      if (typeof message.tokens === "number") round.tokens = message.tokens;
      this.tokens = this.rounds.some((item) => item.tokens === undefined)
        ? undefined
        : this.rounds.reduce((total, item) => total + (item.tokens ?? 0), 0);
    } else if (message.kind === "summary") round.summary += text;
    else {
      const id = asText(message.callId);
      if (!id) return;
      const call: ToolCall = round.calls.get(id) ?? { id, name: "" };
      if (message.name) call.name = asText(message.name);
      if (message.kind === "call") {
        if (call.args === undefined) this.invoked++;
        call.args = text;
      } else {
        this.timing(message, number, call);
        call.result = text;
        call.state = message.kind === "error" ? t("异常") : message.kind === "cancelled" ? t("已取消") : t("已返回");
      }
      round.calls.set(id, call);
    }
  }

  private record(message: PanelEvent) {
    if (!dev) return;
    const name = asText(message.type === "trace" ? message.kind : message.type);
    const detail = [
      asText(message.outcome) || (message.type === "trace" && name === "result" ? t("工具回执") : eventNames.get(name)),
      asText(message.callId),
      asText(message.state),
      asText(message.app),
      asText(message.reason),
      typeof message.frames === "number" ? message.frames + t(" 帧") : "",
    ]
      .filter(Boolean)
      .join(" · ");
    this.events.push({ at: this.elapsed, name, detail });
  }

  receive(message: PanelEvent) {
    const type = message.type;
    if (livePanel() && type === "stopping") {
      this.stopping = true;
      this.stepTitle = "";
      this.progress = t("正在停止");
      return;
    }
    if (type === "answer_delta") {
      if (livePanel() && this.running && !this.stopping) {
        this.partial += asText(message.text);
        this.progress = t("生成回复中");
      }
      return;
    }
    if (type === "trace" && message.kind === "cache") {
      if (dev) {
        const row = speechPoint({ kind: message.point, atMs: message.offsetMs ?? message.atMs, reason: message.reason });
        if (row) this.speech.push(row);
      }
      return;
    }
    if (type === "dictation") {
      if (dev && Array.isArray(message.points)) {
        for (const point of message.points) {
          const row = speechPoint(point);
          if (row) this.speech.push(row);
        }
        if (this.speech.length > 256) this.speech.splice(0, this.speech.length - 256);
      }
      return;
    }
    const resumed = type === "resumed" || (type === "speech" && message.accepted === true);
    if (resumed || type === "replanning" || (type === "status" && message.busy)) {
      // A queued turn can start without a terminal status for the stopped turn.
      if (this.stopping && message.outcome === "stopped") return;
      if (this.stopping) this.progress = "";
      this.stopping = false;
      if (livePanel()) this.partial = "";
      if (!this.running || type === "replanning") {
        this.partial = this.progress = "";
        this.calls = undefined;
      }
      this.end = undefined;
      this.dismissed = false;
      this.outcome = this.reply = "";
      // Busy status is the current step. The host speech receipt is not the spoken supplement.
      if (type === "resumed") this.addInstruction(message);
    }
    this.record(message);
    if (type === "trace") {
      if (dev) this.trace(message);
      return;
    }
    if (typeof message.calls === "number") this.calls = message.calls;
    if (typeof message.frames === "number") this.frames = message.frames;
    if (typeof message.corrections === "number") this.corrections = message.corrections;
    if (typeof message.tokens === "number") this.tokens = message.tokens;
    if (typeof message.uploadSlow === "boolean") this.uploadSlow = message.uploadSlow;
    if (typeof message.missingAX === "boolean") this.missingAX = message.missingAX;
    if (type === "vision" || message.visionState) {
      this.vision = asText(message.visionState || message.state);
      if (dev) {
        this.reason = asText(message.visionError || message.reason);
        if (message.source === "fallback") this.source = t("工具截图");
        else if (message.app) this.source = asText(message.app);
      }
    }
    if (dev && type === "text") this.partial += asText(message.text);
    if (type === "status" && message.busy && (dev || message.step === true)) {
      const phase = asText(message.phase);
      const background = livePanel() && settings.execution === "background";
      const native = background && (!phase || phase === "acting" || phase === "checking");
      const text = asText(message.text);
      const step = !livePanel() || (native && text) ? text : phases.get(phase);
      // Only a new tool call replaces the title. Untitled calls return to ordinary status text.
      if (background && phase === "acting") {
        this.stepTitle = text === "正在操作…" ? "" : text.trim();
      }
      if (step) this.progress = step;
    }
    if (type === "speech" && message.accepted === false) settings.notice = hostText(message.text);
    if (
      type === "result" ||
      type === "done" ||
      type === "cancelled" ||
      type === "error" ||
      (type === "status" && message.busy === false)
    ) {
      this.end ??= performance.now();
      this.stepTitle = "";
      for (const step of this.timings) {
        if (step.end === undefined) step.interrupted = true;
      }
      this.outcome = type === "cancelled" || type === "error" ? type : asText(message.outcome);
      if (!dev && settings.asyncAgent) {
        const messageText = ["error", "cancelled", "blocked", "unverified", "stopped"].includes(this.outcome)
          ? hostText(message.text) : asText(message.text);
        this.reply = this.warning && this.partial
          ? this.partial + t("\n\n（回复未完成）") + messageText
          : messageText;
        this.partial = "";
        this.stopping = false;
        return;
      }
      if (!dev) {
        // Keep this id for late acknowledgements and follow-ups, but return to the compact input on success.
        this.reply = this.outcome === "needs_input" ? asText(message.text) : "";
        if (!this.warning) this.dismissed = true;
        return;
      }
      const stopped = this.outcome === "cancelled" || this.outcome === "stopped";
      // A provisional streaming response is evidence only for a regular reply.
      const fallback = stopped
        ? t("已发出的操作可能生效，请先核对。")
        : this.warning
          ? t("请先检查桌面，避免重复操作。")
          : this.partial;
      const reply = asText(message.text) || fallback;
      this.reply = [reply, asText(message.detail)].filter(Boolean).join("\n");
    }
  }
}

let activeTask: PanelTask | undefined;
// Clearing the display must not sever the host's follow-up channel for this task id.
const visibleTask = () => (activeTask?.dismissed ? undefined : activeTask);
function clearTask() {
  activeTask = undefined;
  ui.round = null;
  settings.notice = "";
}
