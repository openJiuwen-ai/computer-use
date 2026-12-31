// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

interface VoiceDirectory {
  source: "local" | "default";
  directory: string;
  bundled?: boolean;
  state?: string;
}

type VoiceOperation = "status" | "check" | "save" | "import";

interface VoiceSetup {
  current?: VoiceDirectory;
  candidate?: VoiceDirectory;
  pending?: { request: string; op: VoiceOperation };
  choosing?: boolean;
  test?: { request: string; sample?: PanelEvent; peak?: PanelEvent };
  micError?: string;
  message?: string;
  warning?: boolean;
}

let voiceSetup: VoiceSetup | undefined;

function voiceCommand(setup: VoiceSetup, op: VoiceOperation, choice?: VoiceDirectory) {
  const request = crypto.randomUUID();
  setup.pending = { request, op };
  const target = choice?.source === "local"
    ? { source: "local", directory: choice.directory }
    : choice ? { source: "default" } : {};
  bridge.send({ action: "voice_settings", op, request, ...target });
}

async function chooseVoice(setup: VoiceSetup) {
  setup.choosing = true;
  try {
    const directory = await bridge.chooseVoiceDirectory();
    if (directory && voiceSetup === setup && !voiceRestriction()) {
      setup.candidate = { source: "local", directory };
      voiceCommand(setup, "check", setup.candidate);
    }
  } catch {
    setup.message = t("无法打开文件夹选择窗口，请重试。");
    setup.warning = true;
  } finally {
    setup.choosing = false;
    if (voiceSetup === setup) render();
  }
}

function savingVoice() {
  const op = voiceSetup?.pending?.op;
  return op === "save" || op === "import";
}

function stopMicTest() {
  if (!voiceSetup?.test) return;
  bridge.send({action: "mic_test", op: "stop", request: voiceSetup.test.request});
  voiceSetup.test = undefined;
}

function clearQuietInput() {
  voiceState.quietDraft = voiceState.quietCapture = voiceState.draftNotice = "";
  voiceState.lowInput = undefined;
}

function lowInputHint(sample: PanelEvent) {
  return sample.reason === "noise" ? t("背景声较强，请靠近麦克风或换到安静处。") :
    t("声音偏小，请靠近麦克风或调高输入音量。");
}

const supportsMicTest = () => bridge.windows || !isRealtime();

function voiceAction(action: string) {
  if (action === "insertQuiet" || action === "dismissQuiet") {
    if (action === "insertQuiet" && voiceState.quietDraft) {
      editor.value = [editor.value, voiceState.quietDraft].filter(Boolean).join("\n");
      ui.folded = false;
      if (voiceState.active) bridge.send({action: "insert_quiet", capture: voiceState.quietCapture});
    }
    clearQuietInput();
    return;
  }
  if (action === "dismissModelNotice") {
    voiceState.modelNoticeDismissed = true;
    return;
  }
  if (action === "cancelVoice" && !savingVoice()) {
    stopMicTest();
    voiceSetup = undefined;
    return;
  }
  if (action === "stopMicTest") return stopMicTest();
  if (!voiceEnabled() || voiceRestriction()) return;
  if (!voiceSetup && action === "voiceSettings") {
    voiceSetup = {};
    return voiceCommand(voiceSetup, "status");
  }
  const setup = voiceSetup;
  if (!setup || setup.pending || setup.choosing) return;
  if (action === "testMic" && supportsMicTest()) {
    stopMicTest();
    const request = crypto.randomUUID();
    setup.micError = undefined;
    setup.test = {request};
    bridge.send({action: "mic_test", op: "start", request});
    return;
  }
  if (setup.test) {
    if (action === "replayMic" && setup.test.sample?.done) {
      bridge.send({action: "mic_test", op: "replay", request: setup.test.request});
    }
    return;
  }
  if (action === "chooseVoice") return chooseVoice(setup);
  if (action === "defaultVoice") return voiceCommand(setup, "save", { source: "default", directory: "" });
  const selected = setup.candidate ?? setup.current;
  if (action === "checkVoice") return voiceCommand(setup, selected ? "check" : "status", selected);
  if (selected?.source !== "local" || selected.state !== "ready") return;
  if (action === "saveVoice") voiceCommand(setup, "save", selected);
  if (action === "importVoice") voiceCommand(setup, "import", selected);
}

