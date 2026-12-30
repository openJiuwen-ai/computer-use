// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

const paths = {
  plus: "M12 4v16M4 12h16",
  tick: "M12 2a10 10 0 1 1 0 20 10 10 0 0 1 0-20M7.5 12l3 3 6-6",
  new: "M12 4H6a3 3 0 0 0-3 3v11a3 3 0 0 0 3 3h11a3 3 0 0 0 3-3v-6 M10 14l1-4 8-8 3 3-8 8z",
  close: "M5 5l14 14M19 5L5 19",
  fold: "M5 10l7-6 7 6M5 20l7-6 7 6",
  expand: "M5 5l7 6 7-6M5 15l7 6 7-6",
  down: "M5 9l7 7 7-7",
  right: "M9 5l7 7-7 7",
  left: "M15 5l-7 7 7 7",
  up: "M5 15l7-7 7 7",
  model: "M12 2 2 7.5 12 13l10-5.5zM2 12l10 5.5L22 12M2 16.5 12 22l10-5.5",
  shield: "M12 2C9 4 6 5 3.8 5.3V11c0 6 5.4 9 8.2 11 2.8-2 8.2-5 8.2-11V5.3C18 5 15 4 12 2ZM8.5 11.5l2.6 2.6 4.6-5",
  screen: "M4 4h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V6q0-2 2-2ZM12 18v3M8 21h8",
  mic: "M9 5a3 3 0 1 1 6 0v6a3 3 0 0 1-6 0ZM5 10v1a7 7 0 0 0 14 0v-1M12 18v4M9 22h6",
  micOff: "M2 2l20 20M9 4a3 3 0 0 1 6 1v6M9 9v2a3 3 0 0 0 4 3M5 10v1a7 7 0 0 0 11 6M19 10v1l-.4 2M12 18v4M9 22h6",
  send: "M12 20V4M5 11l7-7 7 7",
  term: "M4 6l6 6-6 6M12 18h8",
  check: "M4 12l5 5L20 6",
  copy: "M10 8h9a2 2 0 0 1 2 2v9q0 2-2 2h-9q-2 0-2-2v-9q0-2 2-2ZM15 5V4q0-2-2-2H5Q3 2 3 4v9q0 2 2 2h.3",
  reset: "M3 11a9 9 0 1 1 2 7M3 4v7h7",
  alert: "M12 8v5m0 3h.01M12 2a10 10 0 1 1 0 20 10 10 0 0 1 0-20",
  more: "M4 12h.1M12 12h.1M20 12h.1",
};

type SymbolName = keyof typeof paths | "stop";
const gap = '<span class="grow"></span>';
const divider = '<span class="vline"></span>';
const spinner = '<span class="spinner"></span>';
const escapeText = (s: string) =>
  s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
const valueOfMetric = (n?: number) => (n === undefined ? "—" : String(n));
const running = () => !!activeTask?.running;
const deferText = () =>
  (!settings.asyncAgent && running() && (!dev || isRealtime())) || (isRealtime() && voiceState.remaining > 0);
const timeLabel = (elapsed: number) =>
  `${String(Math.floor(elapsed / 60)).padStart(2, "0")}:${((Math.floor(elapsed * 10) % 600) / 10).toFixed(1).padStart(4, "0")}`;
function symbolPath(k: SymbolName, size = 16, style = "") {
  const shape =
    k === "stop"
      ? '<rect x="4" y="4" width="16" height="16" rx="3.5" fill="currentColor" stroke="none"/>'
      : `<path d="${paths[k]}" ${k === "more" ? 'stroke-width="3.5"' : ""}/>`;
  return `<svg aria-hidden="true" class="i ${style}" viewBox="0 0 24 24" width="${size}" height="${size}">${shape}</svg>`;
}
function button(action: string, html: string, title: string, style = "", disabled = false) {
  const label = escapeText(title);
  return `<button class="${style}" data-act="${action}" title="${label}" aria-label="${label}" ${disabled ? "disabled" : ""}>${html}</button>`;
}
function icon(action: string, key: SymbolName, title: string) {
  return button(action, symbolPath(key), title, "icon");
}
function pair(key: string, value: string, style = "") {
  return `<div class="kv"><span>${key}</span><span class="${style}">${escapeText(value)}</span></div>`;
}
function note(message: string) {
  return `<p class="note">${escapeText(message)}</p>`;
}
function bars() {
  return `<span aria-hidden="true" class="wave">${"<b></b>".repeat(dev ? 8 : 5)}</span>`;
}

