// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

function panel(dev = true, voice = false, windows = false, globals = {}) {
  let platform = "Linux x86_64";
  if (windows) platform = "Win32";
  else if (voice) platform = "MacIntel";
  const context = vm.createContext({
    window: { panel: { dev, voice, windows } },
    navigator: { platform },
    URL,
    performance,
    editor: { value: "" },
    ...globals,
  });
  for (const file of ["host-strings", "locale", "renderer-state", "renderer-view", "renderer-debug", "renderer-models", "renderer-voice"]) {
    vm.runInContext(readFileSync(path.join(__dirname, "../dist", file + ".js"), "utf8"), context);
  }
  return vm.runInContext(
    "({PanelTask, roundText, roundView, debugView, configure, settings, modelName, ui, releaseTask, inputHint, " +
      "inputControls: () => Object.values(inputControls()).join(''), " +
      "deferText, editor, voiceState, voiceCaption, heading:panelHeading(), environment, formattedReply, footer, developerStrip, " +
      "developerTask, timingShares, permissionItems, " +
      "audioStatus, issueView, popup, activityLabel, modelListView, modelEntryError, workspaceEndpoint, modelProvider, " +
      "modelAction, modelResult, capabilityText, bindModelForm, voiceAction, voiceResult, voiceSettingsView, voiceModelUpdate, " +
      "voiceUpdate, setTask: t=>activeTask=t})",
    context,
  );
}

test("activity export does not require switching sessions or enabling full recording", () => {
  const {configure,ui,popup}=panel(false);
  configure({type:"status", asyncAgent:true, configured:true});
  ui.menu="commands";
  assert.match(popup(),/运行日志/);
  ui.menu="diagnostics";
  assert.doesNotMatch(popup(),/toggleDiagnostics/);
  assert.match(popup(),/导出本会话 ZIP/);
  assert.match(popup(),/模型原始输出/);
});

test("desktop assistant keeps diagnostics reachable alongside native menus in both views", () => {
  for (const windows of [false, true]) {
    for (const dev of [false, true]) {
      const { configure, environment, popup, ui } = panel(dev, true, windows);
      configure({ type: "status", asyncAgent: true, manageModels: true, configured: true });
      ui.menu = "commands";
      assert.deepEqual(actions(popup()), dev ? [] : ["new", "settings", "diagnostics", "fold", "close"]);
      if (!dev) {
        ui.menu = "settings";
        assert.deepEqual(actions(popup()), ["back", "model", "reasoning", "voiceSettings", "perms", "prefs", "appearance", "language", "about"]);
        assert.match(popup(), /data-act="voiceSettings"[^>]*>[^]*?语音识别<span class="grow"><\/span><span class="shortcut">›<\/span>/);
      }
      if (dev) assert.deepEqual(actions(environment()), ["model", "voiceSettings", "diagnostics", "perms"]);
      ui.menu = "diagnostics";
      assert.match(popup(), /导出本会话 ZIP/);
      ui.menu = "model";
      assert.match(popup(), /管理模型/);
    }
  }
});

test("live timing shares follow the active call and freeze when it ends", () => {
  const { timingShares } = panel();
  const tool = { start: 800, call: { id: "a", name: "read" } };
  const steps = [{ start: 100, end: 700 }, tool];
  assert.equal(timingShares(steps, 800).model, "100%");
  assert.equal(timingShares(steps, 800).toolTime, "0ms");
  assert.equal(timingShares(steps, 1000).tool, "25%");
  assert.equal(timingShares(steps, 1000).toolTime, "200ms");
  assert.equal(timingShares(steps, 1400).modelTime, "600ms");
  assert.equal(timingShares(steps, 1400).model, "50%");
  tool.end = 1400;
  assert.equal(timingShares(steps, 2500).model, "50%");
  assert.equal(timingShares(steps, 2500).toolTime, "600ms");
});

test("timings use actual starts, preserve overlapping rounds and ignore unexecuted calls", () => {
  const { PanelTask, debugView, ui, setTask } = panel();
  const task = new PanelTask("1", { kind: "text" });
  setTask(task);
  ui.tab = 4;
  const trace = (round, kind, atMs, callId, name) =>
    task.receive({ type: "trace", round, kind, atMs, callId, name, text: "private" });
  trace(1, "model_start", 0);
  trace(1, "output", 300);
  trace(1, "call", 301, "a", "<read>");
  trace(1, "call", 302, "b", "skipped");
  trace(1, "tool_start", 500, "a");
  trace(2, "model_start", 600);
  trace(2, "output", 800);
  trace(1, "result", 1900, "a");
  trace(1, "result", 2000, "b");
  task.receive({ type: "done" });
  const html = debugView();
  assert.match(html, /data-act="tab-0"[^>]*>轨迹</);
  assert.match(html, /查看第 1 轮轨迹/);
  assert.match(html, /最长[^]*第 1 轮[^]*&lt;read&gt;[^]*1\.40s/);
  assert.match(html, /300ms/);
  assert.match(html, /200ms/);
  assert.match(html, /x="500" y="1" width="1400"/);
  assert.match(html, /x="600" y="1" width="200"/);
  assert.match(html, /data-model-share>26\.3%/);
  assert.match(html, /data-tool-share>73\.7%/);
  assert.match(html, /data-model-time>500ms/);
  assert.match(html, /data-tool-time>1\.40s/);
  assert.match(html, /class="timings"[^]*<\/div>\s*<div class="timingLegend"[^]*class="metrics"/);
  assert.match(html, /data-act="round-2"/);
  assert.doesNotMatch(html, /skipped|private|<read>/);
  assert.equal(task.count, 2);
});

test("missing boundaries never become completed durations", () => {
  const { PanelTask, debugView, ui, setTask } = panel();
  const task = new PanelTask("1", { kind: "text" });
  setTask(task);
  ui.tab = 4;
  task.receive({ type: "trace", kind: "output", round: 1, atMs: 500 });
  assert.match(debugView(), /暂无.*计时/);
  task.receive({ type: "trace", kind: "model_start", round: 2, atMs: 800 });
  assert.match(debugView(), /进行中/);
  task.receive({ type: "cancelled" });
  assert.match(debugView(), /未完成/);
  assert.match(debugView(), /data-model-share>—/);
  assert.match(debugView(), /data-tool-share>—/);
  assert.match(debugView(), /data-model-time>—/);
  assert.doesNotMatch(debugView(), /最长|进行中/);
  task.receive({ type: "resumed" });
  assert.doesNotMatch(debugView(), /进行中/);
});

test("macOS counts only the two desktop grants in the guide, even with the microphone denied", () => {
  for (const dev of [false, true]) {
    const { settings, ui, popup, environment } = panel(dev, true);
    settings.permissions = { accessibility: true, input: true, screenCapture: true, microphone: false };
    ui.menu = "perms";
    const html = popup();
    assert.match(html, /辅助功能.*已授权.*屏幕录制.*已授权.*打开授权引导/s);
    assert.doesNotMatch(html, /键鼠输入|麦克风|语音权限/);
    assert.match(environment(), /权限 2\/2/);
    ui.menu = "commands";
    assert.doesNotMatch(popup(), /需授权/);
  }
});

test("macOS reports limited event posting under Accessibility without counting it twice", () => {
  const { settings, ui, popup, environment } = panel(true, true);
  ui.menu = "perms";
  settings.permissions = { accessibility: true, input: false, screenCapture: true };
  assert.match(popup(), /辅助功能.*无法模拟点击和按键/s);
  assert.match(environment(), /辅助功能受限/);
  settings.permissions.accessibility = false;
  assert.match(environment(), /缺少辅助功能/);
  assert.doesNotMatch(environment(), /等 2 项/);
  settings.permissions = { accessibility: true, screenCapture: true };
  assert.match(environment(), /权限未知/);
});

test("Linux continues to show input availability separately from accessibility", () => {
  const { settings, ui, popup, environment } = panel();
  settings.permissions = { ready: true, accessibility: true, input: false, screenCapture: true };
  ui.menu = "perms";
  assert.match(popup(), /键鼠输入.*未授权/s);
  assert.match(environment(), /缺少键鼠输入/);
  assert.doesNotMatch(popup(), /打开授权引导/);
});

test("Windows offers both microphone modes without macOS permissions", () => {
  const ui = panel(false, true, true);
  ui.configure({ mode: "normal" });
  assert.match(ui.inputControls(), /开启本机听写/);
  assert.doesNotMatch(JSON.stringify(ui.permissionItems()), /语音识别/);
  ui.voiceState.preparing = true;
  assert.match(ui.inputControls(), /取消准备/);
  ui.voiceState.preparing = false;
  ui.configure({ mode: "realtime" });
  assert.match(ui.inputControls(), /data-act="mic"/);
  assert.match(ui.inputControls(), /开启麦克风/);
});

function actions(html) {
  return Array.from(html.matchAll(/data-act="([^"]+)"/g), (match) => match[1]);
}

test("macOS release puts New Session before More and separates voice from model selection", () => {
  const { heading, ui, popup } = panel(false, true);
  assert.deepEqual(actions(heading), ["close", "new", "commands"]);
  assert.match(heading, /data-act="new"[^>]*aria-label="新会话"/);
  ui.menu = "commands";
  assert.deepEqual(actions(popup()), ["fold", "model", "voiceSettings", "perms"]);
  assert.doesNotMatch(popup(), /class="shortcut">›/);
  assert.doesNotMatch(popup(), /新会话|语音与隐私/);
});

test("macOS developer mode offers voice settings in the environment row", () => {
  const { heading, environment, developerTask, PanelTask, setTask, ui, popup } = panel(true, true);
  assert.match(heading, />DEV</);
  assert.deepEqual(actions(heading), ["close", "new", "fold"]);
  assert.match(heading, /data-act="fold"[^>]*aria-label="收为状态条"/);
  assert.deepEqual(actions(environment()), ["model", "voiceSettings", "perms"]);
  const task = new PanelTask("1", { kind: "text", text: "打开日历" });
  setTask(task);
  task.receive({ type: "done", outcome: "completed", text: "已打开" });
  assert.deepEqual(actions(developerTask()), ["result"]);
  for (const menu of ["commands", "prefs"]) {
    ui.menu = menu;
    assert.equal(popup(), "");
  }
});

