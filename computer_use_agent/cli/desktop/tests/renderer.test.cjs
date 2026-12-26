// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

function panel(dev = true, voice = false, windows = false) {
  const context = vm.createContext({ window: { panel: { dev, voice, windows } }, performance, editor: { value: "" } });
  for (const file of ["renderer-state", "renderer-view", "renderer-debug"]) {
    vm.runInContext(readFileSync(path.join(__dirname, "../dist", file + ".js"), "utf8"), context);
  }
  return vm.runInContext(
    "({PanelTask, roundText, roundView, debugView, configure, settings, modelName, ui, releaseTask, inputHint, inputControls, " +
      "deferText, editor, voiceState, heading, developerStrip, timingShares, audioStatus, issueView, setTask: t=>activeTask=t})",
    context,
  );
}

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

test("close follows other controls only on Windows in both views", () => {
  for (const dev of [false, true]) {
    for (const [voice, windows] of [[true, false], [false, false], [false, true]]) {
      const { heading, developerStrip } = panel(dev, voice, windows);
      const actions = (html) => Array.from(html.matchAll(/data-act="([^"]+)"/g), (m) => m[1]);
      assert.deepEqual(actions(heading), windows ? ["commands", "close"] : ["close", "commands"]);
      if (dev) assert.equal(actions(developerStrip()).at(windows ? -1 : 0), "close");
    }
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
test("release keeps the spoken task and drops foreground application and developer data", () => {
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
    assert.doesNotMatch(releaseTask(), /操作中|old result|已回复|复制回复/);
    assert.match(inputControls(), /data-act="stop"/);
    task.receive({ ...terminal, text: "new result" });
    assert.equal(releaseTask(), "");
  }
});

test("release preserves actionable task states without rendering a reply", () => {
  const { PanelTask, releaseTask, setTask, ui } = panel(false);
  for (const outcome of ["stopped", "blocked", "needs_input", "partial", "unverified", "error"]) {
    const task = new PanelTask("1", { kind: "text" });
    setTask(task);
    task.receive({ type: "text", text: "interim" });
    task.receive({ type: "done", outcome, text: "final reply" });
    for (const folded of [true, false]) {
      ui.folded = folded;
      assert.ok(releaseTask().includes(task.phase));
      assert.doesNotMatch(releaseTask(), /final reply|interim|查看回复|复制回复/);
    }
    task.dismissed = true;
    assert.equal(releaseTask(), "");
  }
});

test("release keeps the input and replaces only send with stop during execution", () => {
  for (const mode of ["normal", "realtime"]) {
    const { PanelTask, releaseTask, inputControls, inputHint, ui, editor, settings, deferText, setTask } = panel(false);
    settings.configured = true;
    settings.current.mode = mode;
    editor.value = "你好";
    const hint = inputHint();
    assert.match(inputControls(), /data-act="submit"/);
    const task = new PanelTask("1", { kind: "text", text: editor.value });
    setTask(task);
    editor.value = "";
    assert.equal(inputHint(), hint);
    for (const folded of [false, true]) {
      ui.folded = folded;
      if (folded) assert.equal(releaseTask(), "");
      else {
        assert.match(releaseTask(), /你好/);
        assert.match(releaseTask(), /操作中/);
      }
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
      assert.match(inputHint(), speaking ? /正在听写|正在发送语音/ : /正在听/);
      assert.match(inputControls(), /data-act="mic"/);
      assert.match(inputControls(), /class="wave"/);
      assert.match(inputControls(), /M9 5a3 3 0 1 1 6 0v6/);
      assert.doesNotMatch(inputControls(), /data-act="finish_voice"/);
      assert.equal(inputControls().match(/<button/g).length, 1);
    }
    editor.value = "保留草稿";
    voiceState.transcript = "新建一个文件夹";
    assert.match(releaseTask(), /新建一个文件夹/);
    const task = new PanelTask("voice", { kind: "voice", text: "新建一个文件夹" });
    setTask(task);
    voiceState.transcript = "";
    for (const folded of [false, true]) {
      ui.folded = folded;
      if (folded) assert.equal(releaseTask(), "");
      else {
        assert.match(releaseTask(), /新建一个文件夹/);
        assert.match(releaseTask(), /操作中/);
      }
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
  }
});

test("release shows the task and only the current step while a task is running", () => {
  const { PanelTask, releaseTask, setTask } = panel(false);
  const task = new PanelTask("1", { kind: "voice", text: "在 VS Code 里新建文件" });
  setTask(task);
  assert.match(releaseTask(), /在 VS Code 里新建文件/);
  assert.match(releaseTask(), /操作中/);
  task.receive({ type: "status", busy: true, step: true, text: "查看当前桌面应用" });
  task.receive({ type: "status", busy: true, step: true, text: "正在核对操作结果…" });
  task.receive({ type: "status", busy: true, text: "文件已经保存到桌面，接下来核对窗口标题" });
  assert.equal(task.question, "在 VS Code 里新建文件");
  assert.match(releaseTask(), /在 VS Code 里新建文件/);
  assert.match(releaseTask(), /正在核对操作结果/);
  assert.doesNotMatch(releaseTask(), /查看当前桌面应用|文件已经保存到桌面|操作中/);
  task.receive({ type: "resumed", text: "保存到桌面" });
  assert.equal(task.question, "在 VS Code 里新建文件\n保存到桌面");
  task.receive({ type: "speech", accepted: true, text: "已收到补充，正在继续处理。" });
  assert.equal(task.question, "在 VS Code 里新建文件\n保存到桌面");
  assert.match(releaseTask(), /保存到桌面/);
  assert.match(releaseTask(), /正在核对操作结果/);
  task.receive({ type: "status", busy: true, step: true, text: "打开 Visual Studio Code" });
  assert.match(releaseTask(), /在 VS Code 里新建文件/);
  assert.match(releaseTask(), /打开 Visual Studio Code/);
  assert.doesNotMatch(releaseTask(), /正在核对操作结果|查看当前桌面应用/);
});

test("first-run model download is shown as progress instead of listening", () => {
  const { inputHint, inputControls, voiceState, audioStatus, issueView } = panel(false, true);
  voiceState.active = true;
  voiceState.preparing = "正在下载听写模型 42%";
  assert.equal(inputHint(), "正在下载听写模型 42%");
  assert.equal(audioStatus(), "正在下载听写模型 42%");
  assert.match(issueView(), /正在下载听写模型 42%/);
  assert.doesNotMatch(inputControls(), /class="wave"/);
  assert.match(inputControls(), /data-act="mic"/);
});
