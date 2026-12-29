// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { EventEmitter } = require("node:events");
const { PassThrough } = require("node:stream");
const { macVoicePort } = require("../dist/mac-voice.js");

function setup(t) {
  const children = [], native = [], bridge = [];
  t.mock.method(require("node:child_process"), "spawn", (python, args) => {
    assert.equal(python, "/panel/python");
    assert.ok(args.includes("-B"));
    assert.equal(args.at(-1), "computer_use_agent.cli.mac_voice");
    const child = Object.assign(new EventEmitter(), {
      stdin: new PassThrough(), stdout: new PassThrough(), kill() { this.killed = true; },
      emitFrame(frame) { this.stdout.write(JSON.stringify(frame) + "\n"); },
    });
    children.push(child);
    return child;
  });
  let emit;
  const port = macVoicePort("/panel/python", async (frame) => bridge.push(frame), (callback) => {
    emit = callback;
    return { send: (frame) => native.push(frame), close() {}, foreground: async () => ({}) };
  });
  t.after(port.close);
  return { port, children, native, bridge, emit };
}

test("Mac warmup never opens a cancelled mic and only local PCM reaches SenseVoice Small", async (t) => {
  const { port, children, native, bridge, emit } = setup(t);
  port.send({ action: "warm" });
  port.send({ action: "listen", capture: "cancel" });
  port.send({ action: "drain", capture: "cancel" });
  children[0].emitFrame({ ready: true });
  assert.equal(bridge.at(-1).type, "drained");
  assert.equal(native.length, 0);
  port.send({ action: "listen", capture: "next" });
  assert.equal(native.at(-1).capture, "next");
  await emit({ type: "decode", phrase: "x", pcm: "AQI=" });
  assert.equal(JSON.parse(children[0].stdin.read()).pcm, "AQI=");
  assert.ok(!bridge.some((e) => e.pcm));
  children[0].emitFrame({ phrase: "x", text: "打开", final: false });
  assert.deepEqual(native.at(-1), { action: "decoded", phrase: "x", text: "打开", final: false });
  port.send({ action: "unload" });
  assert.ok(children[0].killed);
  const before = native.length;
  children[0].emitFrame({ phrase: "x", text: "已过期", final: true });
  assert.equal(native.length, before);
  port.send({ action: "listen", capture: "voice", realtime: true });
  await emit({ type: "pcm", capture: "voice", pcm: "AwQ=" });
  assert.equal(bridge.at(-1).pcm, "AwQ=");
  assert.equal(children.length, 1);
});

test("Mac sends turnEnd and the next speaker on the same decoder phrase back to Swift", (t) => {
  const { port, children, native, bridge } = setup(t);
  port.send({ action: "warm" });
  children[0].emitFrame({ ready: true });
  const frames = [
    { phrase: "p", turnEnd: "取消。", endSample: 16000 },
    { phrase: "p", text: "把文件保存到桌面。", final: true, endSample: 60800 },
  ];
  for (const frame of frames) children[0].emitFrame(frame);
  assert.deepEqual(native, frames.map(frame => ({ action: "decoded", ...frame })));
  assert.deepEqual(bridge, []);
});

test("Mac missing model, crash and retry leave the native helper usable", (t) => {
  const { port, children, native, bridge } = setup(t);
  port.send({ action: "listen", capture: "a" });
  children[0].emitFrame({ error: "请运行 openjiuwen-cua --import-voice DIR" });
  assert.deepEqual(bridge.at(-1), { type: "failure", capture: "a", error: "请运行 openjiuwen-cua --import-voice DIR" });
  assert.equal(native.length, 0);
  port.send({ action: "listen", capture: "b" });
  children[1].emitFrame({ ready: true });
  children[0].emit("close");
  assert.equal(native.at(-1).capture, "b");
  children[1].emit("close");
  assert.equal(native.at(-1).action, "decoded");
  assert.ok(native.at(-1).error);
  port.send({ action: "listen", capture: "c" });
  children[2].emitFrame({ ready: true });
  assert.equal(native.at(-1).capture, "c");
});