test("macOS and Windows developer status strips omit Close and keep task controls", () => {
  for (const windows of [false, true]) {
    const { developerStrip, PanelTask, setTask, ui } = panel(true, true, windows);
    ui.folded = true;
    assert.deepEqual(actions(developerStrip()), ["mic", "fold"]);
    setTask(new PanelTask("1", { kind: "text", text: "打开日历" }));
    assert.deepEqual(actions(developerStrip()), ["mic", "stop", "fold"]);
    assert.match(developerStrip(), /data-clock/);
  }
});

test("Windows puts New Session in the header and keeps Close on the right", () => {
  for (const dev of [false, true]) {
    for (const voice of [false, true]) {
      const { heading } = panel(dev, voice, true);
      assert.deepEqual(actions(heading), ["new", dev ? "fold" : "commands", "close"]);
    }
  }
});

test("Windows removes privacy settings and only offers More in the release view", () => {
  for (const dev of [false, true]) {
    const { ui, popup } = panel(dev, true, true);
    ui.menu = "commands";
    assert.deepEqual(actions(popup()), dev ? [] : ["fold", "model", "voiceSettings", "perms"]);
    ui.menu = "prefs";
    assert.equal(popup(), "");
  }
});

test("Windows permissions keep desktop readiness and microphone guidance", () => {
  const { settings, ui, popup } = panel(false, true, true);
  settings.permissions = { ready: true, desktopState: "active" };
  ui.menu = "perms";
  assert.match(popup(), /桌面.*就绪.*桌面状态.*active.*Windows 麦克风隐私设置/s);
  assert.doesNotMatch(popup(), /打开授权引导/);
});

test("Linux retains More, privacy and a left-side Close in both views", () => {
  for (const dev of [false, true]) {
    const { heading, developerStrip, ui, popup } = panel(dev);
    assert.deepEqual(actions(heading), ["close", "commands"]);
    if (dev) assert.equal(actions(developerStrip())[0], "close");
    ui.menu = "commands";
    assert.match(popup(), /data-act="new".*data-act="prefs"/s);
    assert.doesNotMatch(popup() + heading, /voiceSettings/);
  }
});

test("group raw tool results by call id across rounds and retain pure replies", () => {
  const { PanelTask, roundText, roundView, ui } = panel();
  const task = new PanelTask("1", { kind: "text", text: "task" });
  const trace = (round, kind, text, callId) => task.receive({ type: "trace", kind, round, text, callId });
  trace(1, "output", "<script>", undefined);
  trace(1, "call", "first", "a");
  trace(1, "call", "second", "b");
  trace(1, "result", "two", "b");
  trace(2, "output", "answer");
  trace(1, "result", "one", "a");
  assert.equal(roundText(task.selected), "answer");
  assert.equal(task.count, 2);
  ui.round = 1;
  assert.match(roundText(task.selected), /first\none[\s\S]*second\ntwo/);
  assert.match(roundView(task), /&lt;script&gt;/);
  assert.doesNotMatch(roundView(task), /<script>/);
});
test("do not promote a streaming claim when the terminal outcome is unverified", () => {
  const { PanelTask } = panel();
  const task = new PanelTask("1", { kind: "voice" });
  task.receive({ type: "text", text: "已经成功" });
  task.receive({ type: "vision", state: "unavailable" });
  assert.equal(task.running, true);
  task.receive({ type: "done", outcome: "unverified" });
  assert.equal(task.phase, "结果未核实");
  assert.doesNotMatch(task.reply, /已经成功/);
});
test("release records the submitted instruction and omits foreground application and developer data", () => {
  const { PanelTask } = panel(false);
  const task = new PanelTask("1", { kind: "voice", text: "dictation", frontApp: "app name" });
  task.receive({ type: "vision", app: "app name", state: "sent" });
  task.receive({ type: "trace", kind: "model_start", round: 1, atMs: 1 });
  task.receive({ type: "trace", kind: "output", text: "debug answer", round: 1 });
  assert.equal(task.question, "dictation");
  assert.equal(task.source, "");
  assert.equal(task.rounds.length, 0);
  assert.equal(task.timings.length, 0);
  assert.equal(task.events.length, 0);
  assert.equal(new PanelTask("2", { kind: "text", text: "typed" }).question, "typed");
});
test("use label when available and preserve legacy model names", () => {
  const { configure, settings, modelName } = panel();
  configure({ type: "status", model: "qwen" });
  assert.equal(modelName(settings.current), "qwen");
  const models = [
    { id: "a", mode: "normal", model: "a-1", label: "A" },
    { id: "b", mode: "realtime", model: "b-1" },
  ];
  configure({ models, modelId: "a" });
  assert.equal(modelName(settings.current), "A");
  configure({ models, modelId: "b" });
  assert.equal(modelName(settings.current), "b-1");
});

test("a first-run panel offers a model form instead of placeholder models", () => {
  for (const dev of [true, false]) {
    const { configure, settings, ui, popup } = panel(dev, true, true);
    configure({ configured: false, manageModels: true, models: [], modelId: "" });
    assert.equal(settings.models.length, 0);
    assert.equal(settings.current.id, "");
    ui.menu = "model";
    assert.deepEqual(actions(popup()), ["back", "addModel", "manageModels"]);
    configure({ configured: true, models: [{ id: "basic", mode: "normal", model: "vision" }] });
    assert.deepEqual(actions(popup()), ["back", "model-0"]);
  }
});

test("the model editor has unique controls across panel modes", () => {
  const page = readFileSync(path.join(__dirname, "../index.html"), "utf8");
  const ids = [...page.matchAll(/\bid="([^"]+)"/g)].map(([, id]) => id);
  assert.equal(new Set(ids).size, ids.length);
});

test("the desktop assistant uses a single setup path for the selected catalog", () => {
  const { configure, ui, popup } = panel(false, true, true);
  const models = [{ id: "demo", mode: "normal", model: "example" }];
  const event = { asyncAgent: true, manageModels: true, configured: true, models, modelId: "demo" };
  ui.menu = "model";
  configure(event);
  assert.deepEqual(actions(popup()), ["back", "model-0", "addModel", "manageModels"]);
  configure({ ...event, configured: false, models: [], modelId: "" });
  assert.deepEqual(actions(popup()), ["back", "addModel", "manageModels"]);
});

test("desktop pickers show choices without technical summaries or idle instructions", () => {
  for (const language of ["zh-CN", "en"]) {
    const { configure, ui, popup, capabilityText } = panel(false, true, true, { navigator: { platform: "Win32", language } });
    const capabilities = { vendor: "deepseek", protocol: "chat_completions", images: "file", effort: "switch" };
    const models = [{ id: "a", model: "Example", mode: "normal", capabilities }];
    configure({ asyncAgent: true, configured: true, models, modelId: "a", defaultModel: "a" });
    ui.menu = "model";
    assert.match(popup(), /Example/);
    assert.doesNotMatch(popup(), /class="note"|Chat Completions/);
    ui.menu = "execution";
    assert.deepEqual(actions(popup()), ["back", "run-foreground", "run-background"]);
    assert.match(popup(), language === "en" ? /Responds in real time/ : /实时响应你的指令/);
    assert.match(popup(), language === "en" ? /Works independently/ : /尽可能在后台独立执行/);
    assert.match(popup(), /data-act="run-background"[^>]*class="option execution-choice on"|class="option execution-choice on"[^>]*data-act="run-background"/);
    assert.equal(capabilityText(capabilities), "");
    assert.match(capabilityText({ ...capabilities, vision: "unsupported" }), /截图|screenshot/i);
    assert.match(capabilityText({ ...capabilities, images: "inline" }), /慢|slow/i);
  }
});

function modelControls() {
  const controls = new Map();
  return function element(id) {
    if (!controls.has(id)) controls.set(id, {
      value: "", options: [], selectedOptions: [],
      addEventListener(type, listener) { this[type] = listener; },
    });
    return controls.get(id);
  };
}

test("only the chat-only desktop host constrains the editor protocol", () => {
  const element = modelControls();
  const protocol = element("protocol");
  protocol.options = ["chat_completions", "responses", "realtime"].map(value => ({ value }));
  const { configure, modelAction } = panel(false, true, true, { element, document: { getElementById: element } });
  for (const chatOnly of [true, false]) {
    configure({ asyncAgent: true, manageModels: true, models: [], modelId: "", configured: false, chatOnly });
    modelAction("addModel");
    assert.equal(protocol.disabled, chatOnly);
    assert.equal(protocol.value, chatOnly ? "chat_completions" : "auto");
    assert.deepEqual(protocol.options.map(option => option.hidden), [false, chatOnly, chatOnly]);
    assert.match(element("modelHint").textContent, /全局键鼠.*截图.*无障碍/);
  }
});

test("desktop can configure and select realtime in foreground without changing execution mode", () => {
  const element = modelControls(), sent = [];
  const p = panel(false, true, true, {
    element, document: { getElementById: element, querySelectorAll: () => [] }, fitWindow() {},
    crypto: require("node:crypto"),
    window: { clearTimeout, setTimeout, panel: {windows: true, send: frame => sent.push(frame)} },
  });
  const chat = {id:"chat", model:"普通", mode:"normal", editable:true, protocol:"responses"};
  p.configure({asyncAgent:true, executionMode:"foreground", manageModels:true, models:[chat], modelId:"chat", defaultModel:"chat"});
  p.bindModelForm();
  p.modelAction("addModel");
  const protocol = element("protocol"), provider = element("provider");
  protocol.value = "realtime";
  provider.value = "openai";
  protocol.change({target:protocol});
  assert.equal(element("baseUrl").value, "wss://api.openai.com/v1/realtime");
  assert.equal(element("saveModel").textContent, "保存配置");
  provider.value = "dashscope";
  provider.change({target:provider});
  assert.equal(protocol.value, "realtime");
  assert.equal(element("workspaceFields").hidden, false);
  element("workspaceId").value = "team";
  element("modelForm").input({target:element("workspaceId")});
  element("apiKey").value = "private";
  p.modelAction("saveModel");
  assert.equal(sent.length, 1);
  assert.equal(sent[0].baseUrl, "wss://team.cn-beijing.maas.aliyuncs.com/api-ws/v1/realtime");
  const voice = {id:"rt", model:"live", protocol:"realtime", mode:"realtime", provider:"dashscope", editable:true};
  p.modelResult({request:sent[0].request, success:true, models:[chat, voice]});
  assert.equal(element("apiKey").value, "");
  assert.equal(p.settings.current.id, "chat");
  assert.match(p.modelListView(), /live.*Realtime.*edit-1/s);
  assert.match(p.modelListView(), /default-1/);
  assert.match(p.modelListView(), /delete-1/);
  p.ui.menu = "model";
  assert.match(p.popup(), /data-act="model-1"[^>]*>.*live/s);
  assert.doesNotMatch(p.popup(), /data-act="model-1"[^>]*disabled|仅后台|<small>Realtime<\/small>/);
  assert.equal(p.settings.execution, "foreground");
  p.modelAction("edit-1");
  assert.equal(element("modelName").value, "live");
  assert.equal(protocol.value, "realtime");
  assert.equal(sent.length, 1);
  assert.equal(p.settings.current.id, "chat");
});