const closeButton = button(
  "close",
  bridge.windows ? symbolPath("close", 17) : `<span>${symbolPath("close", 10)}</span>`,
  "关闭悬浮窗并停止任务",
  bridge.windows ? "winClose" : "windowClose",
);
const expandButton = icon("fold", "down", "展开悬浮窗");
const macOS = navigator.platform.startsWith("Mac");
const macOrWindows = macOS || bridge.windows;
const headerAction = macOrWindows && dev ? icon("fold", "fold", "收为状态条") : icon("commands", "more", "更多操作");
const headerActions = macOrWindows
  ? `<div class="headActions">${icon("new", "new", "新会话")}${headerAction}${bridge.windows ? closeButton : ""}</div>`
  : headerAction;
const heading = `${bridge.windows ? "" : closeButton}
  <div class="title">openJiuwen CUA${dev ? '<span class="dev">DEV</span>' : ""}</div>${headerActions}`;

function micButton() {
  if (!voiceEnabled()) return "";
  if (voiceState.preparing) return button("mic", spinner, "正在准备本机语音，点击取消准备", dev ? "mic" : "round");
  if (voiceState.downloading) return button("mic", spinner, "正在下载 SenseVoice Small 听写模型", dev ? "mic" : "round", true);
  const on = voiceState.active;
  const offLabel = voiceState.recordingFirst ? "关麦并取消未说完的首句" : running() ? "关麦，任务继续" : "关闭麦克风";
  if (on && !dev && !voiceState.preparing) {
    return button("mic", symbolPath("mic", 16) + bars(), offLabel, "round listening");
  }
  const style = dev ? (on ? "mic live" : "mic") : running() || editor.value.trim() ? "round mute" : "round";
  const label = on ? offLabel : isRealtime() ? "开启麦克风" : "开启本机听写";
  const glyph = dev && !on ? "micOff" : "mic";
  return button(
    "mic",
    symbolPath(glyph, !dev ? 16 : on ? 17 : 18),
    label,
    style,
    !on && (!settings.configured || !!settings.switching),
  );
}
function stopButton() {
  const title = !bridge.voice ? "停止任务" : isRealtime() ? "停止任务并关麦" : "停止任务并保持麦克风状态";
  if (dev) return button("stop", symbolPath("stop", 13) + "停止", title, "stop");
  if (ui.folded) return button("stop", symbolPath("stop", 18), title, "round stop");
  return button("stop", symbolPath("stop", 14) + "停止", title, "round stop labeled");
}
function submitButton(phrase = false) {
  const disabled = !phrase && (deferText() || !editor.value.trim() || !!settings.switching || !settings.configured);
  if (!dev && !livePanel() && disabled && !editor.value.trim()) return "";
  return button(
    phrase ? "finish_voice" : "submit",
    symbolPath("send", 18),
    phrase ? "立即发送本句并继续听" : "发送任务",
    dev ? "send" : "round send",
    disabled,
  );
}
function inputControls() {
  const speaking = dev && voiceState.speaking;
  const showSend = speaking || !running() || (dev ? !isRealtime() : settings.asyncAgent);
  return {
    mic: micButton(),
    stop: !livePanel() && running() ? stopButton() : "",
    send: showSend ? submitButton(speaking) : "",
  };
}
function foldedMiniStatus(task: PanelTask) {
  if (!ui.folded || task.running) return "";
  if (task.outcome === "needs_input") return task.phase;
  if (task.warning && (voiceState.active || voiceState.preparing || voiceState.downloading)) return task.phase;
  return "";
}

