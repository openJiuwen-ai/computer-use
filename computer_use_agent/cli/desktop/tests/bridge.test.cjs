// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { Bridge } = require("../dist/bridge.js");

test("a late Windows device failure cannot close the next capture", async (t) => {
  const { EventEmitter } = require("node:events");
  const { PassThrough } = require("node:stream");
  const proc = Object.assign(new EventEmitter(), {
    stdin: new PassThrough(), stdout: new PassThrough(), kill() {},
  });
  t.mock.method(require("node:child_process"), "spawn", () => proc);
  const { windowsVoicePort } = require("../dist/native.js");
  const events = [];
  const port = windowsVoicePort("python", async (frame) => events.push(frame));
  port.send({ action: "listen", capture: "old" });
  port.send({ action: "mute", capture: "old" });
  port.send({ action: "listen", capture: "new" });
  for (const frame of [{ type: "failure", capture: "old" }, { type: "ready", capture: "new" }]) {
    proc.stdout.write(JSON.stringify(frame) + "\n");
  }
  port.close();
  proc.emit("exit");
  assert.deepEqual(events, [{ type: "ready", capture: "new" }]);
});

function setup(realtime = false, foreground = async () => ({})) {
  const host = [],
    view = [],
    native = [];
  const bridge = new Bridge(
    {
      host: (m) => host.push(m),
      view: (m) => view.push(m),
      native: (m) => native.push(m),
      foreground,
      releaseFocus() {},
    },
    false,
    realtime,
  );
  const cmd = (action, text) => bridge.command({ action, text });
  cmd("mic");
  const capture = native.at(-1).capture;
  const audio = (type, fields) => bridge.native({ type, capture, ...fields });
  return { bridge, host, view, native, cmd, audio };
}
test("Windows waits for actual capture and ignores cancelled, duplicate and realtime speech", async () => {
  const host = [], view = [], native = [];
  const ports = {
    host: m => host.push(m), view: m => view.push(m), native: m => native.push(m), releaseFocus() {},
  };
  const bridge = new Bridge(ports, false, false, true);
  bridge.command({ action: "mic" });
  const capture = native.at(-1).capture;
  assert.equal(view.at(-1).preparing, true);
  assert.equal(view.at(-1).active, false);
  await bridge.native({ type: "ready", capture });
  assert.equal(view.at(-1).active, true);
  const final = { type: "transcript", capture, phrase: 1, text: "打开", final: true };
  await bridge.native(final);
  await bridge.native(final);
  assert.deepEqual(host.map(m => m.text), ["打开"]);
  bridge.host({ type: "status", id: "1", busy: false });
  assert.equal(native.at(-1).action, "deadline");
  await bridge.native({ ...final, phrase: 2, text: "改成明天" });
  assert.equal(host.at(-1).type, "speech");
  assert.equal(host.at(-1).id, "1");
  bridge.command({ action: "interrupt" });
  await bridge.native({ ...final, phrase: 3 });
  assert.deepEqual(host.map(m => m.type), ["text", "speech", "stop"]);
  const count = native.length;
  new Bridge(ports, false, true, true).command({ action: "mic" });
  assert.equal(native.length, count);
});

test("stopping a Windows task drops the unfinished supplement but keeps listening", async () => {
  const host = [], native = [];
  const bridge = new Bridge({
    host: m => host.push(m), view() {}, native: m => native.push(m), releaseFocus() {},
  }, true, false, true);
  bridge.command({ action: "mic" });
  const capture = native.at(-1).capture;
  await bridge.native({ type: "ready", capture });
  await bridge.native({ type: "transcript", capture, phrase: 1, text: "第一句", final: true });
  await bridge.native({ type: "activity", capture, phrase: 2 });
  bridge.command({ action: "stop" });
  await bridge.native({ type: "transcript", capture, phrase: 2, text: "过期的补充", final: true });
  await bridge.native({ type: "transcript", capture, phrase: 3, text: "新任务", final: true });
  assert.deepEqual(host.map(m => m.text), ["第一句", undefined, "新任务"]);
  assert.ok(!native.some(m => m.action === "mute"));
});

test("ordinary stop followed by a new phrase before acknowledgement starts a fresh task", async () => {
  const { bridge, host, view, cmd, audio } = setup();
  cmd("submit", "first");
  cmd("stop");
  await audio("transcript", { text: "next", final: true });
  bridge.host({ type: "status", id: "2", busy: false });
  assert.equal(host.at(-1).type, "text");
  assert.equal(view.filter((m) => m.type === "started").at(-1).id, "3");
  assert.ok(!JSON.stringify(view).includes("next"));
});
test("ordinary speech accepted across task completion is still stoppable", async () => {
  const { bridge, host, cmd, audio } = setup();
  cmd("submit", "first");
  await audio("transcript", { text: "next", final: true });
  bridge.host({ type: "status", id: "1", busy: false });
  bridge.host({ type: "speech", id: "1", accepted: true });
  cmd("stop");
  assert.equal(host.at(-1).type, "stop");
});
test("opening a realtime text task precedes the first supplemental frame", async () => {
  let resolve;
  const pending = new Promise((r) => (resolve = r));
  const { host, cmd, audio } = setup(true, () => pending);
  cmd("submit", "first");
  const start = audio("start");
  resolve({});
  await start;
  await audio("pcm", { pcm: "AQ==" });
  assert.deepEqual(
    host.map((m) => m.action),
    ["start", "speech_start", "speech_audio"],
  );
});
test("late cancellation cannot mute a new capture", async () => {
  const { bridge, host, cmd, audio, native, view } = setup(true);
  await audio("start");
  assert.equal(view.at(-1).recordingFirst, true);
  cmd("mic");
  cmd("mic");
  bridge.host({ type: "cancelled", id: host[0].id });
  assert.equal(native.at(-1).action, "listen");
});
test("large foreground titles cannot break the Python framing limit", async () => {
  const { host, cmd } = setup(true, async () => ({ frontPid: 1, frontWindow: 2, frontTitle: "窗".repeat(24000) }));
  cmd("submit", "first");
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(host[0].frontWindow, 2);
  assert.ok(Buffer.byteLength(JSON.stringify(host[0])) < 65536);
});
test("muting during foreground lookup cancels the uncommitted first phrase", async () => {
  let resolve;
  const { host, cmd, audio } = setup(true, () => new Promise((r) => (resolve = r)));
  const start = audio("start");
  cmd("interrupt");
  resolve({});
  await start;
  assert.ok(!host.some((m) => m.action === "start"));
});

test("a multi-frame tool result reaches the developer view only once", () => {
  const view = [];
  const bridge = new Bridge({ view: (m) => view.push(m), host() {}, releaseFocus() {} }, true);
  bridge.command({ action: "submit", text: "test" });
  const frame = { id: "1", type: "trace", kind: "result", callId: "a", round: 1 };
  bridge.host({ ...frame, more: true, text: "大" });
  bridge.host({ ...frame, text: "回执" });
  assert.deepEqual(
    view.filter((m) => m.type === "trace"),
    [{ ...frame, text: "大回执" }],
  );
});

test("an old capture cannot deliver audio or close a later follow-up", async () => {
  const { cmd, host, audio, view } = setup(true);
  await audio("start");
  await audio("finish");
  cmd("mic");
  cmd("mic");
  await audio("expired");
  await audio("pcm", { pcm: "AQ==" });
  assert.equal(view.at(-1).active, true);
  assert.deepEqual(
    host.map((m) => m.action),
    ["start", "finish", "end_listening", "monitor_on"],
  );
});