test("setting a realtime default updates the marker without switching the session or execution mode", () => {
  for (const executionMode of ["foreground", "background"]) {
    const element = modelControls(), sent = [];
    const p = panel(false, true, false, {
      element, document: { getElementById: element }, crypto: require("node:crypto"),
      window: { panel: { send: frame => sent.push(frame) } },
    });
    const models = [
      {id:"chat", model:"普通", mode:"normal", protocol:"responses"},
      {id:"voice", model:"语音", mode:"realtime", protocol:"realtime"},
    ];
    p.configure({asyncAgent:true, manageModels:true, models, executionMode, modelId:"chat", defaultModel:"chat"});
    p.modelAction("manageModels");
    p.modelAction("default-1");
    assert.deepEqual(sent.map(m => [m.action, m.modelId]), [["default_model", "voice"]]);
    p.modelResult({request:sent[0].request, success:true, models, defaultModel:"voice"});
    assert.equal(p.settings.current.id, "chat");
    assert.equal(p.settings.execution, executionMode);
    assert.deepEqual(actions(p.modelListView()), ["default-0", "delete-1"]);
    p.ui.menu = "model";
    assert.match(p.popup(), /model-1.*语音.*<small>默认<\/small>/s);
  }
});

test("saving the first realtime configuration opens the model picker without activating it", () => {
  const element = modelControls(), sent = [];
  const p = panel(false, true, true, {
    element, crypto: require("node:crypto"), fitWindow() {},
    window: { clearTimeout, setTimeout, panel: { send: frame => sent.push(frame) } },
    document: {getElementById:element, querySelectorAll:() => []},
  });
  p.configure({asyncAgent:true, manageModels:true, configured:false, modelId:"", models:[]});
  p.bindModelForm();
  p.modelAction("addModel");
  const protocol = element("protocol");
  protocol.value = "realtime";
  element("provider").value = "openai";
  protocol.change({target:protocol});
  element("apiKey").value = "secret";
  p.modelAction("saveModel");
  const voice = {id:"rt", model:"live", protocol:"realtime", mode:"realtime", editable:true};
  p.modelResult({request:sent[0].request, success:true, models:[voice]});
  assert.equal(p.ui.menu, "model");
  assert.match(p.footer(), /选择模型/);
  assert.match(p.popup(), /model-0.*live/s);
  assert.doesNotMatch(p.popup(), /<small>Realtime<\/small>/);
  assert.equal(p.settings.current.id, "");
  assert.equal(element("apiKey").value, "");
  assert.equal(sent.length, 1);
});

test("the model picker keeps the default and selection markers without a realtime badge", () => {
  const {configure, ui, popup} = panel(false, true, true);
  configure({asyncAgent:true, manageModels:true, defaultModel:"main", modelId:"voice", models:[{id:"main", model:"通用"},
    {id:"voice", protocol:"realtime", model:"Qwen Omni 实时", editable:true}]});
  ui.menu = "model";
  assert.match(popup(), /model-0.*通用.*<small>默认<\/small>/s);
  assert.match(popup(), /class="option on" data-act="model-1"[^>]*>Qwen Omni 实时<span[^>]*><\/span><svg/);
  assert.doesNotMatch(popup(), /data-act="model-1"[^>]*disabled|<small>Realtime<\/small>/);
});

test("an idle realtime model supports both execution modes and explains foreground input", () => {
  const {configure, ui, popup} = panel(false, true, true);
  configure({asyncAgent:true, manageModels:true, modelId:"voice",
    models:[{id:"voice", mode:"realtime", protocol:"realtime", model:"live"}]});
  ui.menu = "execution";
  assert.match(popup(), /data-act="run-foreground".*全局键鼠/s);
  assert.match(popup(), /data-act="run-background"/);
  assert.doesNotMatch(popup(), /data-act="run-(foreground|background)"[^>]*disabled/);
});

test("model management keeps active, default and editable choices independent", () => {
  const { configure, modelListView } = panel();
  const models = [
    { id: "a", label: "<Work>", model: "vision", mode: "normal", protocol: "chat_completions", editable: true },
    { id: "b", label: "语音", model: "voice", mode: "realtime", protocol: "realtime", editable: true },
  ];
  configure({ models, modelId: "a", defaultModel: "b", manageModels: true });
  const html = modelListView();
  assert.match(html, /&lt;Work&gt;/);
  assert.doesNotMatch(html, /<Work>/);
  assert.deepEqual(actions(html), ["edit-0", "default-0", "edit-1", "delete-1"]);
  assert.doesNotMatch(html, /请在配置文件中编辑/);
  assert.match(html, /当前.*默认/s);
  assert.match(modelListView("b"), /data-act="confirmDelete-1"/);
  assert.doesNotMatch(modelListView("b"), /桌面助手和完整模式/);
  configure({ models, modelId: "b", defaultModel: "b", manageModels: true });
  assert.match(modelListView("a"), /桌面助手和完整模式.*密钥/);
});

test("the saved key hint follows the actual endpoint, provider and clear checkbox", () => {
  const element = modelControls();
  const { configure, modelAction, bindModelForm } = panel(false, true, false, {
    element, document: { getElementById: element, querySelectorAll: () => [] }, fitWindow() {},
  });
  bindModelForm();
  const key = element("apiKey");
  const url = element("baseUrl");
  const original = "https://gateway.example/v1";
  const edit = fields => {
    const choice = { id: "saved", editable: true, hasKey: true, model: "demo", baseUrl: original, ...fields };
    configure({ manageModels: true, models: [choice], modelId: choice.id });
    modelAction("manageModels");
    modelAction("edit-0");
  };
  const input = target => element("modelForm").input({ target });
  edit({});
  assert.match(key.placeholder, /留空沿用/);
  url.value = original + "/other";
  input(url);
  assert.match(key.placeholder, /新密钥.*清除/);
  element("clearKey").checked = true;
  input(element("clearKey"));
  assert.match(key.placeholder, /保存后清除/);
  url.value = original;
  input(url);
  assert.match(key.placeholder, /留空沿用/);
  edit({ hasKey: false });
  input(url);
  assert.match(key.placeholder, /无需认证/);

  edit({ protocol: "realtime", provider: "openai", baseUrl: "" });
  const provider = element("provider");
  provider.value = "dashscope";
  provider.change({ target: provider });
  assert.equal(url.value, "");
  assert.match(key.placeholder, /新密钥.*清除/);
  const workspace = element("workspaceId");
  edit({
    protocol: "realtime", provider: "dashscope", workspaceId: "team",
    baseUrl: "wss://team.cn-beijing.maas.aliyuncs.com/api-ws/v1/realtime",
  });
  workspace.value = "other";
  input(workspace);
  assert.match(key.placeholder, /新密钥.*清除/);
  workspace.value = "team";
  input(workspace);
  assert.match(key.placeholder, /留空沿用/);
});

test("editing a URL requires a replacement key or explicit key removal", () => {
  const { modelEntryError } = panel();
  const original = { id: "saved", baseUrl: "https://gateway.example/v1", hasKey: true };
  const fields = { model: "demo", baseUrl: original.baseUrl, apiKey: "", clearKey: false };
  assert.equal(modelEntryError(fields, original), "");
  fields.baseUrl = "https://another.example/v1";
  assert.match(modelEntryError(fields, original), /API Key/);
  assert.equal(modelEntryError({ ...fields, apiKey: "new-key" }, original), "");
  assert.equal(modelEntryError({ ...fields, clearKey: true }, original), "");
  assert.equal(modelEntryError(fields), "");
  assert.match(modelEntryError({ ...fields, baseUrl: "not a URL" }), /地址/);
  assert.match(modelEntryError({ ...fields, model: "" }), /模型/);
});

test("Realtime accepts WebSockets, including local services, and derives the workspace URL for Bailian", () => {
  const { modelEntryError } = panel();
  const fields = { model: "voice", protocol: "realtime", provider: "openai" };
  assert.equal(modelEntryError({ ...fields, baseUrl: "wss://gateway.example/v1/realtime" }), "");
  assert.equal(modelEntryError({ ...fields, baseUrl: "ws://127.0.0.1:8123/realtime" }), "");
  assert.match(modelEntryError({ ...fields, baseUrl: "ws://gateway.example" }), /wss:/);
  assert.match(modelEntryError({ ...fields, baseUrl: "https://gateway.example" }), /wss:/);
  const { workspaceEndpoint } = panel();
  assert.equal(workspaceEndpoint("team", "cn-beijing"), "wss://team.cn-beijing.maas.aliyuncs.com/api-ws/v1/realtime");
  assert.equal(workspaceEndpoint("", "cn-beijing"), "");
  assert.equal(workspaceEndpoint("other.example/path", "cn-beijing"), "");
  const implicit = { ...fields, baseUrl: "", hasKey: true };
  assert.equal(modelEntryError(implicit, implicit), "");
  assert.match(modelEntryError({ ...implicit, provider: "dashscope" }, implicit), /API Key/);
});

test("editing custom, preset and Realtime models retains the appropriate provider", () => {
  const { modelProvider } = panel();
  assert.equal(modelProvider({ provider: "OpenAI", baseUrl: "http://localhost:8888/v1" }), "custom");
  assert.equal(modelProvider({ provider: "OpenAI", baseUrl: "https://api.deepseek.com/beta" }), "deepseek");
  assert.equal(modelProvider({ provider: "openai", protocol: "realtime", baseUrl: "ws://localhost" }), "openai");
});

