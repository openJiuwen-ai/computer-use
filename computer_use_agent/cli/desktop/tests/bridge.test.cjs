// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { Bridge } = require("../dist/bridge.js");

test("a desktop realtime save is a catalog update even when admission fails", () => {
  const view = [], host = [], native = [];
  const bridge = new Bridge({
    host: m => host.push(m), view: m => view.push(m), native: m => native.push(m), releaseFocus() {},
  }, false);
  bridge.host({type:"status", asyncAgent:true, configured:true});
  const save = {action:"save_model", protocol:"realtime", request:"a", provider:"openai", model:"voice"};
  bridge.command(save);
  assert.equal(host.at(-1).action, "save_model");
  bridge.command({...save, request:"b"});
  assert.equal(view.at(-1).type, "model_result");
  bridge.host({type:"model_result", request:"a", success:true});
  bridge.command({action:"submit", text:"继续"});
  assert.equal(host.at(-1).type, "text");
  assert.equal(native.length, 0);
});

test("realtime-only startup keeps the desktop bridge in background mode", async () => {
  const host = [];
  const bridge = new Bridge({
    host: m => host.push(m), view() {}, native() {}, foreground: async () => ({}),
    releaseFocus() { assert.fail("background mode should keep focus"); },
  }, false, true);
  bridge.host({type:"config", asyncAgent:true, configured:true, executionMode:"background"});
  bridge.command({action:"submit", text:"继续"});
  await Promise.resolve();
  assert.equal(host.at(-1).action, "start");
});

test("realtime desktop releases focus and passes input through only in foreground", async () => {
  const host = [], passive = [], view = [];
  let releases = 0, lookups = 0;
  const bridge = new Bridge({
    host: m => host.push(m), view: m => view.push(m), native() {}, passive: value => passive.push(value),
    releaseFocus() { releases++; }, foreground: async () => { lookups++; return {frontApp:"Editor"}; },
  }, false, true);
  bridge.host({type:"config", asyncAgent:true, configured:true, executionMode:"background"});
  for (const executionMode of ["foreground", "background"]) {
    bridge.command({action:"switch_execution", request:executionMode, executionMode});
    assert.equal(host.at(-1).executionMode, executionMode);
    bridge.host({type:"execution", request:executionMode, executionMode, success:true});
    bridge.command({action:"submit", text:"test"});
    await Promise.resolve();
    assert.equal(host.at(-1).action, "start");
    assert.equal(host.at(-1).frontApp, executionMode === "foreground" ? undefined : "Editor");
    bridge.command({action:"switch_execution", request:"busy", executionMode:"background"});
    assert.equal(view.at(-1).success, false);
    bridge.host({type:"done", id:host.at(-1).id});
  }
  assert.equal(releases, 1);
  assert.equal(lookups, 1);
  assert.deepEqual(passive, [true, false]);
});

test("a failed model startup releases early input and allows repair", () => {
  const host = [], view = [];
  const bridge = new Bridge({
    host: m => host.push(m), view: m => view.push(m), native() {}, releaseFocus() {},
  }, false);
  bridge.command({ action: "submit", text: "early text" });
  bridge.host({ type: "status", configured: false, configError: "invalid model" });
  assert.equal(view.at(-2).type, "error");
  assert.equal(view.at(-2).id, view[0].id);
  assert.equal(view.at(-2).restoreDraft, true);
  bridge.command({ action: "save_model", request: "repair", modelId: "work" });
  assert.equal(host.at(-1).action, "save_model");
});

test("model management keeps credentials on the private host pipe and only save replaces the session", () => {
  const host = [], view = [], native = [];
  const bridge = new Bridge({
    host: m => host.push(m), view: m => view.push(m), native: m => native.push(m), releaseFocus() {},
  }, false);
  const draft = {
    modelId: "", label: "My model", baseUrl: "https://example.invalid/v1", model: "example",
    protocol: "responses", apiKey: "private-key", clearKey: false,
  };
  bridge.command({ action: "test_model", request: "test", ...draft, hidden: "ignored" });
  assert.deepEqual(host.at(-1), { action: "test_model", request: "test", ...draft, generation: undefined });
  bridge.host({ type: "model_result", success: true, request: "test" });
  assert.equal(view.at(-1).type, "model_result");
  bridge.command({ action: "save_model", request: "save", ...draft });
  assert.equal(host.at(-1).apiKey, draft.apiKey);
  bridge.host({ type: "mode", request: "save", success: true, generation: "next", mode: "normal" });
  for (const action of ["default_model", "delete_model"]) {
    bridge.command({ action, request: action, modelId: "one", apiKey: "ignored" });
    assert.deepEqual(host.at(-1), { action, request: action, modelId: "one", generation: "next" });
    bridge.host({ type: "model_result", success: true, request: action, generation: "next" });
  }
  bridge.command({ action: "submit", text: "after" });
  assert.equal(host.at(-1).generation, "next");
  bridge.command({ action: "test_model", request: "busy", ...draft });
  assert.equal(view.at(-1).success, false);
  assert.equal(view.at(-1).type, "model_result");
  assert(!JSON.stringify([view, native]).includes(draft.apiKey));
});

function windowsPort(t) {
  const { EventEmitter } = require("node:events");
  const { PassThrough } = require("node:stream");
  const proc = Object.assign(new EventEmitter(), {
    stdin: new PassThrough(), stdout: new PassThrough(), kill() {},
  });
  t.mock.method(require("node:child_process"), "spawn", () => proc);
  const { windowsVoicePort } = require("../dist/native.js");
  const events = [];
  const port = windowsVoicePort("python", async (frame) => events.push(frame));
  return { port, proc, events };
}