function voiceResult(event: PanelEvent) {
  const setup = voiceSetup;
  if (event.type === "mic_sample") {
    if (!setup?.test || setup.test.request !== event.capture) return;
    if (event.error) {
      setup.micError = hostText(event.error);
      setup.test = undefined;
      return;
    }
    const test = setup.test;
    test.sample = event;
    if (event.vad && (!test.peak || Number(event.level) > Number(test.peak.level))) test.peak = event;
    return;
  }
  if (!setup?.pending || setup.pending.request !== event.request || setup.pending.op !== event.op) return;
  const { op } = setup.pending;
  setup.pending = undefined;
  const result: VoiceDirectory = {
    source: event.source === "local" ? "local" : "default",
    directory: asText(event.directory),
    bundled: event.bundled === true,
    state: asText(event.state),
  };
  setup.warning = !event.success || (result.source === "local" && result.state !== "ready");
  setup.message = op === "status" && !setup.warning ? "" : hostText(event.text);
  if (op === "check" && event.source === "default" && result.directory) {
    // The default may now resolve to a different location after a cache change.
    setup.current = result;
  } else if (op === "check" || (!event.success && event.source === "local" && result.state)) {
    // A failed probe can describe a proposed directory, never replace the saved source with it.
    const target = setup.candidate ?? setup.current;
    if (target) target.state = event.success ? "ready" : result.state || "invalid";
  } else if (event.success) {
    setup.current = result;
    setup.candidate = undefined;
    if (op !== "status") {
      voiceState.modelError = voiceState.modelStatus = "";
      if (op === "save") {
        setup.message = result.source === "local" ? t("已保存本地目录。") : t("已恢复默认模型。");
      }
    }
  }
}

let countdown = 0;
function voiceUpdate(event: PanelEvent) {
  if (!voiceEnabled()) return;
  switch (event.type) {
    case "started":
      // A queued text request can start just as the previous recording drains.
      if (event.kind !== "text" || !voiceState.draftNotice) clearQuietInput();
      return;
    case "low_input":
      voiceState.lowInput = event;
      if (ui.folded) tell(lowInputHint(event));
      return;
    case "quiet_draft":
      voiceState.draftNotice = "";
      voiceState.quietDraft = asText(event.text);
      voiceState.quietCapture = asText(event.capture);
      voiceState.lowInput = undefined;
      if (ui.folded) tell(t("已生成轻声草稿，展开后可核对。"));
      return;
  }
  // A draft can arrive after manual mute. A warm Mac mic reopens without a preparation event.
  if ((event.active && !voiceState.active) || event.preparing || event.speaking || event.error) clearQuietInput();
  else if (!event.active) voiceState.lowInput = undefined;
  voiceState.active = event.active === true;
  voiceState.preparing = event.preparing === true;
  voiceState.recordingFirst = voiceState.active && event.recordingFirst === true;
  voiceState.speaking = voiceState.active && event.speaking === true;
  voiceState.remaining = voiceState.active && typeof event.remaining === "number" ? event.remaining : 0;
  voiceState.preparationText = hostText(event.preparationText);
  window.clearInterval(countdown);
  if (dev && voiceState.remaining > 1) {
    // Countdown is presentation only. The host alone closes the microphone.
    countdown = window.setInterval(() => {
      voiceState.remaining--;
      if (voiceState.remaining <= 1) window.clearInterval(countdown);
      render();
    }, 1000);
  }
  const text = asText(event.text);
  voiceState.transcript = voiceState.active ? text : "";
  if (dev && !voiceState.active && text) editor.value = [editor.value, text].filter(Boolean).join("\n");
  // A failed model load can end a pending capture. Show the error only once.
  const error = hostText(event.error);
  if (!voiceState.active && error && asText(event.draft)) {
    voiceState.quietDraft = asText(event.draft);
    voiceState.draftNotice = error;
    settings.notice = "";
    if (ui.folded) tell(error);
    return;
  }
  if (!voiceState.modelError || error !== voiceState.modelError) settings.notice = error;
}

function voiceModelUpdate(event: PanelEvent) {
  voiceState.downloading = event.downloading === true;
  voiceState.modelError = hostText(event.error);
  voiceState.modelNotice = hostText(event.notice);
  voiceState.modelNoticeDismissed = false;
  // The worker sends a notice (possibly empty) after loading the verified files.
  const loaded = typeof event.notice === "string" && !event.error;
  voiceState.modelStatus = event.loading ? t("正在加载模型…") : loaded ? t("当前听写模型已加载") : "";
  if (loaded && voiceSetup?.current) voiceSetup.current.state = "ready";
}

function voiceDirectoryView(choice: VoiceDirectory, title: string) {
  const state = choice.state === "ready" ? t("校验通过") : choice.state === "missing" ? t("文件缺失") :
    choice.state === "invalid" ? t("校验失败") : t("待校验");
  const tone = choice.state === "ready" ? "accent-ink" : choice.state ? "warn" : "muted";
  return `<div class="voiceDirectory">
    <div class="row"><strong class="grow">${title}</strong><span class="${tone}">${state}</span></div>
    <div class="modelNote">${escapeText(choice.directory || t("目录未设置"))}</div>
  </div>`;
}

function levelDetails(sample: PanelEvent) {
  const value = (n: unknown) => typeof n === "number" ? String(n) : "—";
  const review = typeof sample.reviewGate === "number" ? ` · ${t("草稿门槛")} ${value(sample.reviewGate)} dBFS` : "";
  return `${t("底噪")} ${value(sample.floor)} dBFS · ${t("信噪比")} ${value(sample.snr)} dB · ${t("自动起句")} ${value(sample.gate)} dBFS${review}`;
}