test("first-run form ignores late probes and retains the password only for the current draft", () => {
  const element = modelControls();
  const sent = [];
  const { configure, modelAction, modelResult } = panel(false, true, true, {
    crypto: require("node:crypto"),
    element,
    document: { getElementById: element },
    window: { clearTimeout, panel: { windows: true, send: event => sent.push(event) } },
  });
  const empty = { asyncAgent: true, manageModels: true, models: [], modelId: "", configured: false, configError: "请先配置模型。" };
  configure(empty);
  modelAction("addModel");
  assert.equal(element("modelStatus").textContent, "");
  element("baseUrl").value = "https://example.org/v1";
  element("modelName").value = "demo";
  element("modelLabel").value = "演示";
  element("apiKey").value = "temporary";
  modelAction("testModel");
  assert.equal(sent[0].action, "test_model");
  assert.equal(sent[0].label, "演示");
  modelResult({ request: "old", success: true, text: "stale" });
  assert.match(element("modelStatus").textContent, /正在测试/);
  modelResult({ request: sent[0].request, success: true, text: "连接成功，图像识别与流式回复通过。" });
  assert.equal(element("modelStatus").textContent, "连接成功");
  assert.equal(element("apiKey").value, "temporary");
  modelAction("saveModel");
  assert.equal(sent[1].action, "save_model");
  assert.equal(sent[1].apiKey, "temporary");
});

test("model controls show names without mode labels and keep both choices selectable", () => {
  const models = [
    { id: "a", mode: "normal", model: "a-1", label: "Alpha" },
    { id: "b", mode: "realtime", model: "b-1" },
  ];
  for (const dev of [true, false]) {
    const { configure, settings, environment, ui, popup } = panel(dev);
    ui.menu = "model";
    for (const model of models) {
      configure({ models, modelId: model.id });
      assert.equal(settings.current.mode, model.mode);
      assert.doesNotMatch(environment() + popup(), /普通模式|实时模式/);
      assert.ok(environment().includes(model.label || model.model));
      assert.match(popup(), /data-act="model-0".*Alpha.*data-act="model-1".*b-1/s);
    }
  }
});

test("the model menu distinguishes duplicate labels without revealing mode badges", () => {
  const models = [
    { id: "m1", label: "同名", mode: "normal" },
    { id: "m2", label: "同名", mode: "realtime" },
    { id: "m3", label: "独立", mode: "normal" },
  ];
  for (const dev of [true, false]) {
    const { configure, ui, popup } = panel(dev);
    configure({ models, modelId: "m2" });
    ui.menu = "model";
    const menu = popup();
    assert.match(menu, /aria-label="同名 · m1"/);
    assert.match(menu, /aria-label="同名 · m2"/);
    assert.match(menu, /aria-label="独立"/);
    assert.doesNotMatch(menu, /普通模式|实时模式|m3/);
  }
});

test("unnamed legacy models have distinct fallback names without mode labels", () => {
  const { configure, settings, modelName, ui, popup } = panel();
  configure({ type: "status" });
  ui.menu = "model";
  assert.doesNotMatch(popup(), /普通模式|实时模式|切换模式/);
  const names = settings.models.map(modelName);
  assert.equal(new Set(names).size, 2);
  assert.ok(names.every((name) => name && name !== "—" && popup().includes(name)));
});

test("show cumulative token usage only if every response provides it", () => {
  const { PanelTask } = panel();
  const task = new PanelTask("1", { kind: "text" });
  task.receive({ type: "trace", kind: "output", round: 1, tokens: 41 });
  task.receive({ type: "trace", kind: "output", round: 2, tokens: 42 });
  assert.equal(task.tokens, 83);
  task.receive({ type: "trace", kind: "output", round: 3 });
  assert.equal(task.tokens, undefined);
});

test("accepted speech and resumed events restart the same task's clock and stop action", () => {
  for (const event of [{ type: "speech", accepted: true }, { type: "resumed" }]) {
    const { PanelTask } = panel(false);
    const task = new PanelTask("1", { kind: "voice" });
    task.receive({ type: "text", text: "old draft" });
    task.receive({ type: "result", outcome: "completed", text: "done" });
    assert.equal(task.running, false);
    task.receive(event);
    task.receive({ type: "thinking" });
    task.receive({ type: "executing" });
    assert.equal(task.running, true);
    assert.equal(task.phase, "操作中");
    assert.equal(task.end, undefined);
    assert.equal(task.reply, "");
    assert.equal(task.partial, "");
  }
});

test("diagnostic detail is developer only, including copied replies", () => {
  for (const dev of [false, true]) {
    const { PanelTask } = panel(dev);
    const task = new PanelTask("1", { kind: "text" });
    task.receive({ type: "done", text: "answer", detail: "internal detail" });
    assert.equal(task.reply, dev ? "answer\ninternal detail" : "");
  }
});

test("release desktop displays the observation failure and dispatch warning without private detail", () => {
  const text = "读取桌面超时。已派发的操作可能生效，请核对窗口。";
  for (const language of ["zh-CN", "en-US"]) {
    const { configure, PanelTask } = panel(false, true, false, { navigator: { platform: "MacIntel", language } });
    configure({ type: "status", asyncAgent: true, configured: true });
    const task = new PanelTask("1", { kind: "text" });
    task.receive({ type: "error", text, detail: "private" });
    assert.equal(task.reply, language === "zh-CN" ? text :
      "Reading the desktop timed out. Actions already sent may have taken effect. Check the window.");
  }
});

test("release distinguishes a realtime server queue error from a local queue error", () => {
  const warnings = [
    ["实时模型服务端报告队列已满。会话已中断，重试前请核对桌面。",
      "The realtime model server reported a full queue. The session ended. Check the desktop before retrying."],
    ["CUA 本地队列已满，会话已中断。", "The local CUA queue is full. The session ended."],
  ];
  for (const language of ["zh-CN", "en-US"]) {
    const { configure, PanelTask } = panel(false, true, false, { navigator: { platform: "MacIntel", language } });
    configure({ type: "status", asyncAgent: true, configured: true });
    for (const [text, english] of warnings) {
      const task = new PanelTask("1", { kind: "voice" });
      task.receive({ type: "error", text, detail: "private" });
      assert.equal(task.reply, language === "zh-CN" ? text : english);
    }
  }
});

test("release returns to the idle input and can resume the same task without showing replies", () => {
  for (const terminal of [
    { type: "result", outcome: "completed" },
    { type: "done", outcome: "answered" },
    { type: "status", busy: false },
  ]) {
    const { PanelTask, releaseTask, inputHint, inputControls, ui, voiceState, setTask } = panel(false);
    const idle = inputHint();
    const task = new PanelTask("1", { kind: "voice" });
    setTask(task);
    task.receive({ ...terminal, text: "old result" });
    assert.equal(releaseTask(), "");
    assert.equal(inputHint(), idle);
    ui.folded = true;
    assert.equal(releaseTask(), "");
    ui.folded = false;
    voiceState.active = true;
    voiceState.remaining = 5;
    assert.equal(releaseTask(), "");
    assert.doesNotMatch(releaseTask(), /old result|已回复|复制回复/);
    voiceState.remaining = 0;
    voiceState.active = false;
    task.receive({ type: "speech", accepted: false });
    assert.equal(task.running, false);
    task.receive({ type: "resumed" });
    assert.match(releaseTask(), /操作中/);
    task.receive({ type: "status", busy: true, step: true, text: "查看当前桌面应用" });
    assert.match(releaseTask(), /查看当前桌面应用/);
    assert.match(inputControls(), /data-act="stop"/);
    task.receive({ ...terminal, text: "new result" });
    assert.equal(releaseTask(), "");
  }
});

test("release shows unfinished task status without rendering a reply above the editor", () => {
  const { PanelTask, releaseTask, inputHint, setTask, ui, popup } = panel(false);
  for (const outcome of ["stopped", "blocked", "partial", "unverified", "error"]) {
    const task = new PanelTask("1", { kind: "text", text: "打开日历并保存" });
    setTask(task);
    task.receive({ type: "text", text: "interim" });
    task.receive({ type: "done", outcome, text: "final reply" });
    ui.folded = false;
    assert.match(releaseTask(), /打开日历并保存/);
    assert.match(releaseTask(), new RegExp(task.phase));
    assert.doesNotMatch(releaseTask(), /final reply|interim|查看回复|复制回复/);
    ui.folded = true;
    assert.equal(releaseTask(), "");
    assert.doesNotMatch(releaseTask(), /data-act="mic"|miniExpand/);
    assert.match(inputHint(), new RegExp(task.phase));
    ui.folded = false;
    ui.menu = "commands";
    assert.ok(popup().includes(task.phase));
    assert.doesNotMatch(popup(), /final reply|interim|查看回复|复制回复/);
    task.dismissed = true;
    assert.equal(releaseTask(), "");
    assert.ok(!popup().includes(task.phase));
    ui.menu = "";
  }
});

test("release keeps the input and replaces only send with stop during execution", () => {
  for (const mode of ["normal", "realtime"]) {
    const { PanelTask, releaseTask, inputControls, inputHint, ui, editor, settings, deferText, setTask } = panel(false);
    settings.configured = true;
    settings.current.mode = mode;
    editor.value = "你好";
    assert.match(inputControls(), /data-act="submit"/);
    const task = new PanelTask("1", { kind: "text", text: editor.value });
    setTask(task);
    editor.value = "";
    for (const folded of [false, true]) {
      ui.folded = folded;
      assert.equal(inputHint(), "");
      if (folded) assert.equal(releaseTask(), "");
      else assert.match(releaseTask(), /你好/);
      assert.match(inputControls(), /data-act="stop"/);
      if (!folded) assert.match(inputControls(), /停止/);
      editor.value = "下一条草稿";
      assert.doesNotMatch(inputControls(), /data-act="submit"|data-act="edit"/);
      assert.equal(deferText(), true);
    }
    task.receive({ type: "done", outcome: "answered" });
    assert.equal(deferText(), false);
    assert.equal(editor.value, "下一条草稿");
    assert.match(inputControls(), /data-act="submit"/);
    assert.doesNotMatch(inputControls(), /data-act="stop"/);
  }
});

