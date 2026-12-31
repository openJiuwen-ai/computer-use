// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");
const { Bridge } = require("../dist/bridge.js");

function assistant(executionMode, windows) {
  const context = vm.createContext({
    window: { clearInterval, panel: { dev: false, voice: true, windows } },
    navigator: { platform: windows ? "Win32" : "MacIntel" }, performance,
  });
  for (const file of ["host-strings", "locale", "renderer-state", "renderer-view", "renderer-voice"]) {
    vm.runInContext(readFileSync(path.join(__dirname, "../dist", file + ".js"), "utf8"), context);
  }
  const { view, voiceCaption, task } = vm.runInContext(`({
    view(message) {
      if (message.type === "status" && !message.id) configure(message);
      if (message.type === "started") activeTask = new PanelTask(message.id, message);
      if (message.type === "resumed" || (message.type === "status" && message.id)) activeTask.receive(message);
      if (message.type === "voice") voiceUpdate(message);
    }, voiceCaption, task: () => activeTask,
  })`, context);
  const host = [], native = [], passive = [];
  const bridge = new Bridge({ host: msg => host.push(msg), native: msg => native.push(msg), view,
    passive: value => passive.push(value), releaseFocus() {} },
    false, false, windows);
  bridge.host({ type: "status", configured: true, asyncAgent: true, executionMode });
  bridge.command({ action: "mic" });
  const { capture } = native.at(-1);
  const emit = fields => bridge.native({ capture, utterance: "a", ...fields });
  return { emit, voiceCaption, host, native, passive, bridge, task };
}

test("after a model error a hold, resume and matching final leave the terminal result visible", async () => {
  for (const windows of [false, true]) {
    const { bridge, emit, task, passive, host, native } = assistant("foreground", windows);
    await emit({ type: "ready" });
    const speak = (text, final = false) => emit({ type: "transcript", text, final });
    await speak("把新文件放在桌面上。");
    await speak("把新文件放在桌面上。");
    const error = "模型网络请求中断，请检查连接后重试。";
    bridge.host({ type: "status", id: "1", busy: false, outcome: "error", text: error, uploadSlow: true });
    const end = task().end;
    assert.equal(task().running, false);
    await speak("把新文件放在文档里。");
    await speak("把新文件放在桌面上。");
    await speak("把新文件放在桌面上！", true);
    assert.deepEqual(host.filter(m => m.type === "speech").map(m => m.event), ["update", "hold", "resume", "final"]);
    assert.equal(task().running, false);
    assert.equal(task().end, end);
    assert.equal(task().reply, error);
    assert.deepEqual(passive, [true, false]);
    assert.equal(native.at(-1).action, "deadline");
    await emit({ type: "expired" });
    assert.equal(native.at(-1).action, "mute");
  }
});

test("a corrected final after a model failure reopens the same task", async () => {
  const { bridge, emit, task, passive, host } = assistant("foreground", false);
  await emit({ type: "transcript", text: "打开日历。" });
  await emit({ type: "transcript", text: "打开日历。" });
  bridge.host({ type: "status", id: "1", busy: false, outcome: "error", text: "请求中断" });
  await emit({ type: "transcript", text: "打开相册。", final: true });
  assert.equal(task().running, true);
  assert.equal(task().lastVoice, "打开相册。");
  assert.deepEqual(passive, [true, false, true]);
  assert.equal(host.at(-1).version, 2);
});

for (const executionMode of ["foreground", "background"]) {
  test(`${executionMode} captions keep the full utterance across clause submission and correction`, async () => {
    for (const windows of [false, true]) {
      const { emit, voiceCaption, host } = assistant(executionMode, windows);
      await emit({ type: "ready" });
      const speak = (text, fields) => emit({ type: "transcript", text, ...fields });
      await speak("打开浏览器，");
      await speak("打开浏览器，搜索今天");
      assert.equal(host.at(-1).text, "打开浏览器，");
      assert.equal(voiceCaption(), "打开浏览器，搜索今天");
      await speak("打开日历，查看明天");
      await speak("打开日历，查看明天的安排");
      assert.equal(host.at(-1).text, "打开日历，");
      assert.equal(voiceCaption(), "打开日历，查看明天的安排");
      await speak("打开日历，查看明天的安排。", { final: true });
      assert.equal(host.at(-1).event, "final");
      assert.equal(voiceCaption(), "打开日历，查看明天的安排。");
      await speak("还有", { utterance: "b" });
      await speak("旧句迟到", { utterance: "a" });
      assert.equal(voiceCaption(), "还有");
    }
  });
}
