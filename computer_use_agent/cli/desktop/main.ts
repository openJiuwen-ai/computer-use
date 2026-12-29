// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import { app, BrowserWindow, clipboard, ipcMain, nativeTheme, screen } from "electron";
import { Socket } from "node:net";
import { join } from "node:path";
import { createInterface } from "node:readline";
import { Bridge, Frame } from "./bridge";
import { attachDropdown } from "./dropdown";
import { macVoicePort } from "./mac-voice";
import { nativePort, windowsVoicePort } from "./native";

const dev = process.argv.includes("--dev");
const mac = process.platform === "darwin";
const windows = process.platform === "win32";
const wayland = process.platform === "linux" && !!process.env.WAYLAND_DISPLAY;
app.setName("openJiuwen CUA");
app.commandLine.appendSwitch("disable-background-networking");
app.dock?.hide();

function launch() {
  const width = dev ? 424 : windows ? 380 : 300;
  const work = screen.getDisplayNearestPoint(screen.getCursorScreenPoint()).workArea;
  const opaque = nativeTheme.shouldUseHighContrastColors || nativeTheme.prefersReducedTransparency;
  // Native vibrancy fills the corners outside the release panel's CSS outline.
  // Keep those pixels transparent even when the panel itself must be solid.
  const material = opaque ? "solid" : mac && dev ? "glass" : "translucent";
  const transparent = windows || (mac && !dev) || !opaque;
  const win = new BrowserWindow({
    title: "openJiuwen CUA",
    width,
    height: dev ? 161 : 91,
    x: work.x + work.width - width - 26,
    y: work.y + 42,
    frame: false,
    show: false,
    transparent,
    hasShadow: !windows,
    alwaysOnTop: true,
    skipTaskbar: true,
    resizable: false,
    fullscreenable: false,
    backgroundColor: transparent ? "#00000000" : "#fafcff",
    ...(mac
      ? { type: "panel", vibrancy: material === "glass" ? "popover" : undefined, visualEffectState: "active" }
      : {}),
    webPreferences: {
      preload: join(__dirname, "preload.js"),
      sandbox: true,
      contextIsolation: true,
      nodeIntegration: false,
      backgroundThrottling: false,
      devTools: false,
      additionalArguments: ["--material=" + material, ...(dev ? ["--cua-dev"] : [])],
    },
  });
  if (!mac) win.removeMenu();
  win.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
  win.webContents.on("will-navigate", (event) => event.preventDefault());
  win.webContents.session.setPermissionRequestHandler((_web, _permission, callback) => callback(false));
  if (mac && !dev) attachDropdown(win, opaque);
  const queued: Frame[] = [];
  let listening = false;
  function view(frame: Frame) {
    if (!listening) queued.push(frame);
    else if (!win.isDestroyed()) win.webContents.send("event", frame);
  }
  const nativeIndex = process.argv.indexOf("--native");
  const realtime = process.argv.includes("--realtime");
  const receive = (frame: Frame) => bridge.native(frame);
  const helper = nativeIndex > 0 ? process.argv[nativeIndex + 1] : undefined;
  const voiceIndex = process.argv.indexOf("--voice-python");
  const native = helper && mac && voiceIndex > 0
    ? macVoicePort(process.argv[voiceIndex + 1], receive, (callback) => nativePort(helper, callback))
    : helper && windows ? windowsVoicePort(helper, receive) : undefined;
  const bridge: Bridge = new Bridge(
    {
      view,
      host: (frame) => process.stdout.write(JSON.stringify(frame) + "\n"),
      native: (frame) => native?.send(frame),
      releaseFocus() {
        if (win.isFocused()) {
          if (wayland) win.blur();
          else {
            win.hide();
            win.showInactive();
          }
        }
      },
      foreground: async () => (native ? native.foreground() : {}),
    },
    dev,
    realtime,
    windows,
  );
  if (!realtime) native?.send({ action: "warm" });
  // On Windows Electron can expose an already-ended process.stdin even while the inherited pipe is live.
  const hostInput = windows ? new Socket({ fd: 0, readable: true, writable: false }) : process.stdin;
  const input = createInterface({ input: hostInput, crlfDelay: Infinity });
  input.on("error", () => app.quit());
  input.on("line", (line) => {
    let message;
    try {
      message = JSON.parse(line);
    } catch {
      return;
    }
    if (message && typeof message.type === "string") bridge.host(message);
  });
  input.on("close", () => app.quit());
  process.stdout.on("error", () => app.quit());

  ipcMain.once("listening", () => {
    listening = true;
    for (const frame of queued.splice(0)) view(frame);
  });
  ipcMain.on("command", (_event, msg: Frame) => {
    if (msg.action === "mic" && !native) return;
    bridge.command(msg);
  });
  ipcMain.on("close-panel", () => win.close());
  ipcMain.on("copy-text", (_event, text) => {
    if (typeof text === "string") clipboard.writeText(text);
  });
  ipcMain.on("move-panel", (_event, x, y) => {
    if (!wayland && Number.isInteger(x) && Number.isInteger(y)) win.setPosition(x, y);
  });
  ipcMain.on("resize-panel", (_event, w, h) => {
    if (!Number.isInteger(w) || !Number.isInteger(h) || w <= 0 || h <= 0) return;
    const previous = win.getBounds();
    const area = screen.getDisplayMatching(previous).workArea;
    const width = Math.min(w, area.width),
      height = Math.min(h, area.height);
    const x = Math.max(area.x, Math.min(previous.x + previous.width - width, area.x + area.width - width));
    const y = Math.max(area.y, Math.min(previous.y, area.y + area.height - height));
    win.setBounds({ x, y, width, height });
  });
  win.once("ready-to-show", () => (wayland ? win.show() : win.showInactive()));
  let closing = false;
  win.once("close", () => {
    closing = true;
  });
  win.on("closed", () => {
    native?.close();
    input.close();
    app.quit();
  });
  win.webContents.on("render-process-gone", () => app.exit(1));
  void win.loadFile(join(__dirname, "../index.html")).catch(() => {
    // Host disconnect can cancel navigation after the renderer has sent its first request.
    if (!closing) app.exit(1);
  });
}
app
  .whenReady()
  .then(launch)
  .catch(() => app.exit(1));