test("release changes the mic in place while listening, speaking, running and awaiting follow-up", () => {
  for (const mode of ["normal", "realtime"]) {
    const { PanelTask, editor, settings, ui, releaseTask, inputHint, inputControls, voiceState, setTask } = panel(
      false,
      true,
    );
    settings.configured = true;
    settings.current.mode = mode;
    const mic = inputControls();
    const hint = inputHint();
    voiceState.active = true;
    for (const speaking of [false, true]) {
      voiceState.speaking = speaking;
      assert.equal(releaseTask(), "");
      assert.equal(inputHint(), "");
      assert.match(inputControls(), /data-act="mic"/);
      assert.match(inputControls(), /class="wave"/);
      assert.match(inputControls(), /M9 5a3 3 0 1 1 6 0v6/);
      assert.doesNotMatch(inputControls(), /data-act="finish_voice"/);
      assert.equal(inputControls().match(/<button/g).length, 1);
    }
    editor.value = "保留草稿";
    voiceState.transcript = "新建一个文件夹";
    assert.doesNotMatch(releaseTask(), /新建一个文件夹|transcript/);
    const task = new PanelTask("voice", { kind: "voice", text: "新建一个文件夹" });
    setTask(task);
    voiceState.transcript = "";
    for (const folded of [false, true]) {
      ui.folded = folded;
      assert.equal(inputHint(), "");
      if (folded) assert.equal(releaseTask(), "");
      else assert.match(releaseTask(), /新建一个文件夹/);
      assert.match(inputControls(), /class="wave"/);
      assert.match(inputControls(), /data-act="stop"/);
      assert.equal(inputControls().match(/<button/g).length, 2);
    }
    task.receive({ type: "result", outcome: "answered" });
    voiceState.speaking = false;
    voiceState.transcript = "";
    voiceState.remaining = 5;
    assert.equal(releaseTask(), "");
    assert.match(inputControls(), /class="wave"/);
    assert.equal(editor.value, "保留草稿");
    editor.value = "";
    voiceState.active = false;
    voiceState.remaining = 0;
    assert.equal(inputControls(), mic);
    assert.equal(inputHint(), hint);
  }
});

test("folded release shows mini status while the mic is on without duplicating controls", () => {
  const { PanelTask, releaseTask, inputControls, setTask, ui, voiceState } = panel(false, true);
  const task = new PanelTask("1", { kind: "text", text: "打开日历" });
  setTask(task);
  task.receive({ type: "done", outcome: "stopped", text: "reply" });
  ui.folded = true;
  voiceState.active = true;
  assert.match(releaseTask(), /已停止/);
  assert.match(releaseTask(), /miniStatus/);
  assert.doesNotMatch(releaseTask(), /data-act="mic"/);
  assert.match(inputControls(), /data-act="mic"/);
  voiceState.active = false;
  assert.equal(releaseTask(), "");
});

test("release shows only the escaped clarification until the user resumes", () => {
  for (const terminal of [{ type: "status", busy: false }, { type: "result" }, { type: "done" }]) {
    const { PanelTask, releaseTask, setTask, ui } = panel(false);
    const task = new PanelTask("1", { kind: "voice" });
    setTask(task);
    task.receive({ type: "text", text: "interim" });
    task.receive({ ...terminal, outcome: "needs_input", text: "选择 <哪个> 文件？", detail: "internal" });
    assert.match(releaseTask(), /选择 &lt;哪个&gt; 文件？/);
    assert.doesNotMatch(releaseTask(), /internal|interim|<哪个>/);
    ui.folded = true;
    assert.match(releaseTask(), /需要补充/);
    assert.match(releaseTask(), /miniStatus/);
    assert.doesNotMatch(releaseTask(), /data-act="mic"|miniExpand/);
    ui.folded = false;
    task.receive({ type: "resumed" });
    assert.doesNotMatch(releaseTask(), /选择|哪个/);
    assert.equal(task.reply, "");
  }
});

test("dev speech events share the waterfall axis without inflating model or tool times", () => {
  const { PanelTask, ui, debugView, setTask } = panel(true, true);
  const task = new PanelTask("1", { kind: "voice", text: "打开日历" });
  setTask(task);
  const points = [
    { kind: "partial", atMs: -302, text: "打开<日历>" },
    { kind: "pause", atMs: -3, quietMs: 200 },
    { kind: "update", reason: "短停顿", atMs: 0, version: 1, text: "打开日历" },
    { kind: "final", atMs: 930, version: 1, text: "打开日历。" },
  ];
  task.receive({ type: "dictation", points });
  task.receive({ type: "trace", kind: "model_start", round: 1, atMs: 12 });
  task.receive({ type: "trace", kind: "output", round: 1, atMs: 112, text: "DONE" });
  ui.tab = 1;
  const events = debugView();
  assert.match(events, /中间稿[^]*打开&lt;日历&gt;[^]*停顿[^]*200ms[^]*提前提交[^]*短停顿/);
  assert.doesNotMatch(events, /打开<日历>/);
  ui.tab = 4;
  const waterfall = debugView();
  assert.match(waterfall, /提前提交[^]*模型请求[^]*终稿/);
  assert.match(waterfall, /viewBox="-302 0 1232 10"/);
  assert.match(waterfall, /data-model-time>100ms/);
  assert.equal(task.timings.length, 1);
  assert.equal(task.count, 0);
  const release = panel(false, true);
  const hidden = new release.PanelTask("1", { kind: "voice" });
  hidden.receive({ type: "dictation", points });
  assert.doesNotMatch(JSON.stringify(hidden), /日历/);
});

test("warmup is visible before speech submission without adding a business round or model duration", () => {
  const { PanelTask, setTask, ui, debugView } = panel();
  const task = new PanelTask("1", { kind: "voice" });
  setTask(task);
  ui.tab = 4;
  task.receive({ type: "trace", kind: "cache", round: 0, point: "warm_start", offsetMs: -200 });
  task.receive({ type: "trace", kind: "cache", round: 0, point: "warm_end", offsetMs: -80, reason: "创建 3000 Token" });
  task.receive({ type: "trace", kind: "model_start", round: 1, atMs: 5 });
  task.receive({ type: "trace", kind: "cache", round: 1, point: "cache_use", atMs: 100, reason: "命中 3000 Token" });
  task.receive({ type: "trace", kind: "output", round: 1, atMs: 105 });
  assert.equal(task.rounds.length, 1);
  const html = debugView();
  assert.match(html, /预热开始[^]*预热结束[^]*创建 3000 Token[^]*正式请求缓存[^]*命中 3000 Token/);
  assert.match(html, /data-model-time>100ms/);
});

test("the mic and stop button leave the release editor free of hints on both platforms", () => {
  for (const windows of [false, true]) {
    const { PanelTask, releaseTask, inputHint, inputControls, voiceState, setTask, ui } = panel(false, true, windows);
    assert.equal(inputHint(), "输入任务…");
    voiceState.active = true;
    const task = new PanelTask("1", { kind: "voice", text: "打开计算器" });
    setTask(task);
    task.receive({ type: "status", busy: true, step: true, text: "正在处理…" });
    for (const folded of [false, true]) {
      ui.folded = folded;
      assert.equal(inputHint(), "");
      if (folded) assert.equal(releaseTask(), "");
      else {
        assert.match(releaseTask(), /打开计算器/);
        assert.match(releaseTask(), /正在处理…/);
      }
      assert.match(inputControls(), /class="wave"/);
      assert.match(inputControls(), /data-act="stop"/);
    }
    voiceState.active = false;
    assert.equal(inputHint(), "");
  }
});

test("release puts device and configuration errors in More alongside permission settings", () => {
  for (const windows of [false, true]) {
    const { settings, ui, popup, releaseTask } = panel(false, true, windows);
    settings.permissions = { accessibility: false };
    settings.configError = "未配置模型";
    settings.notice = "设备异常 <样本>";
    assert.equal(releaseTask(), "");
    assert.equal(popup(), "");
    ui.menu = "commands";
    assert.match(popup(), /设备异常 &lt;样本&gt;/);
    assert.match(popup(), /需授权/);
    settings.notice = "";
    assert.match(popup(), /未配置模型/);
    ui.menu = "perms";
    assert.match(popup(), /未授权/);
  }
});

test("Windows release explains session restrictions in the model menu while blocked", () => {
  const { PanelTask, ui, popup, voiceState, setTask } = panel(false, true, true);
  ui.menu = "model";
  const task = new PanelTask("1", { kind: "voice" });
  setTask(task);
  voiceState.active = true;
  assert.match(popup(), /请先停止并关麦/);
  task.receive({ type: "done", outcome: "completed" });
  assert.match(popup(), /请先关麦/);
  voiceState.active = false;
  assert.doesNotMatch(popup(), /请先|disabled/);
});

test("developer still shows progress, dictation hints and errors", () => {
  const { PanelTask, developerTask, setTask, settings, voiceState, inputHint, issueView } = panel(true, true);
  voiceState.active = true;
  assert.match(inputHint(), /正在听/);
  const task = new PanelTask("1", { kind: "text", text: "新建文件" });
  setTask(task);
  task.receive({ type: "status", busy: true, step: true, text: "正在核对操作结果…" });
  assert.match(developerTask(), /新建文件/);
  assert.match(developerTask(), /正在核对操作结果/);
  settings.notice = "设备异常";
  assert.match(issueView(), /设备异常/);
});

test("first-run download uses the release mic spinner and keeps details in More", () => {
  const { inputHint, inputControls, voiceState, popup, ui } = panel(false, true);
  voiceState.downloading = true;
  assert.equal(inputHint(), "");
  assert.match(inputControls(), /正在下载 SenseVoice Small/);
  voiceState.downloading = false;
  voiceState.preparing = true;
  voiceState.preparationText = "正在下载听写模型 42%";
  assert.equal(inputHint(), "");
  ui.menu = "commands";
  assert.match(popup(), /正在下载听写模型 42%/);
  assert.doesNotMatch(inputControls(), /class="wave"/);
  assert.match(inputControls(), /data-act="mic"/);
});

test("quiet dictation is escaped and requires a click to insert without sending", () => {
  const p = dictationPanel(undefined, "zh-CN", true);
  p.voiceState.active = true;
  p.voiceState.lowInput = {level:-45, gate:-36, reason:"level"};
  assert.match(p.issueView(), /声音偏小.*靠近/);
  p.voiceState.quietDraft = "打开<网页>";
  assert.match(p.issueView(), /打开&lt;网页&gt;.*填入/s);
  p.editor.value = "原文";
  p.voiceAction("insertQuiet");
  assert.equal(p.editor.value, "原文\n打开<网页>");
  assert.equal(p.voiceState.quietDraft, "");
  assert.ok(!p.sent.some(msg => msg.action === "submit"));
});

