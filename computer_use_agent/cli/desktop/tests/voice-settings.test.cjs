// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { EventEmitter } = require("node:events");
const { PassThrough } = require("node:stream");
const { Bridge } = require("../dist/bridge.js");
const { macVoicePort } = require("../dist/mac-voice.js");
const { windowsVoicePort } = require("../dist/native.js");

const directory = "/本地 语音/小模型";
const key = "JIUWEN_CUA_ASR_MODEL_DIR";
const local = { action: "voice_settings", request: "a", op: "save", source: "local", directory };
const saved = { type: "voice_settings", request: "a", op: "save", success: true, source: "local", directory };

function panel(realtime = false) {
  const host = [], view = [], native = [];
  const bridge = new Bridge({
    host: frame => host.push(frame), view: frame => view.push(frame),
    native: frame => native.push(frame), foreground: async () => ({}), releaseFocus() {},
  }, false, realtime);
  return { host, view, native, bridge };
}

test("checking the chosen folder sends no extra fields and never reloads the recognizer", () => {
  const { bridge, view, host, native } = panel();
  bridge.command(local);
  assert.equal(host.length, 0);
  assert.equal(view.at(-1).success, false);
  bridge.pickedVoiceDirectory(directory);
  bridge.command({ ...local, op: "check", apiKey: "private" });
  assert.deepEqual(host.at(-1), { ...local, op: "check", generation: undefined });
  bridge.host({ ...saved, op: "check" });
  assert.equal(view.at(-1).op, "check");
  assert.equal(native.length, 0);
});

test("only a matching saved directory reloads the worker without changing the Agent session", async () => {
  const { bridge, view, host, native } = panel();
  bridge.command({ action: "new_session", request: "start" });
  bridge.host({ type: "session", success: true, request: "start", generation: "existing" });
  await bridge.native({ type: "voice_model", downloading: true });
  bridge.pickedVoiceDirectory(directory);
  bridge.command(local);
  assert.deepEqual(host.at(-1), { ...local, generation: "existing" });
  for (const stale of [{generation: "previous"}, {generation: "existing",request: "b"}, {generation: "existing",op:"check"}])
    bridge.host({ ...saved, ...stale });
  assert.equal(native.length, 0);
  bridge.host({ ...saved, generation: "existing" });
  assert.equal(bridge.dictationEnv[key], directory);
  assert.deepEqual(native, [{action: "unload"}, {action: "warm"}]);
  assert.ok(view.some(m => m.type === "voice_model" && m.loading && !m.downloading));
  bridge.command({action: "submit", text: "继续"});
  assert.deepEqual(host.at(-1), {type: "text", text: "继续", generation: "existing"});
  bridge.host({ ...saved, generation: "existing" });
  assert.equal(native.length, 2);
});

test("failed imports leave the current worker intact and the microphone cannot open mid-save", () => {
  const { bridge, view, native } = panel();
  bridge.pickedVoiceDirectory(directory);
  bridge.command({ ...local, op: "import" });
  bridge.command({ action: "mic" });
  assert.equal(native.length, 0);
  bridge.host({ ...saved, op: "import", success: false, text: "错误" });
  assert.equal(view.at(-1).text, "错误");
  assert.equal(native.length, 0);
  bridge.command({ action: "mic" });
  assert.equal(native.at(-1).action, "listen");
  bridge.command(local);
  assert.equal(view.at(-1).success, false);
  bridge.command({action: "mic"});
  bridge.command(local);
  assert.equal(view.at(-1).success, false);
  assert.equal(native.at(-1).action, "drain");
});

test("worker startup failure ends the loading state even if the mic was never opened", async () => {
  const { bridge, view } = panel();
  bridge.pickedVoiceDirectory(directory);
  bridge.command(local);
  bridge.host(saved);
  await bridge.native({type: "unavailable"});
  assert.equal(view.at(-1).type, "voice_model");
  assert.ok(view.at(-1).error && !view.at(-1).loading);
});

test("realtime defers the new source until the next ordinary warmup, import resets it to the default", () => {
  const { bridge, native } = panel(true);
  bridge.pickedVoiceDirectory(directory);
  bridge.command(local);
  bridge.host(saved);
  assert.equal(native.length, 0);
  assert.equal(bridge.dictationEnv[key], directory);
  bridge.command({ action: "switch_mode", mode: "normal", request: "normal" });
  bridge.host({ type: "mode", request: "normal", mode: "normal", success: true, generation: "g" });
  assert.deepEqual(native, [{ action: "warm" }]);
  bridge.command({ ...local, op: "import", request: "i" });
  bridge.host({ ...saved, op: "import", request: "i", generation: "g", source: "default", directory: "/cache" });
  assert.ok(!(key in bridge.dictationEnv));
  assert.deepEqual(native.slice(-2), [{action: "unload"}, {action: "warm"}]);
});

for (const windows of [false, true]) test((windows ? "Windows" : "macOS") + " restarts dictation with the saved environment", t => {
  const workers = [];
  t.mock.method(require("node:child_process"), "spawn", (_python, args, options) => {
    const child = Object.assign(new EventEmitter(), {
      stdin: new PassThrough(), stdout: new PassThrough(), kill() {}, env: {...options.env},
    });
    workers.push(child);
    return child;
  });
  const env = { [key]: directory };
  const receive = async () => {};
  const port = windows ? windowsVoicePort("python", receive, env)
    : macVoicePort("python", receive, () => ({send() {}, close() {}}), env);
  t.after(() => { port.close(); for (const worker of workers) worker.emit("exit"); });
  port.send({action:"warm"});
  port.send({action:"unload"});
  delete env[key];
  port.send({action:"warm"});
  assert.deepEqual(workers.map(worker => worker.env[key]), [directory, undefined]);
});
