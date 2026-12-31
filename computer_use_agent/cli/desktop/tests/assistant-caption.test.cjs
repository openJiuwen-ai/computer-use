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
  const { view, voiceCaption } = vm.runInContext(`({
    view(message) {
      if (message.type === "status") configure(message);
      if (message.type === "started") activeTask = new PanelTask(message.id, message);
      if (message.type === "resumed") activeTask.receive(message);
      if (message.type === "voice") voiceUpdate(message);
    }, voiceCaption,
  })`, context);
  const host = [], native = [];
  const bridge = new Bridge({ host: msg => host.push(msg), native: msg => native.push(msg), view, releaseFocus() {} },
    false, false, windows);
  bridge.host({ type: "status", configured: true, asyncAgent: true, executionMode });
  bridge.command({ action: "mic" });
  const { capture } = native.at(-1);
  const emit = fields => bridge.native({ capture, utterance: "a", ...fields });
  return { emit, voiceCaption, host };
}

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