test("a recording limit shows a reviewable draft without replacing or sending typed input", () => {
  const p = dictationPanel();
  p.editor.value = "已有内容";
  p.voiceUpdate({ type: "voice", active: true });
  p.voiceUpdate({ type: "voice", active: false, error: "录音已达一分钟，请核对转写后再发送。", draft: "打开<日历>" });
  assert.match(p.issueView(), /录音已达一分钟.*打开&lt;日历&gt;.*填入/s);
  assert.doesNotMatch(p.issueView(), /轻声/);
  assert.equal(p.editor.value, "已有内容");
  p.voiceAction("insertQuiet");
  assert.equal(p.editor.value, "已有内容\n打开<日历>");
  assert.equal(p.issueView(), "");
  assert.deepEqual(p.sent, []);
});

test("queued text leaves the recording draft available, the next voice task clears it", () => {
  const p = dictationPanel();
  p.voiceUpdate({ type: "voice", active: false, error: "录音已达一分钟，请核对转写后再发送。", draft: "待核对" });
  p.voiceUpdate({ type: "started", kind: "text" });
  assert.match(p.issueView(), /待核对/);
  p.voiceUpdate({ type: "started", kind: "voice" });
  assert.doesNotMatch(p.issueView(), /待核对/);
});

test("reopening a warm Mac mic clears a drained draft, while a normal onset clears the level hint", () => {
  const p = dictationPanel();
  p.voiceUpdate({ type: "voice", active: true });
  p.voiceUpdate({ type: "voice", active: false });
  p.voiceUpdate({ type: "quiet_draft", capture: "first", text: "关麦后定稿" });
  assert.match(p.issueView(), /关麦后定稿/);
  p.voiceUpdate({ type: "voice", active: true });
  assert.doesNotMatch(p.issueView(), /关麦后定稿/);
  p.voiceUpdate({ type: "low_input", reason: "level", level: -42, gate: -37 });
  assert.match(p.issueView(), /声音偏小/);
  p.voiceUpdate({ type: "voice", active: true, speaking: true });
  assert.equal(p.issueView(), "");
});

test("a folded assistant distinguishes noise and inserts a quiet draft only on request", () => {
  for (const executionMode of ["foreground", "background"]) {
    const p = dictationPanel();
    p.configure({ type: "status", configured: true, asyncAgent: true, executionMode });
    p.ui.folded = true;
    p.editor.value = "已输入";
    p.voiceUpdate({ type: "voice", active: true });
    p.voiceUpdate({ type: "low_input", reason: "noise", level: -45, gate: -37 });
    assert.match(p.notices.at(-1), /背景声较强/);
    p.voiceUpdate({ type: "quiet_draft", capture: "first", text: "保留这句" });
    assert.match(p.notices.at(-1), /展开后可核对/);
    assert.equal(p.ui.folded, true);
    assert.equal(p.sent.length, 0);
    p.voiceAction("insertQuiet");
    assert.equal(p.editor.value, "已输入\n保留这句");
    assert.equal(p.ui.folded, false);
    assert.deepEqual(p.sent.map(msg => ({ ...msg })), [{action: "insert_quiet", capture: "first"}]);
  }
});

for (const platform of ["macOS", "Windows"]) test(`${platform} mic test has explicit replay and cleanup`, () => {
  const p = dictationPanel(undefined, "zh-CN", platform === "Windows");
  p.voiceAction("voiceSettings");
  p.reply();
  assert.match(p.voiceSettingsView(), /测试麦克风/);
  p.voiceAction("testMic");
  const {action, request, op} = p.sent.at(-1);
  assert.equal(action, "mic_test");
  assert.equal(op, "start");
  p.voiceResult({type:"mic_sample", capture:request, done:true, device:"USB <1>", level:-45, gate:-36, vad:true});
  assert.match(p.voiceSettingsView(), /USB &lt;1&gt;.*<meter.*声音偏小/s);
  assert.match(p.voiceSettingsView(), /回放/);
  p.voiceAction("replayMic");
  assert.equal(p.sent.at(-1).op, "replay");
  p.voiceAction("cancelVoice");
  assert.deepEqual({ ...p.sent.at(-1) }, { action: "mic_test", op: "stop", request });
  p.voiceResult({ type: "mic_sample", capture: request, done: true, device: "stale" });
  p.voiceAction("voiceSettings");
  p.reply();
  assert.doesNotMatch(p.voiceSettingsView(), /stale|回放<\/button>/);
});

test("Mac microphone test errors use the current language and hide replay", () => {
  const p = dictationPanel(undefined, "en-US");
  p.voiceAction("voiceSettings");
  p.reply();
  for (const error of ["无法回放录音，请检查声音输出设备。", "麦克风测试中断，请重试。"]) {
    p.voiceAction("testMic");
    const { request } = p.sent.at(-1);
    p.voiceResult({ type: "mic_sample", capture: request, error });
    assert.match(p.voiceSettingsView(), /output device|interrupted/);
    assert.doesNotMatch(p.voiceSettingsView(), /\p{Script=Han}|data-act="(replayMic|stopMicTest)"/u);
    assert.match(p.voiceSettingsView(), /data-act="testMic"[^>]*>Test microphone</);
  }
  p.voiceAction("cancelVoice");
  assert.ok(!p.sent.some(msg => msg.op === "stop"));
});

function dictationPanel(chooseVoiceDirectory, language = "zh-CN", windows = false) {
  const sent = [], notices = [];
  const view = panel(false, true, false, {
    navigator: { platform: "MacIntel", language },
    crypto: require("node:crypto"),
    window: { clearInterval, panel: { windows, voice: true, chooseVoiceDirectory, send: event => sent.push(event) } },
    tell: text => notices.push(text),
    render() {},
  });
  view.configure({ type: "status", asyncAgent: true, configured: true });
  function reply(fields = {}) {
    const { request, op, source, directory } = sent.at(-1);
    view.voiceResult({
      type: "voice_settings", request, op, source: source || "default", directory: directory || "/cache",
      state: "ready", text: "校验通过", success: true, ...fields,
    });
  }
  return { ...view, sent, notices, reply };
}

test("speech settings follow the panel language and preserve the chosen folder", async () => {
  const p = dictationPanel(async () => "/models/语音识别", "en-US");
  p.ui.menu = "settings";
  assert.match(p.popup(), /Speech Recognition/);
  assert.ok(actions(p.popup()).includes("language"));
  p.voiceAction("voiceSettings");
  p.reply({ bundled: true });
  assert.match(p.voiceSettingsView(), /Built-in model.*Choose folder/s);
  await p.voiceAction("chooseVoice");
  p.reply({ text: "SenseVoice Small 已通过试加载和解码校验。" });
  const view = p.voiceSettingsView();
  assert.match(view, /Verified.*\/models\/语音识别.*Import.*Save/s);
  assert.doesNotMatch(view.replace("/models/语音识别", ""), /\p{Script=Han}/u);
  p.voiceModelUpdate({ error: "听写模型准备中断，请重新开麦。" });
  assert.match(p.voiceSettingsView(), /Dictation setup was interrupted/);
});

test("checking a compatible ONNX folder is separate from loading the active recognizer", async () => {
  const p = dictationPanel(async () => "/own");
  p.voiceAction("voiceSettings");
  p.reply();
  const html = p.voiceSettingsView();
  assert.match(html, /model\.int8\.onnx.*或 model\.onnx.*tokens\.txt/);
  assert.match(html, /试加载.*解码/);
  await p.voiceAction("chooseVoice");
  p.reply();
  assert.match(p.voiceSettingsView(), /所选目录 · 未保存.*校验通过.*\/own/s);
  assert.doesNotMatch(p.voiceSettingsView(), /已加载/);
  p.voiceAction("saveVoice");
  p.reply();
  assert.doesNotMatch(p.voiceSettingsView(), /已加载/);
  p.voiceModelUpdate({ notice: "" });
  assert.match(p.voiceSettingsView(), /当前听写模型已加载/);
});

test("bundled dictation works offline and rechecking tracks the resolved default directory", () => {
  const p = dictationPanel();
  const bundled = { bundled: true, directory: "/app/voice" };
  p.voiceAction("voiceSettings");
  p.reply(bundled);
  assert.match(p.voiceSettingsView(), /当前 · 内置模型.*校验通过.*\/app\/voice.*离线/s);
  assert.doesNotMatch(p.voiceSettingsView(), /自动下载|data-act="defaultVoice"/);
  p.voiceAction("checkVoice");
  assert.equal(p.sent.at(-1).source, "default");
  assert.equal(p.sent.at(-1).directory, undefined);
  p.reply();
  assert.match(p.voiceSettingsView(), /当前 · 默认缓存.*\/cache/s);
  assert.doesNotMatch(p.voiceSettingsView(), /\/app\/voice/);
  p.voiceAction("checkVoice");
  p.reply(bundled);
  assert.match(p.voiceSettingsView(), /当前 · 内置模型.*\/app\/voice/s);
  p.voiceAction("checkVoice");
  p.reply({ success: false, state: "missing", text: "文件缺失" });
  assert.match(p.voiceSettingsView(), /当前 · 默认缓存.*文件缺失.*\/cache.*重试默认模型/s);
});

test("restoring defaults from a local folder can select the bundled model", () => {
  const p = dictationPanel();
  p.voiceAction("voiceSettings");
  p.reply({ source: "local", directory: "/local" });
  assert.match(p.voiceSettingsView(), /导入默认缓存.*恢复默认模型/s);
  p.voiceAction("defaultVoice");
  p.reply({ bundled: true, directory: "/app/voice" });
  assert.match(p.voiceSettingsView(), /当前 · 内置模型.*\/app\/voice/s);
  assert.doesNotMatch(p.voiceSettingsView(), /已恢复默认缓存|\/local/);
});

test("failed revalidation during reload or import invalidates the current directory", () => {
  for (const action of ["saveVoice", "importVoice"]) {
    const p = dictationPanel();
    p.voiceAction("voiceSettings");
    p.reply({ source: "local", directory: "/current" });
    assert.match(p.voiceSettingsView(), /校验通过/);
    p.voiceAction(action);
    p.reply({ success: false, state: "invalid", text: "tokens.txt 校验失败" });
    const html = p.voiceSettingsView();
    assert.doesNotMatch(html, /校验通过/);
    assert.match(html, /校验失败.*\/current.*tokens.txt 校验失败/s);
    assert.match(html, /data-act="saveVoice"[^>]*disabled/);
    assert.match(html, /data-act="importVoice"[^>]*disabled/);
    p.voiceAction("checkVoice");
    p.reply();
    assert.match(p.voiceSettingsView(), /校验通过/);
  }
});

