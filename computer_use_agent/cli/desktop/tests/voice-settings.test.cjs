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

function panel(realtime = false, windows = false) {
  const host = [], view = [], native = [];
  const bridge = new Bridge({
    host: frame => host.push(frame), view: frame => view.push(frame),
    native: frame => native.push(frame), foreground: async () => ({}), releaseFocus() {},
  }, false, realtime, windows);
  return { host, view, native, bridge };
}

function testOnDesktops(name, check) {
  for (const platform of ["macOS", "Windows"]) {
    test(`${platform} ${name}`, () => check(panel(false, platform === "Windows")));
  }
}

testOnDesktops("microphone checks stay separate from tasks and stale samples", async ({ bridge, native, host, view }) => {
  bridge.command({action:"mic_test", op:"start", request:"test"});
  assert.deepEqual(native.at(-1), {action:"listen", testMic:true, capture:"test"});
  bridge.command({action:"mic"});
  assert.equal(native.length, 1);
  await bridge.native({type:"mic_sample", capture:"test", level:-43, done:true});
  assert.equal(view.at(-1).level, -43);
  bridge.command({action:"mic_test", op:"replay", request:"test"});
  assert.equal(native.at(-1).action, "replay");
  bridge.command({action:"mic_test", op:"stop", request:"test"});
  assert.deepEqual(native.at(-1), {action:"mute", testMic:true, capture:"test"});
  await bridge.native({type:"mic_sample", capture:"test", level:-5});
  assert.equal(view.at(-1).level, -43);
  assert.equal(host.length, 0);
  bridge.command({action:"mic"});
  bridge.command({action:"mic_test", op:"start", request:"late"});
  assert.equal(view.at(-1).type, "mic_sample");
  assert.ok(view.at(-1).error);
  assert.equal(native.at(-1).action, "listen");
  assert.ok(!native.at(-1).testMic);
});

testOnDesktops("quiet drafts stay local and ignore old captures", async ({ bridge, native, host, view }) => {
  bridge.command({action:"mic"});
  const capture = native.at(-1).capture;
  await bridge.native({type:"ready", capture});
  await bridge.native({type:"low_input", capture, level:-49});
  assert.equal(view.at(-1).level, -49);
  await bridge.native({type:"quiet_draft", capture, text:"执行指令"});
  assert.equal(view.at(-1).type, "quiet_draft");
  assert.deepEqual(host.map(frame => frame.type), ["mic_open"]);
  bridge.command({action:"mic"});
  bridge.command({action:"mic"});
  await bridge.native({type:"quiet_draft", capture, text:"旧指令"});
  assert.equal(view.filter(m => m.type === "quiet_draft").length, 1);
});

testOnDesktops("inserting a quiet draft mutes only its own capture", async ({ bridge, native, host }) => {
  bridge.command({action:"mic"});
  const capture = native.at(-1).capture;
  await bridge.native({type:"ready", capture});
  await bridge.native({type:"quiet_draft", capture, text:"核对内容"});
  bridge.command({action:"insert_quiet", capture});
  assert.deepEqual(native.at(-1), {action:"mute", capture});
  bridge.command({action:"insert_quiet", capture});
  assert.equal(native.length, 2);
  assert.deepEqual(host.map(m => m.type), ["mic_open"]);
});

test("Mac helper disconnect releases the microphone test and rejects late samples", async () => {
  const { bridge, native, host, view } = panel();
  bridge.command({ action: "mic_test", op: "start", request: "probe" });
  await bridge.native({ type: "unavailable" });
  assert.ok(view.some(msg => msg.type === "mic_sample" && msg.capture === "probe" && msg.error));
  await bridge.native({ type: "mic_sample", capture: "probe", done: true });
  assert.ok(!view.some(msg => msg.done));
  assert.equal(host.length, 0);
  bridge.command({ action: "mic" });
  assert.equal(native.at(-1).realtime, false);
});

test("Mac realtime keeps its original streaming microphone", () => {
  const { bridge, native } = panel(true);
  bridge.command({ action: "mic_test", op: "start", request: "probe" });
  assert.deepEqual(native, []);
  bridge.command({ action: "mic" });
  assert.equal(native.at(-1).realtime, true);
});

test("desktop assistant keeps quiet speech local during foreground and background tasks", async () => {
  for (const windows of [false, true]) {
    for (const executionMode of ["foreground", "background"]) {
      const { bridge, native, host, view } = panel(false, windows);
      bridge.host({ type: "status", asyncAgent: true, configured: true, executionMode });
      bridge.command({ action: "submit", text: "执行中" });
      bridge.command({ action: "mic" });
      const { capture } = native.at(-1);
      await bridge.native({ type: "ready", capture });
      await bridge.native({ type: "low_input", capture, level: -45 });
      await bridge.native({ type: "quiet_draft", capture, text: "只保留草稿" });
      assert.deepEqual(view.slice(-2).map(msg => msg.type), ["low_input", "quiet_draft"]);
      bridge.command({ action: "insert_quiet", capture });
      assert.deepEqual(native.at(-1), { action: "mute", capture });
      assert.deepEqual(host.map(msg => msg.type), ["text", "mic_open"]);
    }
  }
});

test("microphone testing bypasses ASR warmup and releases its own worker", async t => {
  const workers = [], frames = [];
  t.mock.method(require("node:child_process"), "spawn", (_python, args) => {
    const child = Object.assign(new EventEmitter(), {
      stdin: new PassThrough(), stdout: new PassThrough(), kill() {}, args,
    });
    workers.push(child);
    return child;
  });
  const port = windowsVoicePort("python", async frame => frames.push(frame));
  t.after(() => { port.close(); for (const worker of workers) worker.emit("exit"); });
  port.send({action:"warm"});
  const test = {testMic:true, capture:"probe"};
  port.send({...test, action:"listen"});
  assert.equal(workers.length, 2);
  assert.ok(workers[1].args.includes("--mic-test"));
  workers[1].stdout.write('{"type":"mic_sample","capture":"probe","level":-30}\n');
  assert.equal(frames.at(-1).level, -30);
  port.send({...test, action:"mute"});
  assert.equal(workers[1].stdin.writableEnded, true);
  assert.equal(workers[0].stdin.writableEnded, false);
});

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
