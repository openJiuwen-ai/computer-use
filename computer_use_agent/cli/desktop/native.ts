// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import { spawn } from "node:child_process";
import { randomUUID } from "node:crypto";
import { mkdtempSync, rmSync } from "node:fs";
import { createServer, Socket } from "node:net";
import { createInterface } from "node:readline";
import type { Frame } from "./bridge";

// macOS Launch Services must attribute Microphone to the signed helper, not the terminal.
export function nativePort(bundle: string, receive: (frame: Frame) => Promise<void>) {
  const folder = mkdtempSync("/tmp/jiuwen-cua-");
  const address = folder + "/native";
  const queued: Frame[] = [];
  let socket: Socket | undefined;
  let closed = false;
  let current: { request: string; finish: (frame: Frame) => void } | undefined;
  const server = createServer((connection) => {
    socket = connection;
    clearTimeout(timeout);
    server.close();
    connection.on("error", failed);
    connection.on("close", failed);
    for (const message of queued.splice(0)) send(message);
    const lines = createInterface({ input: connection, crlfDelay: Infinity });
    let sequence = Promise.resolve();
    lines.on("line", (line) => {
      const msg: Frame = JSON.parse(line);
      // Foreground lookup can be awaited by the very first voice frame.
      if (msg.type === "front") {
        if (current && msg.request === current.request) {
          const { type, request, ...target } = msg;
          current.finish(target);
        }
      } else sequence = sequence.then(() => receive(msg)).catch(failed);
    });
  });
  const timeout = setTimeout(failed, 10000);
  function close() {
    if (closed) return;
    closed = true;
    clearTimeout(timeout);
    current?.finish({ frontFailure: "window_list_unavailable" });
    socket?.destroy();
    if (server.listening) server.close();
    rmSync(folder, { recursive: true, force: true });
  }
  function failed() {
    if (!closed) {
      close();
      void receive({ type: "unavailable" });
    }
  }
  function send(frame: Frame) {
    if (closed) {
      if (frame.action === "listen") void receive({ type: "unavailable" });
    } else if (!socket) queued.push(frame);
    else socket.write(JSON.stringify(frame) + "\n");
  }
  server.on("error", failed);
  server.listen(address, () => {
    const child = spawn("/usr/bin/open", ["-n", "-W", "-g", bundle, "--args", address, String(process.pid)], {
      stdio: "ignore",
    });
    child.once("error", failed);
    child.once("exit", failed);
  });
  async function foreground(): Promise<Frame> {
    if (closed) return { frontFailure: "window_list_unavailable" };
    return new Promise((resolve) => {
      current?.finish({ frontFailure: "foreground_changed" });
      const request = randomUUID();
      const timer = setTimeout(() => finish({ frontFailure: "window_list_unavailable" }), 800);
      function finish(frame: Frame) {
        clearTimeout(timer);
        current = undefined;
        resolve(frame);
      }
      current = { request, finish };
      send({ action: "front", request });
    });
  }
  return { send, foreground, close };
}

// Windows uses a private Python process so native inference cannot stall the panel or the Agent.
export function windowsVoicePort(
  python: string,
  receive: (frame: Frame) => Promise<void>,
  dictationEnv: NodeJS.ProcessEnv = process.env,
) {
  const voice = windowsWorker(python, receive, dictationEnv);
  let testId: unknown;
  const test = windowsWorker(python, async frame => {
    if (frame.type === "mic_sample") return receive(frame);
    if (frame.type === "failure" || frame.type === "unavailable" || frame.type === "voice_model") {
      test.close();
      return receive({type: "mic_sample", capture: testId, error: frame.error || "本机语音组件不可用。"});
    }
  }, dictationEnv, true);
  return {
    foreground: voice.foreground,
    send(frame: Frame) {
      if (!frame.testMic) return voice.send(frame);
      if (frame.action === "listen") testId = frame.capture;
      if (frame.capture !== testId) return;
      if (frame.action === "mute") return test.close();
      test.send(frame);
    },
    close() { test.close(); voice.close(); },
  };
}