function foldedMiniStatusView(task: PanelTask) {
  const text = foldedMiniStatus(task);
  if (!text) return "";
  return `<span class="miniStatus ellipsis" role="status" title="${escapeText(text)}">${escapeText(text)}</span>`;
}

function inputHint() {
  if (livePanel()) {
    if (voiceState.speaking) return "正在听写…";
    if (voiceState.active) return "正在听，请说话…";
    if (voiceState.preparing || voiceState.downloading) return "正在准备听写…";
    if (running()) return "补充要求，或继续提问…";
    return visibleTask() ? "继续提问…" : "想让我做些什么？";
  }
  if (!dev) {
    if (settings.asyncAgent && running()) return "补充指令…";
    if (running() || voiceState.active || voiceState.preparing || voiceState.downloading) return "";
    const task = visibleTask();
    if (
      ui.folded &&
      task &&
      !task.running &&
      task.warning &&
      task.outcome !== "needs_input" &&
      !foldedMiniStatus(task)
    ) {
      return `${task.phase}，输入任务…`;
    }
    return "输入任务…";
  }
  if (voiceState.downloading) return "正在下载听写模型，可输入文字…";
  if (voiceState.preparing) return voiceState.preparationText || "正在准备本机语音…";
  if (running()) return "输入下一条任务…";
  if (visibleTask()) return "继续提问…";
  if (ui.folded || !bridge.voice) return "输入任务…";
  if (voiceState.active) {
    if (voiceState.speaking) return isRealtime() ? "正在发送语音…" : "正在听写…";
    return isRealtime() ? "正在听，请说话…" : "正在听，请说普通话…";
  }
  return "输入任务，或点麦克风说话…";
}

function permissionItems(): { name: string; granted: unknown; limitation?: string }[] {
  const { accessibility, screenCapture, input } = settings.permissions;
  if (macOS) {
    // macOS checks event posting separately but manages it under Accessibility.
    return [
      {
        name: "辅助功能",
        granted: accessibility === true ? input : accessibility,
        limitation: accessibility === true && input === false ? "无法模拟点击和按键" : undefined,
      },
      { name: "屏幕录制", granted: screenCapture },
    ];
  }
  return [
    { name: "辅助功能", granted: accessibility },
    { name: "屏幕采集", granted: screenCapture },
    { name: "键鼠输入", granted: input },
  ].filter(({ granted }) => granted !== undefined);
}
function permissionSummary() {
  const items = permissionItems();
  if (!items.length && typeof settings.permissions.ready === "boolean") {
    return { label: settings.permissions.ready ? "桌面就绪" : "桌面未就绪", missing: [], unknown: false };
  }
  const granted = items.filter((item) => item.granted === true).length;
  const missing = items.filter((item) => item.granted === false);
  const unknown = !items.length || granted + missing.length < items.length;
  const label = missing.length
    ? (missing[0].limitation ? `${missing[0].name}受限` : `缺少${missing[0].name}`) +
      (missing.length > 1 ? `等 ${missing.length} 项` : "")
    : unknown
      ? "权限未知"
      : `权限 ${granted}/${items.length}`;
  return { label, missing, unknown };
}
function environment() {
  const { label, missing, unknown } = permissionSummary();
  const down = symbolPath("down", 12);
  const model = modelName(settings.current);
  const trigger = button(
    "model",
    symbolPath("model", 15, "muted") + `<span class="name">${escapeText(model)}</span>` + down,
    model + " · 切换模型",
    "model",
  );
  const permissions = button(
    "perms",
    symbolPath(missing.length ? "alert" : "shield", 15, missing.length ? "warn" : unknown ? "muted" : "accent-ink") +
      label +
      down,
    "查看本机权限",
    missing.length ? "warn" : "",
  );
  const diagnostics = settings.asyncAgent && macOrWindows
    ? button("diagnostics", "运行日志" + down, "运行日志")
    : "";
  const voice = voiceEnabled()
    ? button("voiceSettings", "语音识别", voiceRestriction() || "语音识别", "", !!voiceRestriction())
    : "";
  return `<div class="row env">${trigger}${gap}${voice}${diagnostics}${permissions}</div>`;
}

