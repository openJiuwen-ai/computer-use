// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

const editor = document.querySelector("textarea")!;
const provider = document.querySelector<HTMLSelectElement>("#provider")!;
const apiKey = document.querySelector<HTMLInputElement>("#apiKey")!;
const baseUrl = document.querySelector<HTMLInputElement>("#baseUrl")!;
const customModel = document.querySelector<HTMLInputElement>("#customModel")!;
const rootPanel = document.querySelector<HTMLElement>(".panel")!;
const headerBar = document.querySelector("header")!;
headerBar.innerHTML = heading;
const newSessionButton = headerBar.querySelector<HTMLButtonElement>("[data-act=new]");
const element = (id: string) => document.getElementById(id)!;
const toast = element("toast");
let toastTimer = 0;
let lastSize = "";
let submitted = "";
let passive = false;
function tell(text: string) {
  window.clearTimeout(toastTimer);
  toast.textContent = text;
  toast.hidden = false;
  toastTimer = window.setTimeout(() => (toast.hidden = true), 2000);
}

// Do not replace the editor during streaming. The DOM owns the IME session, selection and undo stack.
const markup = new WeakMap<HTMLElement, string>();
function update(target: HTMLElement, html: string) {
  if (markup.get(target) === html) return;
  const previous = target.querySelector(".originals, .timeline, .timings");
  const position = previous?.scrollTop || 0;
  const follow = !previous || previous.scrollTop + previous.clientHeight >= previous.scrollHeight - 2;
  target.innerHTML = html;
  markup.set(target, html);
  const next = target.querySelector(".originals, .timeline, .timings");
  if (next && previous?.className === next.className) next.scrollTop = position;
  if (next?.matches(".timeline, .timings") && follow) next.scrollTop = next.scrollHeight;
  for (const wave of target.querySelectorAll(".wave")) {
    const heights = dev ? [4, 9, 15, 8, 12, 6, 10, 4] : [6, 11, 16, 10, 6];
    wave.querySelectorAll("b").forEach((bar, j) => {
      bar.style.height = heights[j] + "px";
      bar.style.animationDelay = -j * (dev ? 0.53 : 0.31) + "s";
    });
  }
}
function tick() {
  if ((!dev && !passive) || !activeTask || activeTask.dismissed) return;
  const clock = rootPanel.querySelector("[data-clock]");
  const duration = rootPanel.querySelector("[data-duration]");
  if (clock) clock.textContent = timeLabel(activeTask.elapsed);
  if (duration) duration.textContent = activeTask.elapsed.toFixed(1) + "s";
  const axis = rootPanel.querySelector<HTMLElement>("[data-axis]");
  const steps = activeTask.timings;
  if (axis && activeTask.running && steps.some((step) => step.end === undefined && !step.interrupted)) {
    // Only extrapolate open bars. Completed spans and their offsets use the host clock exclusively.
    const origin = Number(axis.dataset.origin);
    const ms = Math.max(
      Number(axis.dataset.axis),
      activeTask.lastTimingMs + performance.now() - activeTask.lastTimingAt,
    );
    axis.textContent = durationLabel(ms);
    const shares = timingShares(steps, ms);
    rootPanel.querySelector("[data-model-share]")!.textContent = shares.model;
    rootPanel.querySelector("[data-tool-share]")!.textContent = shares.tool;
    rootPanel.querySelector("[data-model-time]")!.textContent = shares.modelTime;
    rootPanel.querySelector("[data-tool-time]")!.textContent = shares.toolTime;
    rootPanel.querySelectorAll(".timings svg").forEach((bar) => {
      bar.setAttribute("viewBox", `${origin} 0 ${ms - origin} 10`);
      if (!bar.hasAttribute("data-step")) return;
      const i = Number(bar.getAttribute("data-step"));
      if (steps[i].end === undefined && !steps[i].interrupted) {
        bar.firstElementChild!.setAttribute("width", String(ms - steps[i].start));
      }
    });
  }
}
const panelWidth = dev ? 424 : bridge.windows ? 380 : 300;
function fitWindow() {
  const width = ui.folded && !passive && !dev && !macOrWindows ? 246 : panelWidth;
  rootPanel.style.width = width + "px";
  if (!passive && !element("editor").hidden) {
    editor.style.height = "21px";
    if (editor.value) editor.style.height = Math.min(63, Math.max(21, editor.scrollHeight)) + "px";
  }
  let height = Math.round(rootPanel.getBoundingClientRect().height);
  const pop = document.querySelector<HTMLElement>(".pop");
  if (!passive && pop) {
    if (!dev || running()) pop.style.top = height + "px";
    height = Math.max(height, pop.offsetTop + pop.offsetHeight + 9);
  }
  const size = width + "x" + height;
  if (lastSize !== size) bridge.resize(width, height);
  lastSize = size;
}
let dropdown: import("./dropdown").Dropdown | undefined;
let menuOpener = "";
function renderMenu() {
  const html = popup();
  if (!bridge.dropdown) return update(element("menu"), html);
  // Permissions can open directly from the panel or as a submenu of More.
  const selector = "[data-act=commands], [data-act=model], [data-act=perms], [data-act=result], [data-act=diagnostics]";
  let trigger: HTMLElement | undefined;
  for (const button of rootPanel.querySelectorAll<HTMLElement>(selector)) {
    const expanded = !!html && button.dataset.act === menuOpener;
    button.setAttribute("aria-haspopup", button.dataset.act === "commands" ? "menu" : "dialog");
    button.setAttribute("aria-expanded", String(expanded));
    if (expanded) trigger = button;
  }
  if (!trigger) {
    if (dropdown) bridge.dropdown();
    dropdown = undefined;
    return;
  }
  const rect = trigger.getBoundingClientRect();
  const alignLeft = trigger.dataset.act === "model";
  const x = Math.round(alignLeft ? rect.left : rect.right);
  const top = Math.round(rect.top);
  const bottom = Math.round(rect.bottom);
  if (dropdown?.html === html && dropdown.x === x && dropdown.top === top && dropdown.bottom === bottom &&
      dropdown.alignLeft === alignLeft) return;
  dropdown = { html, x, top, bottom, alignLeft };
  bridge.dropdown(dropdown);
}
function render() {
  if (passive) {
    rootPanel.className = "panel release passive";
    update(element("passive"), passiveStatus());
    tick();
    fitWindow();
    return;
  }
  update(element("passive"), "");
  const setup = !!ui.setup;
  if (setup) ui.folded = false;
  rootPanel.className = `panel ${dev ? "developer" : "release"}${ui.folded ? " folded" : ""}`;
  headerBar.hidden = ui.folded;
  if (newSessionButton) {
    const restriction = settings.switching ? "正在开启会话" : sessionRestriction();
    newSessionButton.disabled = !!restriction;
    newSessionButton.title = `新会话（${restriction || (bridge.windows ? "Ctrl+N" : "⌘N")}）`;
  }
  update(element("environment"), dev && !ui.folded ? environment() : "");
  update(element("issue"), (dev || setup || (settings.asyncAgent && settings.notice)) && !ui.folded ? issueView() : "");
  element("credentials").hidden = !setup;
  element("content").hidden = setup;
  if (setup) {
    update(provider, settings.models.map((m) => `<option value="${escapeText(m.id)}">${escapeText(modelName(m))}</option>`).join(""));
    provider.value = ui.setup;
    element("customFields").hidden = ui.setup !== "custom";
    apiKey.placeholder = ui.setup === "custom" ? "服务无需认证时可留空" : "";
    element("cancelKey").hidden = !settings.configured;
    (element("applyKey") as HTMLButtonElement).disabled = !!settings.switching;
  } else apiKey.value = "";
  const missingAX = visibleTask()?.missingAX;
  const scope = settings.asyncAgent && !setup && (settings.diagnostics || (!ui.folded && (!running() || missingAX)));
  const logStatus = settings.incompleteLog ? "日志不完整" : "● 诊断记录中";
  update(
    element("scope"),
    scope
      ? `<div class="row">${settings.diagnostics ? `<span class="warn">${logStatus}</span>` : ""}
        ${missingAX ? '<span class="warn">本轮有观察仅含截图</span>' : settings.diagnostics ? "全局键鼠" : "全局键鼠 · 截图与无障碍树"}
        ${dev && !ui.folded ? "" : button("perms", escapeText(permissionSummary().label), "查看本机权限", "accent-ink")}</div>`
      : "",
  );
  const mini = ui.folded && !dev;
  element("content").className = dev ? "" : mini ? "mini" : "body";
  update(element("miniClose"), mini && !macOrWindows ? closeButton : "");
  update(element("miniExpand"), mini ? expandButton : "");
  update(
    element("task"),
    dev ? (ui.folded ? `<div class="row strip">${developerStrip()}</div>` : developerTask()) : releaseTask(),
  );
  const hideInput = mini && visibleTask()?.outcome === "needs_input";
  element("editor").hidden = dev ? ui.folded : hideInput;
  element("editor").className = dev ? "compose" : "field";
  editor.placeholder = inputHint();
  element("controls").className = dev ? "row controls" : "";
  update(element("controls"), element("editor").hidden ? "" : inputControls());
  update(element("foot"), dev && !ui.folded ? developerFooter() : "");
  update(element("debug"), dev && !ui.folded && ui.debug ? debugView() : "");
  renderMenu();
  tick();
  fitWindow();
}
function checkPermissions(guide = false) {
  if (settings.checking) return;
  settings.checking = crypto.randomUUID();
  bridge.send({ action: guide ? "open_permission_guide" : "check_permissions", request: settings.checking });
}
function selectModel(model?: ModelChoice, diagnostics = false) {
  if (settings.switching || ui.setup) return;
  const restriction = sessionRestriction();
  if (restriction) {
    if (dev) tell(restriction);
    return;
  }
  if (model && settings.asyncAgent && !model.ready) {
    ui.setup = model.id;
    return;
  }
  if (model && model.id === settings.current.id) return;
  const request = crypto.randomUUID();
  settings.switching = request;
  if (!model) bridge.send({ action: "new_session", request, diagnostics });
  else if (settings.catalog) bridge.send({ action: "switch_model", modelId: model.id, request });
  else bridge.send({ action: "switch_mode", mode: model.mode, request });
}
function copyText(text: string) {
  if (!text) return tell("暂无可复制内容");
  bridge.copy(text);
  tell("已复制");
}
function act(action: string) {
  const previous = ui.menu;
  ui.menu = "";
  switch (action) {
    case "setup":
      if (!sessionRestriction() && !settings.switching) ui.setup = settings.current.id;
      break;
    case "cancelKey":
      if (settings.configured && !settings.switching) ui.setup = "";
      break;
    case "applyKey": {
      if (!ui.setup || settings.switching || sessionRestriction()) break;
      const key = apiKey.value.trim();
      const custom = ui.setup === "custom";
      const base = baseUrl.value.trim(), model = customModel.value.trim();
      if (custom && (!base || !model)) return tell("请填写服务地址和模型 ID");
      if (!custom && !key) return tell("请输入 API Key");
      settings.switching = crypto.randomUUID();
      bridge.send({
        action: "configure_model", request: settings.switching, modelId: ui.setup, apiKey: key,
        ...(custom ? { baseUrl: base, model } : {}),
      });
      apiKey.value = "";
      break;
    }
    case "commands":
    case "diagnostics":
    case "model":
    case "perms":
    case "prefs":
    case "result":
      ui.menu = previous === action ? "" : action;
      break;
    case "back":
      break;
    case "close":
      return bridge.close();
    case "fold":
      ui.folded = !ui.folded;
      break;
    case "new":
      selectModel();
      break;
    case "toggleDiagnostics":
      selectModel(undefined, !settings.diagnostics);
      break;
    case "open_diagnostics":
    case "export_diagnostics":
      bridge.send({ action });
      break;
    case "refresh":
    case "guide":
      ui.menu = "perms";
      checkPermissions(action === "guide");
      break;
    case "clear":
      if (activeTask && !activeTask.running) {
        activeTask.dismissed = true;
        ui.round = null;
      }
      break;
    case "copy":
      copyText(activeTask?.reply || "");
      break;
    case "copyLog":
      if (ui.tab === 0) copyText(roundText(visibleTask()?.selected));
      else if (ui.tab === 4) copyText(timingText(visibleTask()));
      else copyText(element("details").innerText);
      break;
    case "dismiss":
      settings.notice = settings.configError = "";
      break;
    case "debug":
      ui.debug = !ui.debug;
      break;
    case "earlier":
    case "later": {
      if (!activeTask?.selected) break;
      const rounds = activeTask.rounds;
      const next = rounds.indexOf(activeTask.selected) + (action === "earlier" ? -1 : 1);
      ui.round = next >= rounds.length - 1 ? null : rounds[Math.max(0, next)].number;
      break;
    }
    case "submit":
      if (ui.setup || !editor.value.trim() || submitted || settings.switching || !settings.configured || deferText()) break;
      submitted = editor.value;
      bridge.send({ action, text: submitted.trim() });
      break;
    case "stop":
    case "interrupt":
      submitted = "";
      bridge.send({ action });
      break;
    case "mic":
    case "finish_voice":
      bridge.send({ action });
      break;
    default:
      if (action.startsWith("model-")) selectModel(settings.models[Number(action.slice(6))]);
      if (action.startsWith("tab-")) ui.tab = Number(action.slice(4));
      if (action.startsWith("round-")) {
        ui.round = Number(action.slice(6));
        ui.tab = 0;
      }
  }
  render();
}

