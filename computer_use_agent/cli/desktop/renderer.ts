// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

const editor = document.querySelector("textarea")!;
const rootPanel = document.querySelector<HTMLElement>(".panel")!;
const headerBar = document.querySelector("header")!;
const refreshLabels = staticLabels();
let newSessionButton: HTMLButtonElement | null;
function setLanguage(index: number) {
  languageIndex = index;
  localStorage.setItem("language", String(index));
  document.documentElement.lang = isEnglish() ? "en" : "zh-CN";
  headerBar.innerHTML = panelHeading();
  newSessionButton = headerBar.querySelector<HTMLButtonElement>("[data-act=new]");
  refreshLabels();
  bridge.send({action:"language", language:document.documentElement.lang});
}
const element = (id: string) => document.getElementById(id)!;
const toast = element("toast");
let toastTimer = 0;
let lastSize = "";
let submitted = "";
let themeChoice = Number(localStorage.getItem("appearance")) || 0;
const answer = element("answer");
const loupe = document.querySelector<SVGElement>(".search")!;
let frame = 0;
function scheduleRender() {
  if (!frame) frame = requestAnimationFrame(() => { frame = 0; render(); });
}
function showVoiceCaption() {
  const caption = element("voiceCaption");
  const spoken = voiceCaption();
  const draft = !!voiceState.transcript;
  if (caption.textContent !== spoken || caption.classList.contains("listening") !== draft) {
    caption.hidden = !spoken;
    caption.textContent = spoken;
    caption.classList.toggle("listening", draft);
    caption.scrollTop = draft ? caption.scrollHeight : 0;
  }
}
function showAnswer() {
  const task = visibleTask();
  const visible = task && !ui.folded && !ui.menu && !task.collapsed;
  const text = visible ? task.reply || task.partial : "";
  const follow = answer.hidden || answer.scrollTop + answer.clientHeight >= answer.scrollHeight - 3;
  answer.hidden = !text;
  if (task?.reply && text) {
    update(answer, formattedReply(text));
  } else {
    markup.delete(answer);
    if (!text) {
      if (answer.firstChild) answer.replaceChildren();
    } else {
      const node = answer.firstChild;
      if (node instanceof Text && text.startsWith(node.data)) node.appendData(text.slice(node.length));
      else answer.textContent = text;
    }
  }
  if (follow) answer.scrollTop = answer.scrollHeight;
}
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
  if ((!dev && !livePanel()) || !activeTask || activeTask.dismissed) return;
  const clock = rootPanel.querySelector("[data-clock]");
  const duration = rootPanel.querySelector("[data-duration]");
  if (clock) {
    const time = livePanel() ? clockLabel(activeTask.elapsed) : timeLabel(activeTask.elapsed);
    if (clock.textContent !== time) clock.textContent = time;
  }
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
  const width = livePanel() ? (ui.folded ? 300 : 364) : ui.folded && !dev && !macOrWindows ? 246 : panelWidth;
  rootPanel.style.width = width + "px";
  if (!element("editor").hidden && !modelSetup.page && !voiceSetup) {
    editor.style.height = livePanel() ? "34px" : "21px";
    if (editor.value) editor.style.height = Math.min(livePanel() ? 112 : 63, Math.max(livePanel() ? 34 : 21, editor.scrollHeight)) + "px";
  }
  let height = rootPanel.offsetHeight;
  const pop = document.querySelector<HTMLElement>(".pop");
  if (!livePanel() && pop) {
    if (!dev || running()) pop.style.top = height + "px";
    height = Math.max(height, pop.offsetTop + pop.offsetHeight + 9);
  }
  const size = width + "x" + height;
  if (lastSize !== size) bridge.resize(width, height);
  lastSize = size;
}
function renderControls() {
  // Replacing a pressed button between pointer down and up loses its click.
  const controls = element("editor").hidden ? undefined : inputControls();
  const mic = element("micControl");
  update(mic, controls?.mic ?? "");
  mic.querySelector(".listening")?.classList.toggle("speaking", voiceState.speaking);
  update(element("stopControl"), controls?.stop ?? "");
  update(element("sendControl"), controls?.send ?? "");
}
let dropdown: import("./dropdown").Dropdown | undefined;
let menuOpener = "";
function renderMenu() {
  const html = popup();
  // Keep the live overlay and its menus within the same capture-excluded window.
  if (livePanel() || !bridge.dropdown) return update(element("menu"), html);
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
  const glass = livePanel();
  document.documentElement.dataset.appearance = ["system", "light", "dark"][themeChoice];
  loupe.toggleAttribute("hidden", !glass);
  const managing = !!modelSetup.page || !!voiceSetup;
  if (managing) ui.folded = false;
  rootPanel.className = `panel ${dev ? "developer" : "release"}${ui.folded ? " folded" : ""}${glass ? " glass" : ""}`;
  headerBar.hidden = ui.folded || (glass && !managing);
  element("modelSettings").hidden = !modelSetup.page || !!voiceSetup;
  element("voiceSettings").hidden = !voiceSetup;
  for (const section of ["environment", "issue", "scope", "content", "foot", "debug"]) element(section).hidden = managing;
  if (managing) {
    renderMenu();
    if (voiceSetup) {
      update(element("voiceBody"), voiceSettingsView());
      (element("cancelVoice") as HTMLButtonElement).disabled = savingVoice();
    } else renderModelSettings();
    fitWindow();
    return;
  }
  if (newSessionButton) {
    const restriction = settings.switching ? t("正在开启会话") : sessionRestriction();
    newSessionButton.disabled = !!restriction;
    newSessionButton.title = t("新会话") + " (" + (restriction || (bridge.windows ? "Ctrl+N" : "⌘N")) + ")";
  }
  update(element("environment"), dev && !ui.folded ? environment() : "");
  const voiceError = voiceState.modelError && !voiceState.modelNoticeDismissed;
  const showIssue = dev || voiceState.lowInput || voiceState.quietDraft ||
    (settings.asyncAgent && (settings.notice || voiceError));
  update(element("issue"), showIssue && !ui.folded ? issueView() : "");
  const task = visibleTask();
  const missingAX = task?.missingAX;
  const slow = task?.running && task.uploadSlow;
  const scope = settings.asyncAgent && !ui.folded && (settings.incompleteLog || missingAX || slow);
  update(element("scope"), scope ? '<span class="warn">' + (missingAX ? t("本轮有观察缺少无障碍树 ") : "") +
    (slow ? t("图片连接较慢 ") : "") + (settings.incompleteLog ? t("日志未完整保存") : "") + '</span>' : "");
  const mini = ui.folded && !dev;
  element("content").className = dev ? "" : mini ? "mini" : "body";
  update(element("miniClose"), mini && !glass && !macOrWindows ? closeButton() : "");
  update(element("miniExpand"), mini && !glass ? expandButton() : "");
  const row = element("task");
  update(
    row,
    dev ? (ui.folded ? `<div class="row strip">${developerStrip()}</div>` : developerTask()) : releaseTask(),
  );
  // Keep the wave, its animation timeline and the clock mounted across phases.
  if (glass && task?.running) {
    const label = row.querySelector(".activity-label")!;
    const text = activityLabel(task);
    if (label.textContent !== text) label.textContent = text;
    row.querySelector<HTMLButtonElement>('[data-act="resume_desktop"]')!.hidden = !ui.editing || task.stopping;
    row.querySelector<HTMLButtonElement>('[data-act="interrupt"]')!.disabled = task.stopping;
  }
  showVoiceCaption();
  const hideInput = mini && task?.outcome === "needs_input";
  element("editor").hidden = dev ? ui.folded : glass ? mini : hideInput;
  element("editor").className = dev ? "compose" : "field";
  editor.placeholder = inputHint();
  element("controls").className = dev ? "row controls" : "";
  renderControls();
  update(element("foot"), dev && !ui.folded ? developerFooter() : glass && !mini ? footer() : "");
  update(element("debug"), dev && !ui.folded && ui.debug ? debugView() : "");
  renderMenu();
  if (glass) showAnswer();
  tick();
  fitWindow();
}
function checkPermissions(guide = false) {
  if (settings.checking) return;
  settings.checking = crypto.randomUUID();
  bridge.send({ action: guide ? "open_permission_guide" : "check_permissions", request: settings.checking });
}
function selectModel(model?: ModelChoice) {
  if (settings.switching || modelSetup.page) return;
  const restriction = sessionRestriction();
  if (restriction) {
    if (dev) tell(restriction);
    return;
  }
  if (model && model.id === settings.current.id) return;
  const request = crypto.randomUUID();
  settings.switching = request;
  if (!model) bridge.send({ action: "new_session", request });
  else if (settings.catalog) bridge.send({ action: "switch_model", modelId: model.id, request });
  else bridge.send({ action: "switch_mode", mode: model.mode, request });
}
function copyText(text: string) {
  if (!text) return tell(t("暂无可复制内容"));
  bridge.copy(text);
  tell(t("已复制"));
}
function act(action: string) {
  const previous = ui.menu;
  ui.menu = "";
  if (action === "close") return bridge.close();
  if (voiceSetup || ["voiceSettings", "dismissModelNotice", "insertQuiet", "dismissQuiet"].includes(action)) {
    void voiceAction(action);
    return render();
  }
  if (modelSetup.page || action === "addModel" || action === "manageModels") {
    modelAction(action);
    return render();
  }
  switch (action) {
    case "reasoning":
    case "language":
    case "execution":
    case "details":
    case "appearance":
    case "about":
    case "settings":
    case "commands":
    case "diagnostics":
    case "model":
    case "perms":
    case "prefs":
    case "result":
      ui.menu = previous === action ? "" : action;
      if (ui.menu === "diagnostics") requestLogs("stats");
      break;
    case "back":
      if (previous === "details") ui.menu = "diagnostics";
      else if (livePanel() && ["reasoning", "language", "appearance", "about", "perms", "prefs"].includes(previous)) ui.menu = "settings";
      else if (livePanel() && ["settings", "diagnostics"].includes(previous)) ui.menu = "commands";
      break;
    case "collapseReply":
      if (activeTask) activeTask.collapsed = !activeTask.collapsed;
      break;
    case "resume_desktop":
      bridge.send({ action });
      break;
    case "fold":
      ui.folded = !ui.folded;
      break;
    case "new":
      selectModel();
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
      if (!editor.value.trim() || submitted || settings.switching || !settings.configured || deferText()) break;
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
      if (action === "effort-high" || action === "effort-fast") {
        ui.menu = "reasoning";
        if (settings.asyncAgent && !sessionRestriction() && !settings.switching) {
          const stage = action === "effort-high" ? "high" : "fast";
          settings.switching = crypto.randomUUID();
          bridge.send({action:"set_reasoning", request:settings.switching, stage, enabled:!settings.reasoning[stage]});
        }
      }
      if (action.startsWith("run-") && !sessionRestriction() && !settings.switching) {
        const executionMode = action.slice(4);
        if (settings.execution !== executionMode) {
          settings.switching = crypto.randomUUID();
          bridge.send({action:"switch_execution", request:settings.switching, executionMode});
        }
      }
      if (action.startsWith("logs-")) {
        ui.menu = "diagnostics";
        requestLogs(action.slice(5));
      }
      if (action.startsWith("lang-")) setLanguage(Number(action.slice(5)));
      if (action.startsWith("theme-")) {
        themeChoice = Number(action.slice(6));
        localStorage.setItem("appearance", String(themeChoice));
      }
      if (action.startsWith("model-")) selectModel(settings.models[Number(action.slice(6))]);
      if (action.startsWith("tab-")) ui.tab = Number(action.slice(4));
      if (action.startsWith("round-")) {
        ui.round = Number(action.slice(6));
        ui.tab = 0;
      }
  }
  render();
}