function issueView() {
  if (voiceState.preparing && voiceState.preparationText) {
    return `<div class="issue">${symbolPath("mic", 15)}<span>${escapeText(voiceState.preparationText)}</span></div>`;
  }
  const error = settings.notice || settings.configError;
  const task = dev ? undefined : visibleTask();
  const warning = task?.warning && task.outcome !== "needs_input" ? task.phase : "";
  let text = error || (settings.switching ? "正在开启会话…" : warning);
  let action = error ? "dismiss" : !settings.switching && !running() ? "clear" : "";
  if (!text && !isRealtime() && voiceEnabled() && !voiceState.modelNoticeDismissed) {
    text = voiceState.modelError || voiceState.modelNotice;
    action = "dismissModelNotice";
  }
  if (!text) return "";
  return `<div class="issue">${symbolPath("alert", 15)}<span>${escapeText(text)}</span>${gap}${action ? icon(action, "close", "收起提示") : ""}</div>`;
}
function audioStatus() {
  if (voiceState.downloading) return "下载听写模型中";
  if (voiceState.preparing) return voiceState.preparationText || "正在准备语音";
  if (!voiceState.active) return "麦克风已关";
  if (voiceState.remaining) return `可追问 · ${voiceState.remaining} 秒`;
  if (!isRealtime()) return "本机听写 · SenseVoice Small";
  return voiceState.speaking ? "原声上传中" : "本机检测中";
}
function pictureStatus() {
  const task = visibleTask();
  if (!isRealtime() && !task?.vision) return "画面按需发送";
  if (!task) return "尚未发送画面";
  const name =
    task.vision === "unavailable" ? "采集失败" : task.vision === "capturing" ? "正在采集 " + task.source : task.source;
  return [name, task.frames !== undefined ? `已发 ${task.frames} 帧` : "等待首帧"].filter(Boolean).join(" · ");
}
function developerFooter() {
  const picture = escapeText(pictureStatus());
  const mic = voiceState.active;
  const audio = voiceEnabled()
    ? divider +
      `<span class="row ${mic ? "accent-ink" : ""}">${mic ? bars() : symbolPath("micOff", 13)}${audioStatus()}</span>`
    : "";
  return `<footer class="row foot">
    <span class="row source ${visibleTask()?.vision === "unavailable" ? "warn" : ""}">${symbolPath("screen", 14)}<span class="ellipsis" title="${picture}">${picture}</span></span>
    ${audio}${gap}${button("debug", symbolPath("term", 15) + "调试" + symbolPath(ui.debug ? "up" : "down", 12), "展开或收起调试详情", ui.debug ? "accent-ink" : "")}</footer>`;
}
function developerTask() {
  const task = visibleTask();
  const transcript = voiceState.transcript ? `<div class="transcript">${escapeText(voiceState.transcript)}</div>` : "";
  if (!task) return transcript;
  const title = task.question ? `<div class="question">${escapeText(task.question)}</div>` : "";
  const progress =
    task.running && !task.count ? task.progress : task.count !== undefined ? `${task.count} 次工具调用` : "";
  const reply = !task.running && task.reply ? `<div class="reply">${escapeText(task.reply)}</div>` : "";
  const glyph = task.warning ? symbolPath("alert", 14) : task.running ? spinner : symbolPath("check", 14);
  return `<hr><div class="task">${title}<div class="row progress">
    <span class="status ${task.warning ? "warn" : "accent-ink"}">${glyph}${task.phase}</span>${divider}
    <span class="grow ellipsis" title="${escapeText(progress)}">${escapeText(progress)}</span><span class="mono muted" data-clock></span>
    ${task.running ? "" : icon("result", "more", "管理本次结果")}</div>${reply}</div>${transcript}`;
}
function developerStrip() {
  const task = visibleTask();
  const phase = task?.phase || (voiceState.preparing ? "准备中" : voiceState.active ? "正在听" : "就绪");
  const description = task?.running
    ? task.count
      ? `${task.count} 次工具调用`
      : task.progress || (voiceEnabled() ? audioStatus() : "正在处理")
    : task?.question || "点击展开，输入指令";
  const content = `<div class="grow"><div class="row">
      <span class="status ${task?.warning ? "warn" : "accent-ink"}">${task?.running ? spinner : ""}${phase}</span>
      <span class="ellipsis">${escapeText(modelName(settings.current))}</span>${task ? '<span class="mono muted" data-clock></span>' : ""}</div>
      <div class="desc ellipsis">${escapeText(description)}</div></div>
      ${micButton()}${task?.running ? stopButton() : ""}${expandButton}`;
  return macOrWindows ? content : closeButton + content;
}
const panelClose = icon("close", "close", "关闭悬浮窗并停止任务");