function acknowledge(message: PanelEvent) {
  if (!settings.switching || message.request !== settings.switching) return;
  settings.switching = "";
  if (!message.success) {
    settings.notice = asText(message.text) || "未能开启会话";
    return;
  }
  clearTask();
  submitted = "";
  if (message.type === "mode") {
    drafts.set(settings.current.id, editor.value);
    configure(message);
    if (message.saveWarning) settings.notice = asText(message.saveWarning);
    editor.value = drafts.get(settings.current.id) ?? "";
  } else {
    settings.diagnostics = settings.asyncAgent && message.diagnostics === true;
    settings.incompleteLog = false;
    settings.conversation = asText(message.conversation) || asText(message.sessionId) || asText(message.generation);
    if (dev) tell("已开启新会话");
  }
}
let countdown = 0;
function voiceUpdate(event: PanelEvent) {
  if (!voiceEnabled()) return;
  voiceState.active = event.active === true;
  voiceState.preparing = event.preparing === true;
  voiceState.recordingFirst = voiceState.active && event.recordingFirst === true;
  voiceState.speaking = voiceState.active && event.speaking === true;
  voiceState.remaining = voiceState.active && typeof event.remaining === "number" ? event.remaining : 0;
  voiceState.preparationText = asText(event.preparationText);
  window.clearInterval(countdown);
  if (dev && voiceState.remaining > 1) {
    // Countdown is presentation only. The host alone closes the microphone.
    countdown = window.setInterval(() => {
      voiceState.remaining--;
      if (voiceState.remaining <= 1) window.clearInterval(countdown);
      render();
    }, 1000);
  }
  if (dev) {
    const text = asText(event.text);
    voiceState.transcript = voiceState.active ? text : "";
    if (!voiceState.active && text) editor.value = [editor.value, text].filter(Boolean).join("\n");
  }
  settings.notice = asText(event.error);
}
function receive(message: PanelEvent) {
  switch (message.type) {
    case "passive":
      passive = message.active === true;
      if (passive && ui.menu) {
        ui.menu = "";
        renderMenu();
      }
      break;
    case "diagnostics":
      if (message.incomplete) settings.incompleteLog = true;
      tell(asText(message.text));
      break;
    case "fold":
      return act("fold");
    case "voice_model":
      voiceState.downloading = message.downloading === true;
      if (message.error) settings.notice = asText(message.error);
      break;
    case "voice":
      voiceUpdate(message);
      break;
    case "permissions":
      if (message.request && message.request !== settings.checking) return;
      if (message.request) settings.checking = "";
      settings.permissions = message;
      break;
    case "mode":
    case "session":
      acknowledge(message);
      break;
    case "started":
      clearTask();
      ui.menu = "";
      activeTask = new PanelTask(asText(message.id), message);
      if (message.kind === "text") {
        if (submitted === editor.value) editor.value = "";
        submitted = "";
      }
      break;
    case "config":
      configure(message);
      break;
    default:
      if (message.type === "status" && !message.id) configure(message);
      else if (message.type === "error" && !message.id) {
        settings.notice = asText(message.text);
        submitted = "";
      } else if (activeTask && message.id === activeTask.id) activeTask.receive(message);
      else return;
  }
  render();
}
document.addEventListener("click", (event) => {
  if (!(event.target instanceof Element)) return;
  const target = event.target.closest("button");
  if (target?.dataset.act) {
    menuOpener = target.dataset.act;
    act(menuOpener);
  } else if (ui.menu && !event.target.closest(".pop")) act("back");
});
document.addEventListener("dblclick", (event) => {
  if (!(event.target instanceof Element) || event.target.closest("button,textarea")) return;
  if (event.target.closest(".head,.strip,.mini")) act("fold");
});
document.addEventListener("keydown", (event) => {
  if (event.isComposing) return;
  const mod = event.metaKey || event.ctrlKey;
  let action = "";
  if (ui.setup && event.key === "Enter" && event.target === apiKey) action = "applyKey";
  else if (event.key === "Escape" && ui.menu && bridge.dropdown) action = "back";
  else if (ui.setup && event.key === "Escape") action = "cancelKey";
  else if (event.key === "Escape") action = "interrupt";
  else if (mod && event.key.toLowerCase() === "n") action = "new";
  else if (!macOrWindows && mod && event.key === ",") action = "prefs";
  else if (event.key === "Enter" && !event.shiftKey && (mod || event.target === editor))
    action = voiceState.speaking && mod ? "finish_voice" : "submit";
  if (action) {
    event.preventDefault();
    if (!event.repeat) act(action);
  }
});
provider.addEventListener("change", () => {
  ui.setup = provider.value;
  apiKey.value = "";
  render();
});
editor.addEventListener("input", () => {
  update(element("controls"), inputControls());
  fitWindow();
});
document.documentElement.dataset.material = bridge.material;
if (macOS) document.documentElement.classList.add("macos");
// A clarification can grow downward without moving the editor or its microphone.
if (!dev) element("editor").after(element("task"));
if (bridge.windows) document.documentElement.classList.add("windows");
if (bridge.dropdown) {
  bridge.onMenuAction((action) => {
    if (ui.menu) act(action);
  });
}
bridge.onEvent(receive);
window.setInterval(tick, dev ? 100 : 500);
checkPermissions();
render();