test("dismissing a download error keeps the runtime failure and retry available in voice settings", () => {
  for (const state of ["missing", "ready"]) {
    const p = dictationPanel();
    p.voiceModelUpdate({ error: "听写准备失败" });
    assert.match(p.issueView(), /听写准备失败/);
    p.voiceAction("dismissModelNotice");
    assert.doesNotMatch(p.issueView(), /听写准备失败/);
    p.voiceAction("voiceSettings");
    p.reply({ state });
    assert.match(p.voiceSettingsView(), /听写准备失败.*重试默认模型/s);
    p.voiceAction("defaultVoice");
    assert.equal(p.sent.at(-1).source, "default");
    p.reply();
    p.voiceModelUpdate({ error: "重试失败" });
    assert.match(p.issueView(), /重试失败/);
  }
});

test("local folder can replace a downloading model only after validation, without switching agents", async () => {
  const dir = "/语言模型/<Speech> & files";
  const { voiceAction, voiceSettingsView, voiceModelUpdate, settings, sent, reply } = dictationPanel(async () => dir);
  voiceModelUpdate({ downloading: true });
  voiceAction("voiceSettings");
  assert.deepEqual(Object.keys(sent[0]).sort(), ["action", "op", "request"]);
  assert.equal(sent[0].action, "voice_settings");
  assert.equal(sent[0].op, "status");
  reply({ state: "missing", text: "缓存缺失" });
  assert.match(voiceSettingsView(), /SenseVoice Small.*默认缓存.*\/cache/s);
  await voiceAction("chooseVoice");
  assert.equal(sent[1].op, "check");
  assert.equal(sent[1].source, "local");
  assert.equal(sent[1].directory, dir);
  voiceAction("saveVoice");
  reply({ request: "stale" });
  voiceAction("importVoice");
  assert.equal(sent.length, 2);
  reply({ state: "invalid", success: false, text: "tokens.txt 校验失败" });
  assert.match(voiceSettingsView(), /\/cache.*&lt;Speech&gt; &amp; files.*tokens.txt 校验失败/s);
  voiceAction("saveVoice");
  voiceAction("importVoice");
  assert.equal(sent.length, 2);
  voiceAction("checkVoice");
  assert.equal(sent[2].directory, dir);
  reply();
  voiceAction("saveVoice");
  assert.equal(sent[3].op, "save");
  assert.equal(sent[3].directory, dir);
  reply({ text: "已保存" });
  assert.match(voiceSettingsView(), /本地目录.*已保存/s);
  assert.doesNotMatch(voiceSettingsView(), /\/cache|模型已加载/);
  voiceModelUpdate({ downloading: false, loading: true });
  assert.match(voiceSettingsView(), /正在加载/);
  voiceModelUpdate({ downloading: false, error: "加载失败" });
  assert.match(voiceSettingsView(), /加载失败/);
  settings.notice = "其他提示";
  voiceAction("defaultVoice");
  assert.equal(sent[4].op, "save");
  assert.equal(sent[4].source, "default");
  assert.equal(sent[4].directory, undefined);
  reply({ state: "missing", text: "已恢复默认" });
  voiceModelUpdate({ loading: true });
  assert.doesNotMatch(voiceSettingsView(), /加载失败|&lt;Speech&gt;/);
  voiceModelUpdate({ downloading: false, notice: "" });
  assert.match(voiceSettingsView(), /校验通过.*当前听写模型已加载/s);
  assert.equal(settings.notice, "其他提示");
  assert.equal(settings.switching, "");
});

test("returning from voice settings discards the draft and ignores any late folder or status result", async () => {
  let finish;
  const p = dictationPanel(() => new Promise(resolve => { finish = resolve; }));
  p.voiceAction("voiceSettings");
  p.reply();
  const choosing = p.voiceAction("chooseVoice");
  p.voiceAction("cancelVoice");
  p.voiceAction("voiceSettings");
  p.reply({ source: "local", directory: "/original" });
  finish("/discarded");
  await choosing;
  assert.equal(p.sent.length, 2);
  p.reply({ request: p.sent[0].request, directory: "/late" });
  assert.match(p.voiceSettingsView(), /\/original/);
  assert.doesNotMatch(p.voiceSettingsView(), /discarded|late/);
  p.voiceAction("checkVoice");
  assert.equal(p.sent.at(-1).directory, "/original");
  p.reply();
  p.configure({ mode: "realtime" });
  assert.match(p.voiceSettingsView(), /仅用于普通模式听写/);
  assert.doesNotMatch(p.voiceSettingsView(), /data-act="testMic"/);
});

test("directory picker cancellation, rejection and failed imports preserve the current source", async () => {
  let step = 0;
  const { voiceAction, voiceSettingsView, sent, reply } = dictationPanel(async () => {
    if (++step === 1) throw new Error("private");
    if (step === 3) return "/new";
  });
  voiceAction("voiceSettings");
  reply({ source: "local", directory: "/old" });
  await voiceAction("chooseVoice");
  assert.match(voiceSettingsView(), /无法打开/);
  assert.doesNotMatch(voiceSettingsView(), /private/);
  await voiceAction("chooseVoice");
  assert.equal(sent.length, 1);
  await voiceAction("chooseVoice");
  reply();
  voiceAction("importVoice");
  assert.equal(sent.at(-1).op, "import");
  assert.equal(sent.at(-1).source, "local");
  assert.equal(sent.at(-1).directory, "/new");
  reply({ success: false, state: "invalid", text: "导入失败" });
  assert.match(voiceSettingsView(), /\/old.*\/new.*导入失败/s);
  voiceAction("checkVoice");
  reply();
  voiceAction("importVoice");
  reply({ source: "default", directory: "/cache", text: "已导入" });
  assert.match(voiceSettingsView(), /默认缓存.*\/cache.*已导入/s);
  assert.doesNotMatch(voiceSettingsView(), /\/old|\/new/);
});

test("voice settings block changes during a task, microphone preparation, capture and session switching", async () => {
  const p = dictationPanel(async () => "/new");
  p.ui.menu = "settings";
  for (const field of ["active", "preparing"]) {
    p.voiceState[field] = true;
    assert.match(p.popup(), /data-act="voiceSettings"[^>]*disabled/);
    p.voiceAction("voiceSettings");
    p.voiceState[field] = false;
  }
  p.settings.switching = "new";
  p.voiceAction("voiceSettings");
  assert.equal(p.sent.length, 0);
  p.settings.switching = "";
  p.voiceAction("voiceSettings");
  p.reply();
  p.setTask(new p.PanelTask("1", { kind: "text" }));
  p.voiceAction("defaultVoice");
  await p.voiceAction("chooseVoice");
  assert.equal(p.sent.length, 1);
});

test("a missing optional voice model leaves normal dictation available and stays out of realtime", () => {
  for (const windows of [false, true]) {
    const { voiceState, popup, ui, inputControls, configure } = panel(false, true, windows);
    configure({ mode: "normal" });
    ui.menu = "commands";
    voiceState.modelNotice = "未安装多人语音模型，仍可使用普通听写。";
    assert.match(popup(), /未安装多人语音模型/);
    assert.match(inputControls(), /开启本机听写/);
    assert.doesNotMatch(inputControls(), /正在下载|disabled/);
    configure({ mode: "realtime" });
    assert.doesNotMatch(popup(), /未安装多人语音模型/);
  }
});

test("developer captions replace corrected clauses and keep other phrases", () => {
  const { PanelTask } = panel(true, true, true);
  const task = new PanelTask("1", { kind: "voice", capture: "old", utterance: "1", text: "查小王" });
  task.receive({ type: "resumed", capture: "old", utterance: "1", text: "查小黄" });
  task.receive({ type: "resumed", capture: "old", utterance: "1", text: "查小黄。" });
  task.receive({ type: "resumed", capture: "new", utterance: "1", text: "看明天" });
  assert.equal(task.question, "查小黄。\n看明天");
});

test("release shows the submitted task and current step while keeping drafts and clarification", () => {
  for (const windows of [false, true]) {
    const { PanelTask, releaseTask, editor, voiceState, setTask } = panel(false, true, windows);
    editor.value = "留着手写草稿";
    voiceState.active = voiceState.speaking = true;
    voiceState.transcript = "未提交的听写";
    assert.equal(releaseTask(), "");
    const task = new PanelTask("1", { kind: "text", text: "文字指令" });
    setTask(task);
    task.receive({ type: "resumed", capture: "m", utterance: "1", text: "语音补充" });
    task.receive({ type: "status", busy: true, step: true, text: "在保存窗口中选择桌面" });
    assert.match(releaseTask(), /文字指令/);
    assert.match(releaseTask(), /语音补充/);
    assert.match(releaseTask(), /在保存窗口中选择桌面/);
    assert.doesNotMatch(releaseTask(), /未提交的听写|留着手写草稿/);
    task.receive({ type: "done", outcome: "needs_input", text: "选哪个文件？" });
    assert.match(releaseTask(), /选哪个文件？/);
    assert.equal(editor.value, "留着手写草稿");
  }
});

test("the desktop agent shows replies and allows a typed supplement alongside Stop", () => {
  const ui = panel(false, true);
  ui.configure({
    executionMode: "foreground",
    type: "status", asyncAgent: true, configured: true, modelId: "deepseek",
    models: [{id: "deepseek", model: "deepseek-flash", mode: "normal"}],
  });
  const task = new ui.PanelTask("1", { kind: "text", text: "开始" });
  ui.setTask(task);
  ui.editor.value = "继续";
  assert.equal(ui.deferText(), false);
  assert.match(ui.releaseTask(), /data-act="interrupt"/);
  assert.match(ui.inputControls(), /data-act="submit"/);
  task.receive({ type: "status", busy: true, step: true, phase: "acting", text: "正在执行 click" });
  assert.equal(ui.activityLabel(task), "操作中");
  task.receive({ type: "status", busy: false, outcome: "answered", text: "<a>回答" });
  assert.match(ui.formattedReply(task.reply), /&lt;a&gt;回答/);
  assert.doesNotMatch(ui.releaseTask(), /<a>/);
  assert.match(ui.releaseTask(), /data-act="copy"/);
});

