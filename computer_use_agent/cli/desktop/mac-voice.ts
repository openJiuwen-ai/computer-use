// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import type { Frame } from "./bridge";
import type { nativePort } from "./native";

// Swift owns microphone permission, the capture queue, pauses and the finalization timeout.
// Decode frames never pass through Bridge, the renderer or the Agent's stdout channel.
export function macVoicePort(
  python: string,
  receive: (frame: Frame) => Promise<void>,
  connect: (callback: typeof receive) => ReturnType<typeof nativePort>,
  env: NodeJS.ProcessEnv = process.env,
) {
  let worker: ReturnType<typeof start> | undefined;
  let timer: NodeJS.Timeout | undefined;
  let ready = false;
  let pending: Frame | undefined;
  let meter: { capture: string; child: ReturnType<typeof launch> } | undefined;
  const native = connect(async (frame) => {
    if (frame.type === "mic_audio" || frame.type === "mic_sample") {
      if (!meter || frame.capture !== meter.capture) return;
      if (frame.type === "mic_audio") {
        meter.child.stdin.write(JSON.stringify(frame) + "\n");
        return;
      }
      if (frame.error) stopMeter();
      return receive(frame);
    }
    if (frame.type === "decode") {
      if (ready) worker?.stdin.write(JSON.stringify(frame) + "\n");
      return;
    }
    if (frame.type === "unavailable") {
      stopMeter();
      unload();
    }
    await receive(frame);
  });

  function launch(...args: string[]) {
    return spawn(python, ["-I", "-B", "-u", "-X", "utf8", "-m", "computer_use_agent.cli.mac_voice", ...args], {
      env,
      stdio: ["pipe", "pipe", "ignore"],
    });
  }

  function stopMeter() {
    const current = meter;
    meter = undefined;
    current?.child.kill();
  }

  // Swift records and replays the sample. The meter needs neither a model nor a warmup handshake.
  function startMeter(capture: string) {
    const child = launch("--mic-test");
    meter = { capture, child };
    function fail(error: string) {
      if (meter?.child !== child) return;
      stopMeter();
      native.send({ action: "mute", capture, testMic: true });
      void receive({ type: "mic_sample", capture, error });
    }
    const failed = () => fail("本机语音组件不可用。");
    child.once("error", failed);
    child.once("close", failed);
    child.stdin.on("error", failed);
    const lines = createInterface({ input: child.stdout, crlfDelay: Infinity });
    lines.on("error", failed);
    lines.on("line", (line) => {
      if (meter?.child !== child) return;
      try {
        const frame = JSON.parse(line);
        if (frame.type !== "mic_sample" || frame.capture !== capture || "pcm" in frame) return failed();
        if (frame.error) return fail(frame.error);
        void receive(frame).catch(failed);
      } catch {
        failed();
      }
    });
  }

  function unload() {
    clearTimeout(timer);
    const child = worker;
    worker = undefined;
    pending = undefined;
    ready = false;
    child?.kill();
  }

  function start() {
    const child = launch();
    function fail(error: string) {
      if (worker !== child) return;
      const opening = pending;
      const running = ready;
      unload();
      if (opening) void receive({ type: "failure", capture: opening.capture, error });
      if (running) native.send({ action: "decoded", error });
      if (!running && !opening) void receive({ type: "voice_model", downloading: false, error });
    }
    const failed = () => fail("本机听写中断，请检查 live 依赖并重新开麦。");
    timer = setTimeout(() => fail("本机听写准备超时，请重新开麦。"), 30000);
    child.once("error", failed);
    child.once("close", failed);
    child.stdin.on("error", failed);
    const lines = createInterface({ input: child.stdout, crlfDelay: Infinity });
    lines.on("error", failed);
    lines.on("line", (line) => {
      if (worker !== child) return;
      try {
        const frame = JSON.parse(line);
        if (frame.type === "voice_model") {
          // Download can outlast normal local initialization. The installer bounds network reads.
          clearTimeout(timer);
          if (!frame.downloading) timer = setTimeout(failed, 30000);
          void receive(frame).catch(failed);
          return;
        }
        if (frame.error) return fail(frame.error);
        if (frame.ready) {
          clearTimeout(timer);
          ready = true;
          if (pending) native.send(pending);
          pending = undefined;
        } else if (ready) native.send({ action: "decoded", ...frame });
      } catch {
        failed();
      }
    });
    return child;
  }

  function send(frame: Frame) {
    if (frame.testMic) {
      if (frame.action === "listen" && typeof frame.capture === "string") {
        if (meter) return;
        startMeter(frame.capture);
      }
      if (!meter || meter.capture !== frame.capture) return;
      if (frame.action === "mute") stopMeter();
      return native.send(frame);
    }
    if (frame.action === "unload") return unload();
    if (frame.action === "warm" || (frame.action === "listen" && !frame.realtime)) {
      worker ??= start();
      if (frame.action === "warm") return;
      if (!ready) {
        pending = frame;
        void receive({ type: "preparing", capture: frame.capture });
        return;
      }
    }
    if (pending && pending.capture === frame.capture && (frame.action === "mute" || frame.action === "drain")) {
      pending = undefined;
      if (frame.action === "drain") void receive({ type: "drained", capture: frame.capture });
      return;
    }
    native.send(frame);
  }

  return {
    send,
    foreground: native.foreground,
    close() {
      stopMeter();
      unload();
      native.close();
    },
  };
}