test("a late Windows device failure cannot close the next capture", async (t) => {
  const { port, proc, events } = windowsPort(t);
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

test("Windows delivers a draining final once after reopening", async (t) => {
  const { port, proc, events } = windowsPort(t);
  port.send({ action: "listen", capture: "old" });
  port.send({ action: "drain", capture: "old" });
  port.send({ action: "listen", capture: "new" });
  const final = { type: "transcript", capture: "old", text: "终稿", final: true };
  const drained = { type: "drained", capture: "old" };
  const ready = { type: "ready", capture: "new" };
  for (const frame of [final, drained, final, ready]) proc.stdout.write(JSON.stringify(frame) + "\n");
  port.close();
  proc.emit("exit");
  assert.deepEqual(events, [final, drained, ready]);
});

test("cancelling a pending Windows mic leaves an earlier final and a slow download intact", async () => {
  const native = [], host = [];
  const bridge = new Bridge({
    host: m => host.push(m), view() {}, native: m => native.push(m), releaseFocus() {},
  }, true, false, true);
  const toggle = () => bridge.command({ action: "mic" });
  toggle();
  const first = native.at(-1).capture;
  await bridge.native({ type: "ready", capture: first });
  toggle();
  toggle();
  const second = native.at(-1).capture;
  toggle();
  assert.deepEqual(native.at(-1), { action: "mute", capture: second });
  await bridge.native({ type: "voice_model", downloading: true });
  await bridge.native({ type: "transcript", capture: first, utterance: "1", text: "日历", final: true });
  assert.equal(host.at(-1).text, "日历");
  assert.ok(!host.at(-1).guards?.length);
});

test("a first download cancels a pending mic request and keeps text available", async () => {
  for (const windows of [true, false]) {
    const host = [], native = [];
    const bridge = new Bridge({
      host: m => host.push(m), view() {}, native: m => native.push(m), releaseFocus() {},
    }, true, false, windows);
    bridge.command({ action: "mic" });
    const capture = native.at(-1).capture;
    await bridge.native({ type: "preparing", capture });
    await bridge.native({ type: "voice_model", downloading: true });
    assert.deepEqual(native.at(-1), { action: "mute", capture });
    bridge.command({ action: "mic" });
    assert.equal(native.at(-1).action, "mute");
    bridge.command({ action: "submit", text: "文字任务" });
    assert.equal(host.at(-1).text, "文字任务");
    await bridge.native({ type: "voice_model", downloading: false, error: "下载中断" });
    assert.equal(native.at(-1).action, "mute");
    bridge.command({ action: "mic" });
    assert.equal(native.at(-1).action, "listen");
  }
});

function setup(realtime = false, foreground = async () => ({})) {
  const opens = [], host = [],
    view = [],
    native = [];
  const bridge = new Bridge(
    {
      host: (m) => (m.type === "mic_open" ? opens : host).push(m),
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
  return { bridge, host, opens, view, native, cmd, audio };
}
test("Windows waits for actual capture and ignores cancelled and duplicate speech", async () => {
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
  const final = { type: "transcript", capture, utterance: "1", text: "打开", final: true };
  await bridge.native(final);
  await bridge.native(final);
  assert.equal(host[0].type, "mic_open");
  assert.deepEqual(host.slice(1).map(m => m.text), ["打开"]);
  bridge.host({ type: "status", id: "1", busy: false });
  assert.equal(native.at(-1).action, "deadline");
  await bridge.native({ ...final, utterance: "2", text: "改成明天" });
  assert.equal(host.at(-1).type, "speech");
  assert.equal(host.at(-1).id, "1");
  bridge.command({ action: "interrupt" });
  await bridge.native({ ...final, utterance: "3" });
  assert.deepEqual(host.map(m => m.type), ["mic_open", "speech", "speech", "stop"]);
});

test("Windows realtime waits for the microphone then streams audio without dictation or warmup", async () => {
  const host = [], view = [], native = [];
  const bridge = new Bridge({
    host: m => host.push(m), view: m => view.push(m), native: m => native.push(m),
    releaseFocus() {}, foreground: async () => ({}),
  }, false, true, true);
  bridge.command({ action: "mic" });
  assert.equal(native.at(-1).realtime, true);
  const { capture } = native.at(-1);
  await bridge.native({ type: "prepare", capture, text: "正在下载人声检测模型 42%" });
  assert.equal(view.at(-1).active, false);
  assert.equal(view.at(-1).preparationText, "正在下载人声检测模型 42%");
  await bridge.native({ type: "ready", capture });
  assert.equal(view.at(-1).active, true);
  assert.equal(view.at(-1).preparationText, "");
  await bridge.native({ type: "start", capture });
  await bridge.native({ type: "pcm", capture, pcm: "AQ==" });
  await bridge.native({ type: "finish", capture });
  assert.deepEqual(host.map(m => m.action), ["start", "audio", "finish"]);
});

test("stopping a Windows task drops the unfinished supplement but keeps listening", async () => {
  const host = [], native = [];
  const bridge = new Bridge({
    host: m => host.push(m), view() {}, native: m => native.push(m), releaseFocus() {},
  }, true, false, true);
  bridge.command({ action: "mic" });
  const capture = native.at(-1).capture;
  await bridge.native({ type: "ready", capture });
  await bridge.native({ type: "transcript", capture, utterance: "1", text: "第一句", final: true });
  await bridge.native({ type: "activity", capture, utterance: "2" });
  bridge.command({ action: "stop" });
  await bridge.native({ type: "transcript", capture, utterance: "2", text: "过期的补充", final: true });
  await bridge.native({ type: "transcript", capture, utterance: "3", text: "新任务", final: true });
  assert.deepEqual(host.slice(1).map(m => m.text), ["第一句", undefined, "新任务"]);
  assert.ok(!native.some(m => m.action === "mute"));
});

test("ordinary stop followed by a new phrase before acknowledgement starts a fresh task", async () => {
  const { bridge, host, view, cmd, audio } = setup();
  cmd("submit", "first");
  cmd("stop");
  await audio("transcript", { text: "next", final: true });
  bridge.host({ type: "status", id: "2", busy: false });
  assert.equal(host.at(-1).type, "speech");
  assert.equal(host.at(-1).start, true);
  assert.equal(view.filter((m) => m.type === "started").at(-1).id, "3");
  assert.equal(host.at(-1).text, "next");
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

test("desktop permission checks go only to the host and survive a session change", () => {
  const host = [], native = [], view = [];
  const bridge = new Bridge({
    host: m => host.push(m), native: m => native.push(m), view: m => view.push(m), releaseFocus() {},
  }, false);
  bridge.command({ action: "new_session", request: "switch" });
  bridge.host({ type: "session", request: "switch", success: true, generation: "next" });
  for (const action of ["check_permissions", "open_permission_guide"]) {
    const request = "request-" + action;
    bridge.command({ action, request });
    assert.deepEqual(host.at(-1), { action, request });
    const response = { type: "permissions", request, accessibility: true, input: true, screenCapture: false };
    bridge.host(response);
    assert.deepEqual(view.at(-1), response);
  }
  assert.deepEqual(native, []);
});

test("an unavailable voice helper turns the microphone off", async () => {
  const { bridge, view } = setup();
  await bridge.native({ type: "unavailable" });
  assert.equal(view.at(-1).active, false);
  assert.equal(view.at(-1).error, "本机语音组件不可用。");
});

test("release shows microphone activity while dictation goes to the agent", async () => {
  const { audio, view, host } = setup();
  await audio("activity");
  assert.equal(view.at(-1).speaking, true);
  await audio("transcript", { text: "新建一个文件夹", final: true });
  assert.equal(view.find((m) => m.type === "started").text, "新建一个文件夹");
  assert.equal(host.at(-1).text, "新建一个文件夹");
  assert.equal(view.at(-1).type, "voice");
  assert.equal(view.at(-1).active, true);
});

test("an old capture cannot deliver audio or close a later follow-up", async () => {
  const { cmd, host, audio, view } = setup(true);
  await audio("start");
  await audio("finish");
  cmd("mic");
  cmd("mic");
  await audio("expired");
  await audio("pcm", { pcm: "AQ==" });
  assert.equal(view.findLast((m) => m.type === "voice").active, true);
  assert.deepEqual(
    host.map((m) => m.action),
    ["start", "finish", "end_listening", "monitor_on"],
  );
});

test("ordinary punctuation updates one cumulative utterance while listening", async () => {
  const { host, audio, view, bridge, native } = setup();
  const hear = (text, final = false) => audio("transcript", { text, final });
  await hear("打开日历");
  assert.equal(host.length, 0);
  await hear("打开日历，");
  assert.deepEqual(
    host.map((m) => m.text),
    ["打开日历，"],
  );
  assert.equal(view.at(-1).speaking, true);
  bridge.host({ type: "status", id: "1", busy: false });
  assert.equal(native.at(-1).action, "listen");
  await hear("打开日历，切到月");
  await hear("打开日历, 切到周视图。再");
  await hear("打开日历, 切到周视图。再");
  await hear("打开日历切到周视图，再看明天", true);
  assert.deepEqual(
    host.map((m) => m.text),
    ["打开日历，", "打开日历, 切到周视图。", "打开日历切到周视图，再看明天"],
  );
  assert.deepEqual(
    host.map((m) => m.event),
    ["update", "update", "final"],
  );
  assert.equal(host[1].id, "1");
  assert.equal(host[1].utterance, host[2].utterance);
  assert.deepEqual(
    host.map((m) => m.version),
    [1, 2, 3],
  );
  const captions = view.filter(m => m.type === "started" || m.type === "resumed");
  assert.equal(captions.length, host.length);
  assert.deepEqual(captions.map(m => m.text), host.map(m => m.text));
  assert.ok(captions.every(m => m.utterance === host[0].utterance));
});

test("no duplicate on final, and follow-up starts even when the model finished before silence", async () => {
  const { host, audio, bridge, native } = setup();
  await audio("transcript", { text: "继续", final: false });
  await audio("transcript", { text: "继续！", final: false });
  bridge.host({ type: "status", id: "1", busy: false });
  await audio("transcript", { text: "继续。", final: true });
  assert.equal(native.at(-1).action, "deadline");
  assert.deepEqual(
    host.map((m) => m.event),
    ["update", "final"],
  );
  assert.equal(host[0].version, host[1].version);
  await audio("transcript", { text: "继续。", final: true });
  assert.notEqual(host[1].utterance, host[2].utterance);
});

test("numbers, website names and bare delimiters do not submit fragments", async () => {
  const { host, audio } = setup();
  for (const text of ["，！", "输入3.", "输入3.14和1,000", "输入3.14和1,000到example.com"]) {
    await audio("transcript", { text, final: false });
  }
  assert.equal(host.length, 0);
  await audio("transcript", { text: "输入3.14和1,000到example.com；下一步", final: false });
  assert.equal(host[0].text, "输入3.14和1,000到example.com；");
});

test("empty previews never pause submitted work on either platform, and a missing final keeps the submitted text", async () => {
  for (const windows of [false, true]) {
    const host = [], native = [], view = [];
    const bridge = new Bridge({
      host: m => host.push(m), native: m => native.push(m), view: m => view.push(m), releaseFocus() {},
    }, false, false, windows);
    bridge.command({ action: "mic" });
    const capture = native.at(-1).capture;
    const send = (type, fields = {}) => bridge.native({ type, capture, utterance: "1", ...fields });
    await send("ready");
    await send("transcript", { text: "打开日历" });
    await send("transcript", { text: "打开日历，" });
    await send("transcript", { text: "" });
    await send("pause", { quietMs: 400 });
    await send("transcript", { text: "打开日历。" });
    await send("transcript", { text: "，！" });
    assert.deepEqual(host.map(m => m.event ?? m.type), ["mic_open", "update"]);
    await send("skipped", { error: "没有听清，请再说一次。" });
    assert.deepEqual(host.slice(1).map(m => [m.event, m.seq, m.version, m.text]), [
      ["update", 1, 1, "打开日历，"],
      ["final", 2, 1, "打开日历，"],
    ]);
    assert.notEqual(view.findLast(m => m.type === "voice")?.error, "没有听清，请再说一次。");
  }
});

test("losing audio during a rewrite never confirms the disputed instruction", async () => {
  for (const executionMode of ["ordinary", "foreground", "background"]) {
    for (const type of ["skipped", "failure", "drained", "transcript"]) {
      const { bridge, host, audio, view } = setup();
      bridge.host({ type: "status", configured: true, asyncAgent: executionMode !== "ordinary", executionMode });
      const say = (text, final = false) => audio("transcript", { utterance: "u", text, final });
      await say("找小王，");
      await say("找小王，然后");
      await say("找小李，然后");
      await audio(type, { utterance: "u", final: true });
      assert.deepEqual(host.map(m => [m.event, m.version, m.text]), [
        ["update", 1, "找小王，"], ["hold", 1, undefined], ["failed", 1, undefined],
      ]);
      assert.match(view.findLast(m => m.type === "voice").error, /听写未完成/);
      if (type === "skipped") {
        await say("找小李。", true);
        const { event, text, seq, version } = host.at(-1);
        assert.deepEqual([event, text, seq, version], ["final", "找小李。", 4, 2]);
      } else {
        await audio("drained");
        assert.equal(host.length, 3);
      }
    }
  }
});

test("a clipped Mac recording preserves a review draft and cannot confirm a partial", async () => {
  for (const submitted of [false, true]) {
    const { bridge, host, audio, view } = setup();
    bridge.host({ type: "status", configured: true, asyncAgent: true, executionMode: "foreground" });
    if (submitted) {
      await audio("transcript", { utterance: "u", text: "打开日历。" });
      await audio("transcript", { utterance: "u", text: "打开日历，然后" });
    }
    const draft = "打开日历，然后新建";
    const error = "录音已达一分钟，请核对转写后再发送。";
    await audio("failure", { utterance: "u", limitReached: true, error, draft });
    assert.deepEqual(host.map(m => m.event), submitted ? ["update", "failed"] : []);
    assert.ok(!JSON.stringify(host).includes("新建"));
    const voice = view.findLast(m => m.type === "voice");
    assert.equal(voice.active, false);
    assert.equal(voice.error, error);
    assert.equal(voice.draft, draft);
  }
});

test("stopping discards only the current recording's review draft", async () => {
  const { bridge, audio, cmd, native, view } = setup();
  bridge.host({ type: "status", configured: true, asyncAgent: true, executionMode: "foreground" });
  await audio("transcript", { utterance: "u", text: "打开日历。" });
  await audio("transcript", { utterance: "u", text: "打开日历。" });
  cmd("stop");
  bridge.host({ type: "status", id: "2", busy: false, outcome: "stopped" });
  const limit = { type: "failure", limitReached: true, error: "录音已达一分钟，请核对转写后再发送。" };
  await audio("failure", { ...limit, utterance: "u", draft: "旧句" });
  assert.ok(!view.some(m => m.draft === "旧句"));
  assert.ok(!view.some(m => m.error === limit.error));
  cmd("mic");
  await bridge.native({ ...limit, capture: native.at(-1).capture, draft: "新句" });
  assert.equal(view.findLast(m => m.type === "voice").draft, "新句");
});

test("a recording limit or interruption after voice reselection never confirms the previous speaker", async () => {
  for (const fields of [
    { type: "drained", limitReached: true },
    { type: "failure", limitReached: true, error: "有多人同时说话，请重说未听清的部分。" },
    { type: "failure", error: "本机听写中断，请检查麦克风和语音组件后重新开麦。" },
  ]) {
    const { audio, host, view } = setup();
    const send = fields => audio("transcript", { utterance: "u", text: "打开日历。", ...fields });
    await send();
    await send();
    await send({ text: "", resetHypothesis: true });
    await audio(fields.type, { utterance: "u", ...fields });
    assert.deepEqual(host.map(m => m.event), ["update", "failed"]);
    if (fields.error) assert.equal(view.findLast(m => m.type === "voice").error, fields.error);
  }
});

test("a later transcript of the same sentence replaces a recognition failure", async () => {
  const { bridge, host, view, native, cmd, audio } = setup();
  await audio("transcript", { text: "打开日历", final: true, utterance: "1" });
  cmd("mic");
  cmd("mic");
  const capture = native.at(-1).capture;
  const send = (type, fields = {}) => bridge.native({ type, capture, utterance: "1", ...fields });
  await send("ready");
  await send("activity");
  await send("skipped", { error: "没有听清，请再说一次。" });
  assert.equal(host.at(-1).event, "failed");
  assert.equal(view.findLast(m => m.type === "voice").error, "听写未完成，已执行的操作可能生效。");
  await send("transcript", { text: "改到明天", final: true });
  assert.deepEqual(
    host.filter(m => m.type === "speech" && m.capture === capture).map(m => [m.event, m.seq, m.text]),
    [
      ["failed", 1, undefined],
      ["final", 2, "改到明天"],
    ],
  );
  await send("activity");
  await send("transcript", { text: "下一步", utterance: "2", final: true });
  assert.equal(host.at(-1).utterance, "2");
  assert.equal(host.at(-1).text, "下一步");
});

test("desktop keyboard stop discards the final of the in-flight clause but keeps listening", async () => {
  const host = [], native = [];
  const bridge = new Bridge({
    host: m => host.push(m), native: m => native.push(m), view() {}, releaseFocus() {},
    foreground: async () => ({}),
  }, false);
  bridge.host({type:"status", asyncAgent:true, configured:true});
  bridge.command({action:"mic"});
  const capture = native.at(-1).capture;
  const speak = (utterance, text, final = false) =>
    bridge.native({type:"transcript", capture, utterance, text, final});
  await speak("1", "打开日历，");
  await speak("1", "打开日历，");
  bridge.host({type:"status", id:"1", busy:false, outcome:"stopped"});
  await speak("1", "打开日历，新建日程。", true);
  await speak("2", "打开网页。", true);
  assert.deepEqual(host.filter(m => m.type === "speech").map(m => m.text), ["打开日历，", "打开网页。"]);
});

test("a provisional change holds the previous version and final takes precedence", async () => {
  const { host, audio } = setup();
  await audio("transcript", { text: "打开日历", final: false });
  await audio("transcript", { text: "打开日历，", final: false });
  await audio("transcript", { text: "打开日记，", final: false });
  assert.equal(host[1].event, "hold");
  assert.equal(host[1].text, undefined);
  await audio("transcript", { text: "打开日记，写标题", final: true });
  assert.equal(host[2].event, "final");
  assert.equal(host[2].version, 2);
  assert.equal(host[2].text, "打开日记，写标题");
});

test("stop discards the remainder of a partially sent phrase, skip resets the prefix", async () => {
  const { host, audio, cmd } = setup();
  await audio("transcript", { text: "打开日历", final: false });
  await audio("transcript", { text: "打开日历，", final: false });
  cmd("stop");
  await audio("transcript", { text: "打开日历，新建日程", final: true });
  assert.deepEqual(
    host.map((m) => m.type),
    ["speech", "stop"],
  );
  await audio("transcript", { text: "继续", final: false });
  await audio("transcript", { text: "继续？", final: false });
  await audio("skipped", { error: "识别失败" });
  await audio("transcript", { text: "继续？", final: true });
  assert.deepEqual(
    host.slice(2).map((m) => [m.event, m.text]),
    [
      ["update", "继续？"],
      ["final", "继续？"],
      ["final", "继续？"],
    ],
  );
});

test("close capture keeps ordered tail and an overlapping new mic holds dispatch", async () => {
  const { bridge, cmd, host, view, native, audio } = setup();
  await audio("transcript", { text: "发给小黄", utterance: "u", final: false });
  await audio("transcript", { text: "发给小黄，", utterance: "u", final: false });
  cmd("mic");
  assert.equal(native.at(-1).action, "drain");
  assert.equal(view.findLast((m) => m.type === "voice").active, false);
  cmd("mic");
  const capture = native.at(-1).capture;
  assert.equal(host.at(-1).type, "speech_gate");
  assert.equal(host.at(-1).waiting, true);
  await bridge.native({ type: "ready", capture });
  await bridge.native({ type: "activity", capture });
  await audio("transcript", { text: "发给小黄。", utterance: "u", final: true });
  await audio("drained");
  assert.equal(host.at(-1).event, "final");
  assert.equal(view.findLast((m) => m.type === "voice").active, true);
  await bridge.native({ type: "transcript", text: "别发了", utterance: "v", final: true, capture });
  assert.equal(host.at(-1).id, "1");
  assert.equal(host.at(-1).text, "别发了");
  assert.equal(host.at(-1).capture, capture);
  assert.equal(host.filter((m) => m.start).length, 1);
});

test("a drained capture can start the first task from its final but Esc cancels pending speech", async () => {
  for (const cancel of [false, true]) {
    const { cmd, audio, host, view } = setup();
    await audio("transcript", { text: "打开", final: false });
    cmd("mic");
    if (cancel) cmd("interrupt");
    await audio("transcript", { text: "打开日历", final: true });
    await audio("drained");
    assert.equal(host.length, cancel ? 0 : 1);
    if (!cancel) assert.equal(host[0].text, "打开日历");
    assert.equal(view.findLast((m) => m.type === "voice").active, false);
  }
});

test("silent reopen waits for audio readiness, then releases just the new capture", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { bridge, cmd, host, native, audio } = setup();
  await audio("transcript", { text: "继续", final: false });
  await audio("transcript", { text: "继续，", final: false });
  cmd("mic");
  cmd("mic");
  const capture = native.at(-1).capture;
  t.mock.timers.tick(500);
  assert.equal(host.at(-1).waiting, true);
  await bridge.native({ type: "ready", capture });
  t.mock.timers.tick(299);
  assert.equal(host.at(-1).waiting, true);
  t.mock.timers.tick(1);
  assert.equal(host.at(-1).waiting, false);
  assert.equal(host.at(-1).capture, capture);
});

test("first task can start from a closing capture after the next microphone is ready", async () => {
  const { bridge, cmd, host, native, audio } = setup();
  cmd("mic");
  cmd("mic");
  const capture = native.at(-1).capture;
  await bridge.native({ type: "ready", capture });
  await bridge.native({ type: "activity", capture });
  await audio("transcript", { text: "发消息", final: true });
  assert.deepEqual(host[0].guards, [capture]);
  await bridge.native({ type: "skipped", capture, error: "转写失败" });
  assert.equal(host.at(-1).event, "failed");
});

test("reopening during a pending decision holds dispatch even after native drain", async () => {
  const { cmd, host, audio } = setup();
  await audio("transcript", { text: "发送", final: true, utterance: "u" });
  cmd("mic");
  await audio("drained");
  cmd("mic");
  assert.equal(host.at(-1).waiting, true);
});

test("a duplicate terminal callback cannot reopen a finished task", async () => {
  const { bridge, host, audio } = setup();
  const final = { text: "打开日历", final: true, utterance: "u" };
  await audio("transcript", final);
  bridge.host({ type: "status", id: "1", busy: false });
  await audio("transcript", final);
  assert.equal(host.length, 1);
});

test("a new mic after a completed drain starts a distinct task", async () => {
  const { bridge, host, native, cmd, audio } = setup();
  await audio("transcript", { text: "查天气", final: true });
  bridge.host({ type: "status", id: "1", busy: false });
  cmd("mic");
  await audio("drained");
  cmd("mic");
  await bridge.native({ type: "transcript", capture: native.at(-1).capture, final: true, text: "打开日历" });
  assert.equal(host.at(-1).id, "2");
});

test("text submitted during drain runs once after the spoken task settles", async () => {
  const { bridge, host, cmd, audio } = setup();
  await audio("transcript", { text: "打开日历", final: false });
  cmd("mic");
  cmd("submit", "下一步");
  await audio("transcript", { text: "打开日历", final: true });
  await audio("drained");
  assert.deepEqual(
    host.map((m) => m.text),
    ["打开日历"],
  );
  bridge.host({ type: "status", id: "1", busy: false });
  assert.deepEqual(
    host.map((m) => m.text),
    ["打开日历", "下一步"],
  );
});

test("an oversized supplemental final releases a pending correction as failed", async () => {
  const { audio, host } = setup();
  await audio("transcript", { text: "查小王", final: false });
  await audio("transcript", { text: "查小王，", final: false });
  await audio("transcript", { text: "查小黄，", final: false });
  await audio("transcript", { text: "查小黄，" + "字".repeat(24000), final: true });
  assert.deepEqual(
    host.map((m) => m.event),
    ["update", "hold", "failed"],
  );
  assert.ok(host.every((m) => Buffer.byteLength(JSON.stringify(m)) < 65536));
});

test("developer receives pre-submit drafts, pauses, decision and final on one clock only in dev", async () => {
  for (const dev of [false, true]) {
    const host = [],
      view = [],
      native = [];
    const bridge = new Bridge(
      { host: (m) => host.push(m), view: (m) => view.push(m), native: (m) => native.push(m), releaseFocus() {} },
      dev,
    );
    bridge.command({ action: "mic" });
    const send = (type, fields = {}) => bridge.native({ type, capture: native[0].capture, utterance: "u", ...fields });
    await send("activity");
    await send("transcript", { text: "打开" });
    await send("transcript", { text: "打开日历" });
    await send("pause", { quietMs: 200 });
    await send("transcript", { text: "打开日历" });
    await send("pause", { quietMs: 400 });
    await send("transcript", { text: "打开日历。", final: true });
    assert.deepEqual(
      host.filter((m) => m.type !== "mic_open").map((m) => [m.event, m.version]),
      [
        ["update", 1],
        ["final", 1],
      ],
    );
    const traces = view.filter((m) => m.type === "dictation");
    if (!dev) {
      assert.equal(traces.length, 0);
      assert.ok(view.every(m => m.type !== "voice" || !m.text));
      continue;
    }
    assert.ok(view.some(m => m.type === "voice" && m.text === "打开日历"));
    assert.ok(traces.every((m) => m.id === "1"));
    const points = traces.flatMap((m) => m.points);
    assert.deepEqual(
      points.map((p) => p.kind),
      ["activity", "partial", "partial", "pause", "partial", "update", "pause", "final"],
    );
    assert.equal(points[1].text, "打开");
    assert.equal(points[3].quietMs, 200);
    assert.equal(points[5].reason, "短停顿");
    assert.ok(points[0].atMs <= 0 && points.at(-1).atMs >= 0);
    assert.ok(!JSON.stringify(host).includes("points"));
  }
});

test("late transcript during silence uses the audio boundary, speech resumption clears it", async () => {
  const { host, audio } = setup();
  await audio("activity");
  await audio("pause", { quietMs: 200, utterance: "u" });
  await audio("transcript", { text: "打开通讯录", utterance: "u" });
  assert.equal(host.length, 0);
  await audio("transcript", { text: "打开通讯录", utterance: "u" });
  assert.equal(host[0].text, "打开通讯录");
  await audio("pause", { quietMs: 0, utterance: "u" });
  await audio("transcript", { text: "打开通讯录然后查找小张", utterance: "u" });
  assert.equal(host.length, 1);
  await audio("transcript", { text: "打开通讯录然后查找小张", utterance: "u", final: true });
  assert.deepEqual(
    host.map((m) => m.event),
    ["update", "final"],
  );
});

test("a pause waits for the matching decoded prefix, including progress after duplicate suppression", async () => {
  const { host, audio } = setup();
  const send = (type, endSample, fields) => audio(type, { utterance: "u", endSample, ...fields });
  await send("transcript", 10240, { text: "取消" });
  await send("transcript", 15360, { text: "取消" });
  await send("pause", 19200, { quietMs: 200 });
  await send("progress", 18400);
  assert.deepEqual(host, []);
  await send("progress", 19200);
  await send("progress", 20800);
  assert.deepEqual(host.map(m => [m.event, m.text]), [["update", "取消"]]);
  assert.ok(!("endSample" in host[0]) && !("progress" in host[0]));
});

test("the desktop agent submits a stable pause once and replaces it with the final", async () => {
  const host = [], native = [], view = [];
  const bridge = new Bridge({
    host: m => host.push(m), native: m => native.push(m), view: m => view.push(m), releaseFocus() {},
    foreground: async () => ({}),
  }, true);
  bridge.host({ type: "status", asyncAgent: true, configured: true });
  bridge.command({ action: "mic" });
  const capture = native.at(-1).capture;
  const send = (type, endSample, fields) => bridge.native({ type, capture, utterance: "u", endSample, ...fields });
  await send("transcript", 10240, { text: "取消" });
  await send("transcript", 15360, { text: "取消" });
  await send("pause", 19200, { quietMs: 200 });
  await send("progress", 19200);
  await send("pause", 20800, { quietMs: 0 });
  assert.equal(view.at(-1).text, "");
  assert.deepEqual(host.filter(m => m.type === "speech").map(m => [m.event, m.text]), [["update", "取消"]]);
  await send("transcript", 25600, { text: "取消预约", final: true });
  assert.deepEqual(host.filter(m => m.type === "speech").map(m => [m.event, m.version, m.text]),
    [["update", 1, "取消"], ["final", 2, "取消预约"]]);
});

test("desktop foreground and background keep rewrites, holds and confirmation on the same turn", async () => {
  for (const executionMode of ["foreground", "background"]) {
    for (const windows of [true, false]) {
      const host = [], native = [];
      const bridge = new Bridge({
        host: m => host.push(m), view() {}, native: m => native.push(m), releaseFocus() {},
        foreground: async () => ({}),
      }, false, false, windows);
      bridge.host({ type: "status", asyncAgent: true, executionMode, configured: true });
      bridge.command({ action: "mic" });
      const capture = native.at(-1).capture;
      const speak = (text, final = false) =>
        bridge.native({type: "transcript", capture, utterance: "u", text, final});
      await bridge.native({type: "ready", capture});
      await bridge.native({type: "quiet_draft", capture, text: "草稿"});
      await speak("找小王，");
      assert.ok(!host.some(m => m.type === "speech"));
      await speak("找小王，");
      assert.equal(host.at(-1).start, true);
      await speak("找小李，");
      await speak("找小王，");
      await speak("找小李，");
      await speak("找小李，");
      await speak("找小李。", true);
      const frames = host.filter(m => m.type === "speech");
      assert.deepEqual(frames.map(m => [m.event, m.version]), [
        ["update", 1], ["hold", 1], ["resume", 1], ["hold", 1], ["update", 2], ["final", 2],
      ]);
      assert.ok(frames.every((m, i) => m.id === "1" && m.utterance === "u" && m.seq === i + 1));
    }
  }
});

test("a delayed pause and progress cannot count as two recognition results", async () => {
  const { host, audio } = setup();
  const send = (type, endSample, fields) => audio(type, { utterance: "u", endSample, ...fields });
  await send("pause", 19200, { quietMs: 200 });
  await send("transcript", 10240, { text: "取消" });
  await send("progress", 16000);
  await send("transcript", 17600, { text: "取消" });
  assert.deepEqual(host, []);
  await send("transcript", 19200, { text: "返回" });
  await send("progress", 20800);
  assert.deepEqual(host, []);
  await send("transcript", 22400, { text: "返回" });
  assert.deepEqual(host.map(m => m.text), ["返回"]);
});

test("resuming and skipping retire pending pauses, but draining keeps the last pause", async () => {
  const { host, audio, cmd } = setup();
  const send = (type, endSample, fields) => audio(type, { utterance: "u", endSample, ...fields });
  await send("transcript", 10240, { text: "取消" });
  await send("transcript", 15360, { text: "取消" });
  await send("pause", 19200, { quietMs: 200 });
  await send("pause", 20800, { quietMs: 0 });
  await send("pause", 19200, { quietMs: 200 });
  await send("progress", 19200);
  assert.deepEqual(host, []);
  await send("pause", 25600, { quietMs: 200 });
  await send("skipped", 25600, { error: "请重说本句。" });
  await send("progress", 25600);
  assert.deepEqual(host, []);
  await audio("transcript", { utterance: "next", endSample: 10240, text: "取消" });
  await audio("transcript", { utterance: "next", endSample: 15360, text: "取消" });
  await audio("pause", { utterance: "next", endSample: 19200, quietMs: 200 });
  assert.deepEqual(host, []);
  cmd("mic");
  await audio("progress", { utterance: "next", endSample: 19200 });
  await audio("transcript", { utterance: "next", endSample: 20000, text: "取消", final: true });
  await audio("drained");
  assert.deepEqual(host.map(m => [m.utterance, m.event, m.version]), [["next", "update", 1], ["next", "final", 1]]);
});

test("stale progress cannot restart a cancelled phrase or clear an explanation for a skipped phrase", async () => {
  const { host, audio, view, cmd } = setup();
  const send = (type, endSample, fields) => audio(type, { utterance: "u", endSample, ...fields });
  await send("transcript", 10240, { text: "打开日历" });
  await send("transcript", 15360, { text: "打开日历，" });
  await send("skipped", 19200, { selectionFailed: true, error: "有多人同时说话，请重说未听清的部分。" });
  assert.match(view.at(-1).error, /多人同时说话/);
  const seen = view.length;
  await send("progress", 19200);
  assert.equal(view.length, seen);
  await audio("transcript", { utterance: "next", endSample: 10240, text: "取消" });
  await audio("transcript", { utterance: "next", endSample: 15360, text: "取消" });
  await audio("pause", { utterance: "next", endSample: 19200, quietMs: 200 });
  cmd("stop");
  await audio("progress", { utterance: "next", endSample: 19200 });
  await audio("transcript", { utterance: "next", endSample: 19200, final: true, text: "取消" });
  assert.deepEqual(host.map(m => m.event ?? m.type), ["update", "final", "stop"]);
  assert.equal(host[1].text, "打开日历，");
  assert.equal(host[1].version, host[0].version);
  assert.ok(!("selectionFailed" in host[1]));
});

test("a speaker change closes only the old utterance on the same capture", async () => {
  const { host, audio } = setup();
  // Swift converts turnEnd to a final at the speaker boundary, which can precede the latest preview.
  await audio("transcript", { utterance: "a", text: "取消把文件", endSample: 21120 });
  const first = { utterance: "a", text: "取消。", final: true, endSample: 16000 };
  await audio("transcript", first);
  await audio("transcript", { utterance: "b", text: "把文件保存", endSample: 31360 });
  await audio("transcript", first);
  await audio("progress", { utterance: "b", endSample: 36480 });
  await audio("transcript", { utterance: "b", text: "把文件保存到桌面。", final: true, endSample: 60800 });
  assert.deepEqual(host.map(m => [m.utterance, m.seq, m.event, m.text]), [
    ["a", 1, "final", "取消。"],
    ["b", 1, "final", "把文件保存到桌面。"],
  ]);
});

test("switching tracks resets the draft without losing a submitted prefix or correction", async () => {
  const { host, audio } = setup();
  const send = (text, endSample, fields) => audio("transcript", { utterance: "u", text, endSample, ...fields });
  await send("打开日历", 10240);
  await send("打开日历，", 15360, { resetHypothesis: true });
  assert.deepEqual(host, []);
  await send("打开日历，", 20480);
  await send("打开日记，", 25600, { resetHypothesis: true });
  await audio("progress", { utterance: "u", endSample: 30720 });
  await send("打开日历，", 35840);
  await send("打开日历。", 40960, { final: true });
  assert.deepEqual(host.map(m => [m.event, m.version]), [["update", 1], ["hold", 1], ["resume", 1], ["final", 1]]);
  assert.ok(host.every(m => !("resetHypothesis" in m)));
});

test("a pause of the wrong utterance or a cancelled phrase cannot restart a task", async () => {
  const { host, audio, cmd } = setup();
  await audio("transcript", { text: "打开日历", utterance: "new" });
  await audio("pause", { quietMs: 400, utterance: "old" });
  assert.equal(host.length, 0);
  await audio("pause", { quietMs: 200, utterance: "new" });
  await audio("transcript", { text: "打开日历", utterance: "new" });
  cmd("stop");
  await audio("transcript", { text: "打开日历然后查看周末", utterance: "new" });
  await audio("pause", { quietMs: 400, utterance: "new" });
  await audio("transcript", { text: "打开日历然后查看周末", utterance: "new", final: true });
  assert.deepEqual(
    host.map((m) => m.type),
    ["speech", "stop"],
  );
});

test("only ordinary mic openings notify the host, including the first capture", () => {
  const { opens, cmd, native } = setup();
  assert.deepEqual(opens.map((m) => m.capture), [native.at(-1).capture]);
  cmd("mic");
  assert.equal(opens.length, 1);
  cmd("mic");
  assert.equal(opens.length, 2);
  assert.equal(opens.at(-1).capture, native.at(-1).capture);
  assert.equal(setup(true).opens.length, 0);
});

test("Windows warms once and submits stable clauses, corrections and the matching final", async () => {
  const host = [], native = [];
  const bridge = new Bridge({
    host: m => host.push(m), native: m => native.push(m), view() {}, releaseFocus() {},
  }, false, false, true);
  bridge.command({ action: "mic" });
  const capture = native.at(-1).capture;
  const send = (type, fields = {}) => bridge.native({ type, capture, utterance: "1", ...fields });
  await send("ready");
  await send("transcript", { text: "打开日历" });
  await send("pause", { quietMs: 200 });
  assert.deepEqual(host.map(m => m.type), ["mic_open"]);
  await send("transcript", { text: "打开日历" });
  await send("pause", { quietMs: 0 });
  await send("transcript", { text: "打开提醒" });
  await send("transcript", { text: "打开提醒" });
  await send("transcript", { text: "打开提醒", final: true });
  assert.deepEqual(host.map(m => m.event ?? m.type), ["mic_open", "update", "hold", "update", "final"]);
  assert.ok(host.every(m => m.capture === capture));
  assert.deepEqual(host.slice(1).map(m => m.version), [1, 1, 2, 2]);
  assert.equal(host[1].start, true);
  assert.equal(host[3].text, "打开提醒");
  assert.equal(host[4].id, host[1].id);
});

test("Windows keeps the old final through a rapid reopen and ignores it after drain", async () => {
  const host = [], native = [], view = [];
  const bridge = new Bridge({
    host: m => host.push(m), native: m => native.push(m), view: m => view.push(m), releaseFocus() {},
  }, false, false, true);
  bridge.command({ action: "mic" });
  const first = native.at(-1).capture;
  await bridge.native({ type: "ready", capture: first });
  bridge.command({ action: "mic" });
  assert.equal(native.at(-1).action, "drain");
  bridge.command({ action: "mic" });
  const second = native.at(-1).capture;
  const final = { type: "transcript", capture: first, utterance: "1", text: "第一句", final: true };
  await bridge.native(final);
  await bridge.native({ type: "drained", capture: first });
  await bridge.native({ ...final, utterance: "2", text: "迟到" });
  await bridge.native({ type: "ready", capture: second });
  await bridge.native({ ...final, capture: second, text: "第二句" });
  const spoken = host.filter(m => m.type === "speech");
  assert.deepEqual(spoken.map(m => m.text), ["第一句", "第二句"]);
  const captions = view.filter(m => m.type === "started" || m.type === "resumed");
  assert.deepEqual(captions.map(m => [m.capture, m.utterance]), [[first, "1"], [second, "1"]]);
  assert.deepEqual(spoken[0].guards, [second]);
  assert.equal(spoken[1].id, spoken[0].id);
});

test("Windows switches workers and preserves realtime frame order during foreground lookup", async (t) => {
  const { EventEmitter } = require("node:events");
  const { PassThrough } = require("node:stream");
  const workers = [];
  t.mock.method(require("node:child_process"), "spawn", (_python, args) => {
    const proc = Object.assign(new EventEmitter(), {
      stdin: new PassThrough(), stdout: new PassThrough(), kill() {}, args,
    });
    workers.push(proc);
    return proc;
  });
  const events = [];
  let release;
  const pending = new Promise(resolve => { release = resolve; });
  const { windowsVoicePort } = require("../dist/native.js");
  const port = windowsVoicePort("python", async frame => {
    if (frame.type === "start") await pending;
    events.push(frame.type);
  });
  port.send({ action: "warm" });
  port.send({ action: "unload" });
  port.send({ action: "listen", capture: "rt", realtime: true });
  for (const type of ["ready", "start", "pcm", "finish"]) {
    workers[1].stdout.write(JSON.stringify({ type, capture: "rt" }) + "\n");
  }
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(events, ["ready"]);
  release();
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(events, ["ready", "start", "pcm", "finish"]);
  port.send({ action: "mute", capture: "rt" });
  port.send({ action: "warm" });
  port.send({ action: "listen", capture: "normal", realtime: false });
  const ordinary = "computer_use_agent.cli.windows_voice";
  assert.deepEqual(workers.map(proc => proc.args.at(-1)), [ordinary, "computer_use_agent.voice.native", ordinary]);
  for (const worker of workers) assert.deepEqual(worker.args.slice(0, 6), ["-I", "-B", "-u", "-X", "utf8", "-m"]);
  port.close();
  for (const worker of workers) worker.emit("exit");
});

test("both panels deliver dictation to the agent and show the submitted task on the window", async () => {
  for (const windows of [false, true]) {
    for (const dev of [false, true]) {
      const host = [], view = [], native = [];
      const bridge = new Bridge({
        host: m => host.push(m), view: m => view.push(m), native: m => native.push(m), releaseFocus() {},
      }, dev, false, windows);
      bridge.command({ action: "mic" });
      const capture = native.at(-1).capture;
      await bridge.native({ type: "ready", capture });
      const hear = (text, final = false) =>
        bridge.native({ type: "transcript", capture, utterance: "u", text, final });
      await hear("私有草稿");
      await hear("打开日记。");
      await hear("打开日记。");
      await hear("打开日历。");
      await hear("打开日历。");
      await hear("打开日历，查看明天。", true);
      const spoken = host.filter(m => m.type === "speech");
      assert.deepEqual(spoken.map(m => m.event), ["update", "hold", "update", "final"]);
      assert.equal(spoken.at(-1).text, "打开日历，查看明天。");
      assert.ok(view.some(m => m.type === "voice" && m.speaking));
      const started = view.find(m => m.type === "started" && m.kind === "voice");
      assert.equal(started.text, "打开日记。");
      const captions = view.filter(m => (m.type === "started" || m.type === "resumed") && m.text);
      assert.deepEqual(captions.map(m => m.text), spoken.filter(m => m.text).map(m => m.text));
      assert.equal(JSON.stringify(view).includes("私有草稿"), dev);
      for (const words of ["打开日记", "打开日历", "查看明天"]) {
        assert.equal(JSON.stringify(view).includes(words), true, words);
      }
    }
  }
});

test("recording requires an explicit new desktop conversation, never a renderer-supplied path", () => {
  const host = [];
  const bridge = new Bridge({host: msg => host.push(msg), native() {}, view() {}, releaseFocus() {}}, false);
  bridge.host({type: "status", asyncAgent: true, configured: true});
  bridge.command({action: "new_session", request: "on", diagnostics: true, logDir: "/ignored"});
  assert.equal(host.at(-1).diagnostics, true);
  assert.equal(host.at(-1).logDir, undefined);
  bridge.host({type:"session", request:"on", success:true, generation:"a", diagnostics:true});
  bridge.command({action:"export_diagnostics", file:"/ignored"});
  assert.deepEqual(host.at(-1), {action:"export_diagnostics", generation:"a"});
  bridge.command({action:"new_session", request:"off"});
  assert.ok(!host.at(-1).diagnostics);
  const mic = setup();
  mic.bridge.host({type:"status", asyncAgent:true, configured:true});
  mic.bridge.command({action:"new_session", request:"busy", diagnostics:true});
  assert.ok(!mic.host.some(m => m.diagnostics));
});

test("the managed desktop assistant keeps diagnostics available after model setup", () => {
  const host = [];
  const bridge = new Bridge({
    host: m => host.push(m), view() {}, native() {}, releaseFocus() {},
  }, false);
  bridge.host({ type: "status", asyncAgent: true, manageModels: true, configured: false });
  bridge.command({ action: "save_model", request: "save", modelId: "", apiKey: "new" });
  assert.deepEqual(host.map(msg => msg.action), ["save_model"]);
  bridge.host({ type: "mode", request: "save", success: true, asyncAgent: true, manageModels: true, generation: "a" });
  bridge.command({ action: "new_session", request: "record", diagnostics: true });
  assert.equal(host.at(-1).diagnostics, true);
});

test("custom model connection settings travel only to the desktop host", () => {
  const host = [], view = [];
  const bridge = new Bridge({
    host: m => host.push(m), view: m => view.push(m), native() {}, releaseFocus() {},
  }, false);
  bridge.host({ type: "status", asyncAgent: true, manageModels: true, configured: false });
  const custom = { action: "save_model", modelId: "", apiKey: "custom-key", request: "apply",
    baseUrl: "https://example.org/v1", model: "lab/vlm", protocol: "chat_completions" };
  bridge.command({ ...custom, unrelated: true });
  assert.deepEqual(host, [{ ...custom, generation: undefined }]);
  assert.doesNotMatch(JSON.stringify(view), /custom-key|example\.org/);
});

test("the desktop agent keeps the API key out of commands, UI events and native capture", async () => {
  const host = [], view = [], native = [];
  const bridge = new Bridge({
    host: m => host.push(m), view: m => view.push(m), native: m => native.push(m), releaseFocus() {},
  }, false);
  bridge.host({ type: "status", asyncAgent: true, manageModels: true, configured: false });
  bridge.command({ action: "save_model", modelId: "bailian", apiKey: "bad key", request: "invalid" });
  assert.equal(host.pop().request, "invalid");
  bridge.host({ type: "mode", request: "invalid", success: false });
  const setup = { action: "save_model", modelId: "bailian", apiKey: "only-host", request: "init" };
  bridge.command(setup);
  assert.deepEqual(host, [{ ...setup, generation: undefined }]);
  bridge.host({ type: "mode", asyncAgent: true, request: "init", success: true, generation: "new", mode: "normal" });
  bridge.command({ action: "mic" });
  const capture = native.at(-1).capture;
  const speech = (text, final) => bridge.native({ type: "transcript", capture, utterance: "1", text, final });
  await speech("输入旧文字。", false);
  await speech("输入旧文字。", false);
  await bridge.native({ type: "pause", capture, quietMs: 380 });
  assert.equal(host.at(-1).event, "update");
  assert.equal(host.at(-1).start, true);
  await speech("输入新文字。", true);
  await speech("输入新文字。", true);
  assert.deepEqual(host.filter(f => f.type === "speech").map(f => f.text), ["输入旧文字。", "输入新文字。"]);
  assert.equal(host.at(-1).event, "final");
  assert.equal(host.at(-1).generation, "new");
  bridge.command({ action: "submit", text: "继续" });
  assert.equal(host.at(-1).type, "text");
  assert.doesNotMatch(JSON.stringify([host.slice(1), view, native]), /only-host/);
});

test("live dictation previews unstable drafts and drains final phrases once", async () => {
  for (const windows of [false, true]) {
    const host = [], view = [], native = [];
    const bridge = new Bridge({
      host: m => host.push(m), view: m => view.push(m), native: m => native.push(m), releaseFocus() {},
    }, false, false, windows);
    bridge.host({ type: "status", asyncAgent: true, configured: true });
    bridge.command({ action: "mic" });
    const capture = native.at(-1).capture;
    await bridge.native({ type: "ready", capture });
    const speech = (utterance, text, final = false) =>
      bridge.native({ type: "transcript", capture, utterance, text, final });
    await speech("1", "查日记");
    assert.equal(view.at(-1).text, "查日记");
    assert.equal(host.filter(m => m.type === "speech").length, 0);
    await speech("1", "查日历", true);
    assert.equal(view.at(-1).text, "");
    await speech("2", "下周");
    assert.equal(view.at(-1).text, "下周");
    bridge.command({ action: "mic" });
    await speech("2", "下周二", true);
    await speech("2", "下周二", true);
    assert.deepEqual(view.filter(m => m.type === "started" || m.type === "resumed").map(m => [m.type, m.text]),
      [["started", "查日历"], ["resumed", "下周二"]]);
    assert.deepEqual(host.filter(m => m.type === "speech").map(m => [m.event, m.text]),
      [["final", "查日历"], ["final", "下周二"]]);
  }
});

test("desktop HUD becomes passive before submission and restores input after the final response", () => {
  const events = [];
  const bridge = new Bridge({
    host: m => events.push(m.type), view() {}, native() {}, releaseFocus() {},
    passive: flag => events.push(flag),
  }, false);
  bridge.host({ type: "status", asyncAgent: true, configured: true });
  bridge.command({ action: "submit", text: "inspect" });
  assert.deepEqual(events, [true, "text"]);
  bridge.host({ type: "status", busy: false, id: "999" });
  assert.deepEqual(events, [true, "text"]);
  bridge.host({ type: "status", busy: false, id: "1" });
  assert.deepEqual(events, [true, "text", false]);
});

test("execution switches keep the panel counter and background never takes the pointer", () => {
  const host = [], view = [], passive = [];
  let focusReleases = 0;
  const b = new Bridge({host: m => host.push(m), view: m => view.push(m), passive: a => passive.push(a),
    native() {}, releaseFocus() { focusReleases++; }}, false);
  b.host({type: "status", configured: true, asyncAgent: true});
  b.command({action: "model_capabilities", protocol:"auto", model:"sample", baseUrl:"http://localhost", apiKey:"hidden"});
  assert.equal(host.at(-1)?.action, "model_capabilities");
  assert.equal(host.at(-1).apiKey, undefined);
  b.command({action: "submit", text:"first"});
  b.command({action:"switch_execution", request:"busy", executionMode:"background"});
  assert.equal(view.at(-1).success, false);
  b.host({type:"status", id:"1", busy:false});
  b.command({action:"switch_execution", request:"ok", executionMode:"background"});
  assert.equal(host.at(-1).executionMode, "background");
  b.host({type:"execution", request:"ok", success:true, executionMode:"background"});
  b.command({action:"submit", text:"second"});
  assert.equal(view.at(-1).id,"2");
  assert.deepEqual(passive,[true,false]);
  assert.equal(focusReleases,1);
});

test("reasoning changes keep the host session and exclude unrelated fields", () => {
  const host = [], view = [];
  const bridge = new Bridge({host:m=>host.push(m),view:m=>view.push(m),native(){},releaseFocus(){}},false);
  bridge.host({type:"status", configured:true, asyncAgent:true});
  const toggle = {action:"set_reasoning", request:"1", stage:"fast", enabled:true};
  bridge.command({...toggle,apiKey:"hidden"});
  assert.equal(host.at(-1).stage,"fast");
  assert.equal(host.at(-1).apiKey,undefined);
  bridge.host({type:"reasoning",request:"1",success:true,reasoning:{high:true,fast:true}});
  assert.equal(view.at(-1).reasoning.fast,true);
  bridge.command({...toggle,request:"2",stage:"background"});
  assert.equal(view.at(-1).success,false);
  bridge.command({action:"submit",text:"work"});
  bridge.command({...toggle,request:"3"});
  assert.equal(view.at(-1).success,false);
  assert.equal(host.at(-1).text,"work");
});