function footer() {
  const model = settings.current;
  const name = model.id === "deepseek" && model.model === "deepseek-flash" ? "DeepSeek Flash"
    : model.id === "bailian" ? "Qwen4 35B" : model.model || modelName(model);
  return `<div class="brand">
    <svg width="17" height="17" viewBox="220 170 800 910" aria-hidden="true">
      <path fill="#3b7af3" d="M382 704l57 81 295 171 29 57-152 63-231-141Z"/>
      <path fill="#1857c7" d="M611 1076l123-120 29 57Z"/>
      <path fill="#8561ec" d="M228 407l208-123-47 248v406L226 835Z"/>
      <path fill="#b08bff" d="M228 407l131 98-132 132Z"/>
      <path fill="#987efa" d="M228 407l209-124 195 75-274 148Z"/>
      <path fill="#1683df" d="M804 388l209 15 1 363-174-90V514Z"/>
      <path fill="#1bcddd" d="M436 284l192-110 385 229v168L530 313Z"/>
      <path fill="#6ae4f1" d="M436 284l192-110-98 139Z"/>
      <path fill="#17b5da" d="M895 509l118-106v168Z"/>
      <path fill="#08bac8" d="M648 662l367 135-164 88-62 118Z"/>
      <path fill="#37dce1" d="M648 662l367 135-153 48Z"/>
      <path fill="#008eaf" d="M862 845l153-48-164 88Z"/>
    </svg><span>openJiuwen <b>CUA</b></span></div>` + gap +
    button("model", '<span class="ellipsis">' + escapeText(name) + "</span>" + symbolPath("down", 13),
      modelName(model), "choose", !!sessionRestriction()) + divider +
    icon("commands", "more", "更多操作") + panelClose;
}

function clockLabel(t: number) {
  return String(Math.floor(t / 60)).padStart(2, "0") + ":" + String(Math.floor(t % 60)).padStart(2, "0");
}

function activityLabel(task: PanelTask) {
  return task.stopping ? "正在停止" : ui.editing ? "等待输入结束" : task.progress || "观察中";
}

function activity(task?: PanelTask) {
  if (!task && !ui.folded) return "";
  const busy = task?.running;
  const label = !task ? "openJiuwen CUA" : busy ? ""
    : task.outcome === "stopped" ? "已停止" : task.warning ? "未完成" : "已完成";
  const signal = busy ? bars() : task ? symbolPath(task.warning ? "alert" : "check", 15) : "";
  const actions = busy
    ? button("resume_desktop", "继续", "保留草稿，继续执行") +
      button("interrupt", symbolPath("stop", 15), "停止任务", "halt")
    : task?.reply && !ui.folded ? icon("copy", "copy", "复制回复") +
      icon("collapseReply", task.collapsed ? "down" : "up", task.collapsed ? "展开回复" : "收起回复") : "";
  return '<div class="row activity">' + signal + '<span class="activity-label grow" role="status">' + label +
    '</span><span data-clock></span>' + actions + (ui.folded ? expandButton + panelClose : "") + '</div>';
}

// Never interpret model-produced HTML, links or scripts. Stream text, format only the confirmed reply.
function formattedReply(value: string) {
  return escapeText(value).replace(/^#{1,6} (.+)$/gm, "<strong>$1</strong>")
    .replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`\n]+)`/g, "<code>$1</code>").replace(/^[-*] /gm, "• ");
}

