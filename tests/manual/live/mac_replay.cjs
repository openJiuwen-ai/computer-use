// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
const { spawn } = require("node:child_process");
const { join } = require("node:path");
const { createInterface } = require("node:readline");
const { setTimeout: sleep } = require("node:timers/promises");
const [build, python] = process.argv.slice(2);
const { Bridge } = require(join(build, "bridge.js"));
const { macVoicePort } = require(join(build, "mac-voice.js"));

const swift = spawn(join(build, "Replay"), [], { stdio: ["pipe", "pipe", "inherit"] });
const send = frame => swift.stdin.write(JSON.stringify(frame) + "\n");
let bridge, start, status, events, notice, error;
const elapsed = () => Math.round(performance.now() - start);
const receive = async frame => {
  if (frame.type === "voice_model") notice = frame.notice;
  if (frame.type === "failure" || (frame.error && frame.type === "voice_model")) error = new Error(frame.error);
  if (frame.utterance) events.push({ atMs: elapsed(), ...frame });
  await bridge.native(frame);
  if (["ready", "drained"].includes(frame.type)) status = frame.type;
};

// Replace the native socket with pipes. macVoicePort still runs the installed Python worker.
const port = macVoicePort(python, receive, callback => {
  let queue = Promise.resolve();
  createInterface({ input: swift.stdout }).on("line", line => {
    queue = queue.then(() => callback(JSON.parse(line))).catch(e => { error = e; });
  });
  return { send, close: () => swift.stdin.end(), foreground: async () => ({}) };
});

async function waitFor(type, timeout) {
  const deadline = performance.now() + timeout;
  while (status !== type) {
    if (error) throw error;
    if (swift.exitCode !== null || performance.now() >= deadline) throw new Error("未收到 " + type);
    await sleep(5);
  }
}

async function replay({ pcm, file, onsetMs, endMs }) {
  status = "";
  events = [];
  const host = [];
  const audio = Buffer.from(pcm, "base64");
  bridge = new Bridge({
    native: port.send, view() {}, releaseFocus() {}, foreground: port.foreground,
    host(frame) {
      if (frame.type === "speech") host.push({ atMs: elapsed(), ...frame });
    },
  }, false);
  bridge.command({ action: "mic" });
  await waitFor("ready", 35000);
  start = performance.now();
  for (let offset = 0; offset < audio.length; offset += 3200) {
    const block = audio.subarray(offset, offset + 3200);
    await sleep(Math.max(0, (offset + block.length) / 32 - elapsed()));
    if (error) throw error;
    send({ action: "block", block: block.toString("base64") });
  }
  bridge.command({ action: "mic" });
  await waitFor("drained", 9000);
  const first = events.find(e => e.type === "transcript" && e.text?.trim());
  const submit = host.find(e => e.event === "update" || e.event === "final");
  const final = host.findLast(e => e.event === "final");
  console.log(JSON.stringify({
    file, notice, onsetMs, endMs,
    firstTextMs: first && onsetMs !== null ? first.atMs - onsetMs : null,
    firstSubmitMs: submit && onsetMs !== null ? submit.atMs - onsetMs : null,
    finalDelayMs: final && endMs !== null ? final.atMs - endMs : null,
    events, host,
  }));
}

(async () => {
  for await (const line of createInterface({ input: process.stdin })) await replay(JSON.parse(line));
})().finally(() => port.close());
