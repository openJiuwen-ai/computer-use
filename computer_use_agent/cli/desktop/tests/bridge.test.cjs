// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { Bridge } = require("../dist/bridge.js");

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
test("ordinary stop followed by a new phrase before acknowledgement starts a fresh task", async () => {
  const { bridge, host, view, cmd, audio } = setup();
  cmd("submit", "first");
  cmd("stop");
  await audio("transcript", { text: "next", final: true });
  bridge.host({ type: "status", id: "2", busy: false });
  assert.equal(host.at(-1).type, "text");
  assert.equal(view.filter((m) => m.type === "started").at(-1).id, "3");
  assert.equal(view.filter((m) => m.type === "started").at(-1).text, "next");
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

test("an unavailable voice helper turns the microphone off", async () => {
  const { bridge, view } = setup();
  await bridge.native({ type: "unavailable" });
  assert.equal(view.at(-1).active, false);
  assert.equal(view.at(-1).error, "本机语音组件不可用。");
});

test("ordinary dictation text is visible on the release panel", async () => {
  const { audio, view } = setup();
  await audio("activity");
  assert.equal(view.at(-1).speaking, true);
  await audio("transcript", { text: "新建一个文件夹", final: true });
  assert.equal(view.find((m) => m.type === "started").text, "新建一个文件夹");
  assert.equal(view.at(-1).type, "voice");
  assert.equal(view.at(-1).active, true);
});

test("model download progress is shown before the microphone is ready", async () => {
  const { audio, view } = setup();
  await audio("prepare", { text: "正在下载听写模型 42%" });
  assert.equal(view.at(-1).active, true);
  assert.equal(view.at(-1).preparing, "正在下载听写模型 42%");
  await audio("ready");
  assert.equal(view.at(-1).preparing, "");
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