const panels = new Map<string, {task?: PanelTask, draft: string, incomplete: boolean}>();

function requestLogs(op: string) {
  if (settings.logPending) return;
  settings.logPending = op;
  bridge.send({action:"activity_logs", op});
}

function acknowledge(message: PanelEvent) {
  if (!settings.switching || message.request !== settings.switching) return;
  settings.switching = "";
  if (!message.success) {
    if (modelSetup.pending) {
      modelSetup.pending = "";
      modelFeedback(hostText(message.text) || t("未能保存模型"), true);
      return;
    }
    settings.notice = hostText(message.text) || t("未能开启会话");
    return;
  }
  voiceState.quietDraft = "";
  voiceState.lowInput = undefined;
  if (message.type === "execution") {
    panels.set(settings.execution, {task:activeTask, draft:editor.value, incomplete:settings.incompleteLog});
    settings.execution = asText(message.executionMode);
    const prior = panels.get(settings.execution);
    clearTask();
    activeTask = prior?.task;
    editor.value = prior?.draft ?? "";
    settings.incompleteLog = prior?.incomplete ?? false;
    settings.globalInput = message.globalInput;
    settings.conversation = asText(message.conversation);
    return;
  }
  clearTask();
  submitted = "";
  if (message.type === "mode") {
    panels.clear();
    if (modelSetup.page) closeModelSettings();
    drafts.set(settings.current.id, editor.value);
    configure(message);
    editor.value = drafts.get(settings.current.id) ?? "";
  } else {
    settings.diagnostics = settings.asyncAgent && message.diagnostics === true;
    settings.incompleteLog = false;
    settings.conversation = asText(message.conversation) || asText(message.sessionId) || asText(message.generation);
    if (dev) tell(t("已开启新会话"));
  }
}
let countdown = 0;
function voiceUpdate(event: PanelEvent) {
  if (!voiceEnabled()) return;
  if (!event.active || event.speaking) voiceState.lowInput = undefined;
  if (event.preparing || event.speaking || event.error) voiceState.quietDraft = "";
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
  if (!voiceState.modelError || error !== voiceState.modelError) settings.notice = error;
}
function receive(message: PanelEvent) {
  switch (message.type) {
    case "editing":
      ui.editing = message.active === true;
      break;
    case "edit":
      ui.folded = false;
      ui.menu = "";
      render();
      editor.focus();
      return;
    case "answer_delta":
      if (activeTask && message.id === activeTask.id) {
        activeTask.receive(message);
        scheduleRender();
      }
      return;
    case "diagnostics":
      if (message.incomplete) settings.incompleteLog = true;
      tell(hostText(message.text));
      break;
    case "fold":
      return act("fold");
    case "voice_model":
      voiceModelUpdate(message);
      break;
    case "low_input":
      voiceState.lowInput = message;
      if (ui.folded) tell(t("声音偏小，请靠近麦克风或调高输入音量。"));
      break;
    case "quiet_draft":
      voiceState.quietDraft = asText(message.text);
      voiceState.quietCapture = asText(message.capture);
      voiceState.lowInput = undefined;
      if (ui.folded) tell(t("已生成轻声草稿，展开后可核对。"));
      break;
    case "mic_sample": {
      voiceResult(message);
      const test = voiceSetup?.test;
      if (!test || test.request !== message.capture) return;
      if (!message.done && !message.error) {
        // Keep the stop button mounted while the level changes under the pointer.
        update(element("micMeter"), micMeter(test));
        fitWindow();
        return;
      }
      break;
    }
    case "voice_settings":
      voiceResult(message);
      break;
    case "voice":
      voiceUpdate(message);
      break;
    case "permissions":
      if (message.request && message.request !== settings.checking) return;
      if (message.request) settings.checking = "";
      settings.permissions = message;
      break;
    case "model_caps":
      if (modelSetup.page !== "form" || message.request !== modelSetup.request) return;
      element("capabilityHint").textContent = capabilityText(message.capabilities as PanelEvent);
      fitWindow();
      return;
    case "reasoning":
      if (!settings.switching || message.request !== settings.switching) return;
      settings.switching = "";
      if (message.success) readReasoning(message.reasoning);
      else tell(hostText(message.text) || t("未能保存模型"));
      break;
    case "log_result":
      settings.logPending = "";
      if (message.stats) settings.logStats = message.stats as PanelEvent;
      if (message.text) tell(hostText(message.text));
      break;
    case "execution":
    case "mode":
    case "session":
      acknowledge(message);
      break;
    case "model_result":
      modelResult(message);
      break;
    case "started": {
      // A typed supplement gets a new message id while the current tool is still running.
      const previous = livePanel() && activeTask?.running ? activeTask : undefined;
      clearTask();
      ui.menu = "";
      activeTask = new PanelTask(asText(message.id), message);
      if (previous) {
        activeTask.start = previous.start;
        activeTask.stepTitle = previous.stepTitle;
      }
      voiceState.quietDraft = "";
      voiceState.lowInput = undefined;
      if (message.kind === "text") {
        if (submitted === editor.value) editor.value = "";
        submitted = "";
      }
      break;
    }
    case "config":
      configurePanel(message);
      break;
    default:
      if (message.type === "status" && !message.id) configurePanel(message);
      else if (message.type === "error" && !message.id) {
        settings.notice = hostText(message.text);
        submitted = "";
      } else if (activeTask && message.id === activeTask.id) {
        if (message.type === "error" && message.restoreDraft && activeTask.question) {
          editor.value = [activeTask.question, editor.value].filter(Boolean).join("\n");
        }
        activeTask.receive(message);
      } else return;
  }
  if (livePanel() && message.type === "status" && message.busy) scheduleRender();
  else render();
}
function configurePanel(message: PanelEvent) {
  configure(message);
  if (settings.manageModels && !settings.configured && !modelSetup.page) {
    openModelForm(settings.current.editable ? settings.current : undefined);
  }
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
  if (event.target.closest(".head,.strip,.mini,.brand,.activity-label")) act("fold");
});
document.addEventListener("keydown", (event) => {
  if (event.isComposing) return;
  const mod = event.metaKey || event.ctrlKey;
  if (modelSetup.page || voiceSetup) {
    if (event.key === "Escape") {
      event.preventDefault();
      if (!event.repeat) act(voiceSetup ? "cancelVoice" : "cancelModel");
    } else if (!voiceSetup && event.key === "Enter" && event.target === element("apiKey")) {
      event.preventDefault();
      if (!event.repeat) act("saveModel");
    }
    return;
  }
  let action = "";
  if (event.key === "Escape") action = ui.menu ? "back" : "interrupt";
  else if (mod && event.key.toLowerCase() === "n") action = "new";
  else if ((!macOrWindows || livePanel()) && mod && event.key === ",") action = "prefs";
  else if (event.key === "Enter" && !event.shiftKey && (mod || event.target === editor))
    action = voiceState.speaking && mod ? "finish_voice" : "submit";
  if (action) {
    event.preventDefault();
    if (!event.repeat) act(action);
  }
});
// Send only activity, never the draft or IME candidate text.
function editorActivity(composing: boolean) {
  if (livePanel() && running()) bridge.send({ action: "editor_activity", composing });
}
editor.addEventListener("compositionstart", () => editorActivity(true));
editor.addEventListener("compositionend", () => editorActivity(false));
editor.addEventListener("input", (event) => {
  editorActivity(event instanceof InputEvent && event.isComposing);
  if (ui.menu) { ui.menu = ""; return render(); }
  renderControls();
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
setLanguage(languageIndex);
bindModelForm();
bridge.onEvent(receive);
window.setInterval(tick, dev ? 100 : 500);
checkPermissions();
render();