function releaseTask() {
  const task = visibleTask();
  if (livePanel()) return activity(task);
  if (task?.running) {
    if (ui.folded) return "";
    const said = task.question ? `<div class="question">${escapeText(task.question)}</div>` : "";
    const step = task.progress || task.phase;
    return `<div class="task">${said}<div class="row progress"><span class="status accent-ink">${spinner}<span class="step ellipsis" title="${escapeText(step)}">${escapeText(step)}</span></span></div></div>`;
  }
  if (task?.outcome === "needs_input") {
    if (ui.folded) return foldedMiniStatusView(task);
    return `<div class="issue clarification" role="status"><span>${escapeText(task.reply || task.phase)}</span>${gap}${icon("clear", "close", "收起追问")}</div>`;
  }
  if (!task?.warning) return "";
  if (ui.folded) return foldedMiniStatusView(task);
  const said = task.question ? `<div class="question">${escapeText(task.question)}</div>` : "";
  return `<div class="task">${said}<div class="issue" role="status"><span>${escapeText(task.phase)}</span>${gap}${icon("clear", "close", "收起提示")}</div></div>`;
}

function sessionRestriction() {
  const mic = voiceState.active || voiceState.preparing;
  if (running()) return mic ? "请先停止并关麦" : "请先结束任务";
  return mic ? "请先关麦" : "";
}

function voiceRestriction() {
  return settings.switching ? "正在切换会话" : sessionRestriction();
}

