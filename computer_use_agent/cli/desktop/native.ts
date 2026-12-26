// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import { spawn } from "node:child_process";
import { randomUUID } from "node:crypto";
import { mkdtempSync, rmSync } from "node:fs";
import { createServer, Socket } from "node:net";
import { createInterface } from "node:readline";
import type { Frame } from "./bridge";

// macOS Launch Services must attribute Speech and Microphone to the signed helper, not the terminal.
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
export function windowsVoicePort(python: string, receive: (frame: Frame) => Promise<void>) {
  function start() {
    const proc = spawn(python, ["-I", "-u", "-X", "utf8", "-m", "computer_use_agent.cli.windows_voice"], {
      windowsHide: true,
      stdio: ["pipe", "pipe", "ignore"],
    });
    const failed = () => {
      if (child !== proc) return;
      close();
      void receive({ type: "unavailable" });
    };
    proc.on("error", failed);
    proc.on("exit", failed);
    proc.stdin.on("error", failed);
    const lines = createInterface({ input: proc.stdout, crlfDelay: Infinity });
    lines.on("error", failed);
    lines.on("line", (line) => {
      if (child !== proc) return;
      try {
        const frame = JSON.parse(line);
        if (!activeCapture || frame.capture !== activeCapture) return;
        // PortAudio enumerates devices on initialization. Restart after a disconnect to discover replacements.
        if (frame.type === "failure") close();
        if (frame.type === "ready") clearTimeout(timer);
        void receive(frame).catch(failed);
      } catch {
        failed();
      }
    });
    return proc;
  }
  let child: ReturnType<typeof start> | undefined;
  let timer: NodeJS.Timeout | undefined;
  let activeCapture: unknown;
  function close() {
    clearTimeout(timer);
    activeCapture = undefined;
    const proc = child;
    child = undefined;
    if (!proc) return;
    proc.stdin.end();
    const force = setTimeout(() => proc.kill(), 2500);
    force.unref();
    proc.once("exit", () => clearTimeout(force));
  }
  function send(frame: Frame) {
    if (frame.action === "permissions") return;
    if (frame.action === "unload") return close();
    if (frame.action === "warm" || frame.action === "listen") child ??= start();
    if (!child || frame.action === "warm") return;
    if (frame.action === "listen") {
      clearTimeout(timer);
      activeCapture = frame.capture;
      timer = setTimeout(() => {
        close();
        void receive({ type: "failure", capture: frame.capture, error: "听写准备超时，请重新开麦。" });
      }, 30000);
    } else if (frame.action === "mute") {
      clearTimeout(timer);
      activeCapture = undefined;
    }
    child.stdin.write(JSON.stringify(frame) + "\n");
  }
  return { send, foreground: async () => ({}), close };
}
