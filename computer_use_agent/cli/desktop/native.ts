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

// Windows has no signed macOS helper. The same Python process that launched the panel owns local dictation.
export function windowsVoicePort(python: string, receive: (frame: Frame) => Promise<void>) {
  const child = spawn(python, ["-m", "computer_use_agent.voice.native"], {
    stdio: ["pipe", "pipe", "ignore"],
    windowsHide: true,
    env: { ...process.env, PYTHONUTF8: "1", PYTHONIOENCODING: "utf-8" },
  });
  let closed = false;
  const lines = createInterface({ input: child.stdout!, crlfDelay: Infinity });
  let sequence = Promise.resolve();
  lines.on("line", (line) => {
    try {
      const msg: Frame = JSON.parse(line);
      sequence = sequence.then(() => receive(msg)).catch(failed);
    } catch {
      failed();
    }
  });
  child.once("error", failed);
  child.once("exit", failed);
  function close() {
    if (closed) return;
    closed = true;
    lines.close();
    child.stdin?.end();
    child.kill();
  }
  function failed() {
    if (!closed) {
      close();
      void receive({ type: "unavailable" });
    }
  }
  function send(frame: Frame) {
    if (closed || !child.stdin?.writable) {
      if (frame.action === "listen") void receive({ type: "unavailable" });
      return;
    }
    child.stdin.write(JSON.stringify(frame) + "\n");
  }
  async function foreground(): Promise<Frame> {
    return {};
  }
  return { send, foreground, close };
}