function popup() {
  const mod = macOS ? "⌘" : "Ctrl+";
  const item = (action: string, key: SymbolName, title: string, hint = "", disabled = false) =>
    button(action, `${symbolPath(key, 15)}${title}${gap}<span class="shortcut">${escapeText(hint)}</span>`, title, "", disabled);
  const voiceItem = (hint = "") => voiceEnabled()
    ? item("voiceSettings", "mic", "语音识别", voiceRestriction() || hint, !!voiceRestriction())
    : "";
  const option = (action: string, label: string, hint = "", selected = false, disabled = false) =>
    button(
      action,
      `${escapeText(label)}${gap}${hint ? `<small>${hint}</small>` : ""}${selected ? symbolPath("check", 14) : ""}`,
      label,
      selected ? "option on" : "option",
      disabled,
    );
  let title = "",
    body = "";
  switch (ui.menu) {
    case "commands": {
      if (livePanel()) {
        const restriction = sessionRestriction();
        return '<div class="pop commands" role="group" aria-label="更多操作">' +
          item("new", "new", "新建会话", mod + "N", !!restriction) +
          item("settings", "model", "设置", "›") +
          item("diagnostics", "term", "运行日志", "›") +
          item("fold", "fold", "收起浮窗") + "<hr>" +
          item("close", "close", running() ? "停止并退出" : "退出") + "</div>";
      }
      if (macOrWindows && dev) return "";
      const restriction = dev || macOrWindows ? "" : sessionRestriction();
      const newSession = macOrWindows ? "" : item("new", "new", "新会话", restriction || "Ctrl+N", !!restriction);
      const prefs = macOrWindows ? "" : item("prefs", "shield", "隐私说明…", "Ctrl+,");
      const extra = dev
        ? ""
        : item("model", "model", "模型", modelName(settings.current)) +
          voiceItem() +
          item("perms", "shield", "本机权限", permissionSummary().missing.length ? "需授权" : "");
      const diagnostics = settings.asyncAgent
        ? item("diagnostics", "term", "运行日志")
        : "";
      return `<div class="pop commands" role="group" aria-label="更多操作">
        ${dev ? "" : issueView()}
        ${newSession}${dev ? "<hr>" : ""}${item("fold", "fold", "收为状态条")}${dev ? "" : "<hr>"}
        ${extra}${diagnostics}${prefs}</div>`;
    }
    case "settings":
      title = "设置";
      body = item("model", "model", "模型与 API Key", "›") +
        voiceItem("›") +
        item("perms", "shield", "本机权限", permissionSummary().missing.length ? "需授权" : "") +
        item("prefs", "mic", "语音与隐私", mod + ",") +
        item("appearance", "screen", "外观", "›") +
        item("about", "alert", "关于 openJiuwen CUA");
      break;
    case "appearance":
      title = "外观";
      body = ["跟随系统", "浅色", "深色"].map((name, i) => option("theme-" + i, name, "", themeChoice === i)).join("");
      break;
    case "about":
      title = "openJiuwen CUA";
      body = note("使用截图和无障碍树观察桌面，通过全局键鼠执行任务。") +
        note(bridge.windows ? "任务期间可通过托盘停止。" : "任务期间可通过菜单栏或连按两次 Esc 停止。");
      break;
    case "diagnostics": {
      title = "运行日志";
      const restriction = sessionRestriction();
      body = note("本机自动记录模型原始输出、耗时、用量和操作结果。输出可能包含敏感内容，分享前请检查。");
      if (restriction) body += note(restriction);
      body += "<hr>" + item("export_diagnostics", "down", "导出本会话 ZIP", "", !!restriction);
      body += item("open_diagnostics", "right", "打开日志目录", "", !!restriction);
      break;
    }
    case "model": {
      title = "选择模型";
      const names = settings.models.map(modelName);
      const counts = new Map<string, number>();
      for (const name of names) counts.set(name, (counts.get(name) ?? 0) + 1);
      body = settings.models
        .map((m, j) => {
          const name = names[j];
          const label = counts.get(name) === 1 ? name : `${name} · ${m.id}`;
          const hint = settings.defaultModel === m.id ? "默认" : "";
          return option("model-" + j, label, hint, settings.current.id === m.id);
        })
        .join("");
      if (settings.manageModels) {
        const disabled = !!sessionRestriction() || !!settings.switching;
        body += "<hr>" + option("addModel", "添加模型", symbolPath("plus", 15), false, disabled) +
          option("manageModels", "管理模型", symbolPath("model", 15), false, disabled);
      }
      body += note(sessionRestriction() || "切换后开启新会话，保留各模型的草稿。");
      break;
    }
    case "perms":
      title = "本机权限";
      for (const { name, granted, limitation } of permissionItems()) {
        body += pair(
          name,
          limitation ?? (granted === true ? "已授权" : granted === false ? "未授权" : "未知"),
          granted === true ? "accent-ink" : granted === false ? "warn" : "",
        );
      }
      if (typeof settings.permissions.ready === "boolean")
        body += pair("桌面", settings.permissions.ready ? "就绪" : "未就绪");
      if (settings.permissions.desktopState) body += pair("桌面状态", asText(settings.permissions.desktopState));
      if (!body) body = note("暂无权限检查结果");
      if (settings.permissions.error) body += note(asText(settings.permissions.error));
      body += "<hr>";
      if (voiceEnabled() && bridge.windows) body += note("只输入文字时，无需语音权限。");
      body += option("refresh", settings.checking ? "检查中…" : "重新检查权限", symbolPath("reset", 14));
      if (voiceEnabled() && bridge.windows) body += note("开麦时检查设备。请在 Windows 麦克风隐私设置中允许桌面应用访问。");
      else if (macOS) body += option("guide", "打开授权引导", symbolPath("right", 14));
      break;
    case "prefs":
      if (macOrWindows && !livePanel()) return "";
      title = "隐私说明";
      body = pair("当前模型", settings.current.model || modelName(settings.current), "mono") + "<hr>";
      body += note("指令、任务画面和工具结果可能发送给模型。Esc 停止任务。");
      break;
    case "result":
      title = "本次结果";
      body =
        (activeTask?.reply ? option("copy", "复制回复", symbolPath("copy")) : "") +
        option("clear", "清除本次显示", "保留上下文");
      break;
    default:
      return "";
  }
  return `<div class="pop ${ui.menu === "model" ? "left" : ""}" role="dialog"><div class="row title">${title}${gap}${icon("back", "close", "收起菜单")}</div>${body}</div>`;
}
