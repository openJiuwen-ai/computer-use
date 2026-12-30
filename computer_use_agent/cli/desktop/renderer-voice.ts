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

function voiceAction(action: string) {
  if (action === "dismissModelNotice") {
    voiceState.modelNoticeDismissed = true;
    return;
  }
  if (action === "cancelVoice" && !savingVoice()) {
    voiceSetup = undefined;
    return;
  }
  if (!voiceEnabled() || voiceRestriction()) return;
  if (!voiceSetup && action === "voiceSettings") {
    voiceSetup = {};
    return voiceCommand(voiceSetup, "status");
  }
  const setup = voiceSetup;
  if (!setup || setup.pending || setup.choosing) return;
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

function voiceSettingsView() {
  const setup = voiceSetup!;
  const { pending, current, candidate } = setup;
  const selected = candidate ?? current;
  const restriction = voiceRestriction();
  const disabled = !!(restriction || pending || setup.choosing);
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
  return `<div class="row"><strong class="grow">SenseVoice Small</strong><span class="muted">${t("本机识别")}</span></div>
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