function windowsWorker(
  python: string,
  receive: (frame: Frame) => Promise<void>,
  dictationEnv: NodeJS.ProcessEnv,
  testOnly = false,
) {
  let realtime = false;
  function start(streamAudio: boolean) {
    realtime = streamAudio;
    const worker = realtime ? "computer_use_agent.voice.native" : "computer_use_agent.cli.windows_voice";
    const args = ["-I", "-B", "-u", "-X", "utf8", "-m", worker];
    if (testOnly) args.push("--mic-test");
    const proc = spawn(python, args, {
      env: realtime ? process.env : dictationEnv,
      windowsHide: true,
      stdio: ["pipe", "pipe", "ignore"],
    });
    const failed = () => {
      if (child !== proc) return;
      close();
      void receive({ type: "unavailable" });
    };
    proc.on("error", failed);
    proc.on("close", failed);
    proc.stdin.on("error", failed);
    const lines = createInterface({ input: proc.stdout, crlfDelay: Infinity });
    let sequence = Promise.resolve();
    lines.on("error", failed);
    lines.on("line", (line) => {
      if (child !== proc) return;
      try {
        const frame = JSON.parse(line);
        if (frame.type === "voice_model") {
          void receive(frame).catch(failed);
          return;
        }
        const capture = frame.capture;
        if (!captures.has(capture)) return;
        if (streamAudio) {
          // Resolve the foreground for "start" before forwarding buffered PCM.
          sequence = sequence.then(() => {
            if (child === proc && captures.has(capture)) return receive(frame);
          }).catch(failed);
          return;
        }
        if (frame.type === "failure" || frame.type === "drained") {
          forget(capture);
          // Re-enumerate devices after a disconnect, without closing a newer recording.
          if (frame.type === "failure" && !captures.size) close();
        } else if (frame.type === "ready" && !draining.has(capture)) {
          clearTimeout(captures.get(capture));
          captures.set(capture, undefined);
        }
        void receive(frame).catch(failed);
      } catch {
        failed();
      }
    });
    return proc;
  }
  let child: ReturnType<typeof start> | undefined;
  // Each old capture can still deliver a final while a new mic is opening.
  const captures = new Map<unknown, NodeJS.Timeout | undefined>();
  const draining = new Set<unknown>();
  function forget(capture: unknown) {
    clearTimeout(captures.get(capture));
    captures.delete(capture);
    draining.delete(capture);
  }
  function close() {
    for (const capture of captures.keys()) forget(capture);
    const proc = child;
    child = undefined;
    if (!proc) return;
    proc.stdin.end();
    const force = setTimeout(() => proc.kill(), 2500);
    force.unref();
    proc.once("exit", () => clearTimeout(force));
  }
  function send(frame: Frame) {
    if (frame.action === "unload") return close();
    if (frame.action === "warm" || frame.action === "listen") {
      const streamAudio = frame.realtime === true;
      if (child && realtime !== streamAudio) close();
      child ??= start(streamAudio);
    }
    if (!child || frame.action === "warm") return;
    const capture = frame.capture;
    if (realtime && frame.action === "listen") {
      captures.set(capture, undefined);
    } else if (frame.action === "listen" || frame.action === "drain") {
      const drain = frame.action === "drain";
      if (drain) draining.add(capture);
      clearTimeout(captures.get(capture));
      const timer = setTimeout(() => {
        forget(capture);
        if (!captures.size) close();
        else child?.stdin.write(JSON.stringify({ action: "mute", capture }) + "\n");
        const error = drain ? "未收到最终转写，请核对已执行的操作。" : "听写准备超时，请重新开麦。";
        void receive({ type: "failure", capture, error });
      }, drain ? 4000 : 30000);
      captures.set(capture, timer);
    } else if (frame.action === "mute") forget(capture);
    child.stdin.write(JSON.stringify(frame) + "\n");
  }
  return { send, foreground: async () => ({}), close };
}