function micMeter(test: NonNullable<VoiceSetup["test"]>) {
  const sample = test.sample;
  if (!sample) return t("正在打开麦克风…");
  const frame = sample.done && test.peak ? test.peak : sample;
  const level = Number(frame.level);
  const label = sample.done && test.peak ? t("人声峰值") : frame.vad ? t("检测到人声") : t("等待人声");
  const advice = !sample.done ? "" : !test.peak ? t("未检测到人声，请检查输入设备。") :
    level < Number(frame.gate) ? t("声音偏小，请靠近麦克风或调高输入音量。") : t("人声音量达到自动起句门槛。");
  return `<div class="modelNote">${escapeText(asText(sample.device))}</div>
    <div class="row"><span class="grow">${label}</span>${level} dBFS</div>
    <meter min="-72" max="0" value="${Math.max(-72, level)}" aria-label="${t("输入音量")}"></meter>
    <div class="modelNote">${levelDetails(frame)}</div>
    ${advice ? `<div role="status">${advice}</div>` : ""}`;
}

function microphoneView(setup: VoiceSetup, disabled: boolean) {
  if (!supportsMicTest()) return "";
  const test = setup.test;
  const sample = test?.sample;
  const start = t("测试麦克风");
  const stop = t("结束测试");
  const replay = t("回放");
  return `<div class="voiceDirectory">
    <div class="row"><strong class="grow">${t("麦克风")}</strong>
      ${test ? button("stopMicTest", stop, stop) : button("testMic", start, start, "", disabled)}
      ${sample?.done ? button("replayMic", replay, replay, "primary") : ""}
    </div>
    <div class="modelNote">${t("录制 5 秒，请先安静片刻再说话。录音仅供本机回放，结束测试后清除。")}</div>
    ${setup.micError ? `<span class="warn" role="status">${escapeText(setup.micError)}</span>` : ""}
    ${test ? `<div id="micMeter">${micMeter(test)}</div>` : ""}
  </div>`;
}

function voiceSettingsView() {
  const setup = voiceSetup!;
  const { pending, current, candidate } = setup;
  const selected = candidate ?? current;
  const restriction = voiceRestriction();
  const disabled = !!(restriction || pending || setup.choosing || setup.test);
  const busy = { status: t("正在检查当前模型…"), check: t("正在试加载并解码…"), save: t("正在保存…"), import: t("正在导入…") };
  const message = restriction || (pending ? busy[pending.op] : setup.message);
  const runtime = isRealtime() ? t("此设置仅用于普通模式听写。") : voiceState.modelError ||
    (voiceState.downloading ? t("正在下载默认模型…") : voiceState.modelStatus);
  const source = current?.source === "local" ? t("本地目录") : current?.bundled ? t("内置模型") : t("默认缓存");
  const hint = current?.bundled ? t("内置模型可离线使用。") :
    t("默认先用缓存，再用内置模型。均不可用时，普通模式会下载约 240 MB。");
  const local = selected?.source === "local";
  const invalid = disabled || selected?.state !== "ready";
  const retry = current?.source === "default" && !isRealtime() && !voiceState.downloading &&
    (voiceState.modelError || current.state !== "ready");
  const useLocal = candidate ? button("saveVoice", t("保存并直接使用"), t("保存目录并直接使用本地文件"), "primary", invalid)
    : isRealtime() ? "" : button("saveVoice", t("重新加载"), t("重新加载当前模型"), "primary", invalid);
  return `${microphoneView(setup, disabled)}
    <div class="row"><strong class="grow">SenseVoice Small</strong><span class="muted">${t("本机识别")}</span></div>
    ${current ? voiceDirectoryView(current, t("当前 · ") + source) : ""}
    ${runtime ? `<div class="${voiceState.modelError && !isRealtime() ? "warn" : "muted"}">${escapeText(runtime)}</div>` : ""}
    <p class="modelNote">${hint}${t("自备模型目录需含 model.int8.onnx（或 model.onnx）和 tokens.txt。校验时会试加载并解码，检查兼容性。")}</p>
    <div class="row modelActions">
      ${button("chooseVoice", t("选择本地目录…"), t("选择本地模型文件夹"), "", disabled)}
      ${button("checkVoice", t("重新校验"), candidate ? t("重新校验所选目录") : t("重新校验当前目录"), "", disabled)}
    </div>
    ${candidate ? voiceDirectoryView(candidate, t("所选目录 · 未保存")) : ""}
    ${local ? `<div class="row modelActions">
      ${button("importVoice", t("导入默认缓存"), t("将模型复制到默认缓存并使用"), "", invalid)}
      ${useLocal}
    </div>` : ""}
    ${current?.source === "local" || retry
      ? button("defaultVoice", retry ? t("重试默认模型") : t("恢复默认模型"), t("使用默认模型并按需自动下载"), "", disabled)
      : ""}
    <div role="status" class="${!pending && setup.warning ? "warn" : "accent-ink"}">${escapeText(message || "")}</div>`;
}