test("DashScope realtime shows the session outcome for the original desktop task", () => {
  const models = [
    { id: "qwen", mode: "realtime", protocol: "realtime", provider: "dashscope" },
    { id: "gpt", mode: "realtime", protocol: "realtime", provider: "openai" },
    { id: "chat", mode: "normal", protocol: "chat_completions", provider: "dashscope" },
  ];
  for (const executionMode of ["foreground", "background"]) {
    const p = panel(false, true);
    const select = modelId => p.configure({ type: "status", asyncAgent: true, executionMode, models, modelId });
    for (const [event, label] of [
      [{ type: "cancelled" }, "已停止"],
      [{ type: "done", outcome: "stopped" }, "已停止"],
      [{ type: "done", outcome: "unverified" }, "结果未核实"],
      [{ type: "error" }, "会话异常"],
      [{ type: "done", outcome: "completed" }, "已完成"],
    ]) {
      for (const id of ["qwen", "gpt", "chat"]) {
        select(id);
        const task = new p.PanelTask("1", { kind: "text" });
        p.setTask(task);
        select(id === "qwen" ? "gpt" : "qwen");
        task.receive(event);
        const expected = id === "qwen" || ["stopped", "completed"].includes(event.outcome) ? label : "未完成";
        const row = p.releaseTask();
        assert.match(row, new RegExp('role="status">' + expected + "</span>"));
        assert.equal(row.includes("idle-dot"), expected === "已停止");
      }
    }
  }
});

test("background holds the tool title until another call, stop or completion", () => {
  for (const windows of [false, true]) {
    const p = panel(false, true, windows);
    p.configure({ type: "status", asyncAgent: true, configured: true, executionMode: "background" });
    const task = new p.PanelTask("1", { kind: "text", text: "开始" });
    p.setTask(task);
    const step = (phase, text) => {
      task.receive({ type: "status", busy: true, step: true, phase, text });
      return p.activityLabel(task);
    };
    assert.equal(step("waiting", "private"), "等待响应");
    assert.equal(step(undefined, "正在处理…"), "正在处理…");
    assert.equal(step("acting", "打开备忘录"), "打开备忘录");
    assert.equal(step("checking", "正在核对操作结果…"), "打开备忘录");
    task.receive({type:"trace", kind:"call", text:"private"});
    task.receive({type:"status", busy:true, text:"private"});
    assert.equal(p.activityLabel(task), "打开备忘录");
    p.ui.folded = true;
    assert.equal(step("acting", "查看 <计划>"), "查看 <计划>");
    assert.doesNotMatch(p.releaseTask(), /<计划>/);
    assert.equal(step("acting", "正在操作…"), "正在操作…");
    assert.equal(step("checking", "正在核对操作结果…"), "正在核对操作结果…");
    assert.equal(step("acting", "检查日期"), "检查日期");
    assert.equal(step(undefined, "画面已更新，正在核对…"), "检查日期");
    assert.equal(step("updated", "已收到补充"), "检查日期");
    assert.equal(step("checking", "正在核对操作结果…"), "检查日期");
    assert.equal(step(undefined, "继续检查"), "检查日期");
    assert.equal(step("thinking", "private"), "检查日期");
    for (const event of [
      { type: "replanning" }, { type: "resumed" }, { type: "speech", accepted: true },
      { type: "answer_delta", text: "回复" },
    ]) {
      task.receive(event);
      assert.equal(p.activityLabel(task), "检查日期");
    }
    p.ui.editing = true;
    assert.equal(p.activityLabel(task), "检查日期");
    p.ui.editing = false;
    task.receive({ type: "stopping" });
    assert.equal(p.activityLabel(task), "正在停止");
    assert.equal(task.stepTitle, "");
    assert.equal(step("waiting", "private"), "等待响应");
    assert.equal(step("acting", "读取日程"), "读取日程");
    task.receive({type:"status", busy:false, outcome:"answered", text:"完成"});
    assert.equal(task.stepTitle, "");
    assert.equal(step(undefined, "正在处理…"), "正在处理…");
  }
});

test("the release panel keeps the composer and supports collapse while running", () => {
  for (const win of [true,false]) {
    const p=panel(false,true,win);
    p.configure({type:"status",asyncAgent:true,configured:true});
    p.setTask(new p.PanelTask("1",{kind:"text",text:"private"}));
    assert.match(p.inputControls(),/submit/);
    assert.match(p.footer(),/更多操作/);
    assert.match(p.footer(),/data-act="commands".*data-act="close"/s);
    assert.doesNotMatch(p.releaseTask(),/private/);
    p.ui.folded=true;
    assert.match(p.releaseTask(),/停止任务/);
    assert.match(p.releaseTask(),/展开悬浮窗/);
    assert.match(p.releaseTask(),/data-act="close"/);
  }
});

test("the live panel displays only phases and provisional final answers", () => {
  const ui=panel(false, true);
  ui.configure({type:"status",asyncAgent:true, configured:true});
  const t=new ui.PanelTask("1",{kind:"text", text:"hello"});
  ui.setTask(t);
  t.receive({type:"status",busy:true,step:true,phase:"thinking",text:"secret"});
  assert.doesNotMatch(ui.releaseTask(),/secret/);
  assert.equal(ui.activityLabel(t), "思考中");
  t.receive({type:"answer_delta",text:"<foo>"});
  t.receive({type:"answer_delta",text:"OK"});
  assert.equal(t.partial,"<foo>OK");
  t.receive({type:"status",busy:false,outcome:"answered",text:"final"});
  t.receive({type:"answer_delta",text:"late"});
  assert.equal(t.partial,"");
  assert.equal(t.reply,"final");
});

test("the live caption follows just the latest voice instruction, independently of typing and answers", () => {
  const p = panel(false, true);
  p.configure({ type: "status", asyncAgent: true, configured: true });
  p.editor.value = "保留草稿";
  p.voiceState.transcript = "打开日";
  assert.equal(p.voiceCaption(), "打开日");
  const task = new p.PanelTask("1", { kind: "voice", text: "打开日历" });
  p.setTask(task);
  p.voiceState.transcript = "";
  assert.equal(p.voiceCaption(), "打开日历");
  p.voiceState.transcript = "改为";
  assert.equal(p.voiceCaption(), "改为");
  p.voiceState.transcript = "";
  task.receive({ type: "resumed", capture: "mic", utterance: "2", text: "改为明天" });
  task.receive({ type: "speech", accepted: true, text: "已收到" });
  task.receive({ type: "answer_delta", text: "正在查询" });
  assert.equal(p.voiceCaption(), "改为明天");
  assert.equal(task.partial, "正在查询");
  assert.equal(p.editor.value, "保留草稿");
  p.ui.folded = true;
  assert.equal(p.voiceCaption(), "");
  p.ui.folded = false;
  assert.equal(p.voiceCaption(), "改为明天");
  p.setTask(new p.PanelTask("2", { kind: "text", text: "新的文字任务" }));
  assert.equal(p.voiceCaption(), "");
});

test("phase changes and waiting for input reuse the same live activity markup", () => {
  const p = panel(false, true);
  p.configure({ type: "status", asyncAgent: true, configured: true });
  const task = new p.PanelTask("1", { kind: "text", text: "start" });
  p.setTask(task);
  const row = p.releaseTask();
  assert.match(row, /class="wave"/);
  for (const [phase, label] of [["thinking", "思考中"], ["acting", "操作中"], ["observing", "观察中"]]) {
    task.receive({ type: "status", busy: true, step: true, phase });
    assert.equal(p.activityLabel(task), label);
    assert.equal(p.releaseTask(), row);
  }
  p.ui.editing = true;
  assert.equal(p.activityLabel(task), "等待输入结束");
  assert.equal(p.releaseTask(), row);
  task.receive({ type: "stopping" });
  assert.equal(p.activityLabel(task), "正在停止");
  assert.equal(p.releaseTask(), row);
});

test("a queued task resumes after stopping without a terminal status between turns", () => {
  for (const event of [
    { type: "status", busy: true, phase: "observing", step: true },
    { type: "resumed" }, { type: "replanning" }, { type: "speech", accepted: true },
  ]) {
    const p = panel(false, true);
    p.configure({ type: "status", asyncAgent: true, configured: true });
    const task = new p.PanelTask("1", { kind: "text", text: "start" });
    p.setTask(task);
    task.receive({ type: "stopping" });
    task.receive({ type: "status", busy: true, outcome: "stopped", phase: "observing" });
    task.receive({ type: "answer_delta", text: "old" });
    assert.equal(task.partial, "");
    assert.equal(p.activityLabel(task), "正在停止");
    task.receive(event);
    assert.equal(task.stopping, false);
    assert.notEqual(p.activityLabel(task), "正在停止");
    task.receive({ type: "answer_delta", text: "new" });
    assert.equal(task.partial, "new");
    assert.equal(p.activityLabel(task), "生成回复中");
  }
});

test("an idle desktop can switch execution scope without losing a language or rewriting a model name", () => {
  const p = panel(false, true, false, {navigator: {platform:"MacIntel",language:"en-US"}});
  p.configure({type:"status", asyncAgent:true, configured:true, models:[{id:"test",model:"思考中"}],modelId:"test"});
  assert.match(p.footer(), /data-act="execution"/);
  assert.match(p.footer(), /思考中/);
  p.ui.menu="execution";
  assert.match(p.popup(), /Background/);
  p.ui.menu="diagnostics";
  assert.match(p.popup(), /Export/);
  assert.doesNotMatch(p.popup(), /导出/);
});

test("desktop exposes only deep thinking and quick actions on both platforms", () => {
  for (const windows of [true, false]) {
    const {configure, ui, popup} = panel(false, true, windows);
    configure({type:"status", asyncAgent:true, configured:true});
    ui.menu="reasoning";
    assert.deepEqual(actions(popup()), ["back", "effort-high", "effort-fast"]);
    assert.match(popup(), /effort-high" role="switch" aria-checked="true"/);
    assert.match(popup(), /effort-fast" role="switch" aria-checked="false"/);
    configure({type:"status", asyncAgent:true, reasoning:{high:false,fast:true}});
    assert.match(popup(), /effort-high" role="switch" aria-checked="false"/);
    assert.match(popup(), /effort-fast" role="switch" aria-checked="true"/);
  }
});
