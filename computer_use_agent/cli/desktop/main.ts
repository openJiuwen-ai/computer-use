// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import { app, BrowserWindow, clipboard, ipcMain, Menu, nativeImage, nativeTheme, screen, shell, Tray } from "electron";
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
const overlay = (mac || windows) && process.argv.includes("--async-panel");
const wayland = process.platform === "linux" && !!process.env.WAYLAND_DISPLAY;
app.setName("openJiuwen CUA");
app.commandLine.appendSwitch("disable-background-networking");
app.dock?.hide();

function launch() {
  const width = dev ? 424 : windows ? 380 : 300;
  const work = screen.getDisplayNearestPoint(screen.getCursorScreenPoint()).workArea;
  const opaque = nativeTheme.shouldUseHighContrastColors || nativeTheme.prefersReducedTransparency;
  // Native vibrancy fills the corners outside the panel's CSS outline.
  // Keep those pixels transparent even when the panel itself must be solid.
  const material = opaque ? "solid" : "translucent";
  const transparent = windows || mac || !opaque;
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
    ...(mac ? { type: "panel" } : {}),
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
  const contents = win.webContents;
  if (!mac) win.removeMenu();
  if (overlay) {
    const window = windows
      ? Number(win.getNativeWindowHandle().readBigUInt64LE())
      : Number(win.getMediaSourceId().split(":")[1]);
    process.stdout.write(JSON.stringify({ window }) + "\n");
  }
  let tray: Tray | undefined;
  let editing = false;
  function passive(active: boolean) {
    if (!overlay || win.isDestroyed()) return;
    if (active === !!tray && !editing) return;
    editing = false;
    win.setIgnoreMouseEvents(active);
    view({ type: "passive", active });
    if (windows) win.setContentProtection(active);
    if (!active) {
      tray?.destroy();
      tray = undefined;
      return;
    }
    if (tray) return;
    // A click-through HUD still needs an entry for supplements and Stop.
    const icon = nativeImage.createFromBitmap(Buffer.alloc(12 * 12 * 4, 255), { width: 12, height: 12 });
    if (mac) icon.setTemplateImage(true);
    tray = new Tray(icon);
    if (mac) tray.setTitle("停止");
    tray.setToolTip("openJiuwen CUA · 停止任务、补充指令或退出");
    tray.setContextMenu(Menu.buildFromTemplate([
      { label: "停止任务", click: () => bridge.command({ action: "interrupt" }) },
      { label: "补充指令…", click: () => {
        if (!tray) return;
        editing = true;
        win.setIgnoreMouseEvents(false);
        view({ type: "passive", active: false });
        win.show();
        win.focus();
      } },
      { type: "separator" },
      { label: "停止并退出", click: () => win.close() },
    ]));
  }
  contents.setWindowOpenHandler(() => ({ action: "deny" }));
  contents.on("will-navigate", (event) => event.preventDefault());
  contents.session.setPermissionRequestHandler((_web, _permission, callback) => callback(false));
  if (mac || windows) {
    attachDropdown(win, opaque, () => {
      if (editing) passive(true);
    });
  }
  const queued: Frame[] = [];
  let listening = false;
  function view(frame: Frame) {
    if (!listening) queued.push(frame);
    else if (!contents.isDestroyed()) contents.send("event", frame);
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
      passive,
      host: (frame) => process.stdout.write(JSON.stringify(frame) + "\n"),
      native: (frame) => native?.send(frame),
      releaseFocus() {
        if (editing) passive(true);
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
    // Only the Python host selects a local diagnostic file. Renderer commands never carry paths.
    if (message?.type === "diagnostics" && typeof message.file === "string") {
      shell.showItemInFolder(message.file);
    } else if (message?.type === "diagnostics" && typeof message.folder === "string") {
      void shell.openPath(message.folder).then((error) => {
        if (error) view({ type: "diagnostics", text: "无法打开日志目录。" });
      });
    } else if (message && typeof message.type === "string") bridge.host(message);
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
    if (tray) bridge.command({ action: "interrupt" });
  });
  win.on("closed", () => {
    tray?.destroy();
    native?.close();
    input.close();
    app.quit();
  });
  contents.on("render-process-gone", () => app.exit(1));
  void win.loadFile(join(__dirname, "../index.html")).catch(() => {
    // Host disconnect can cancel navigation after the renderer has sent its first request.
    if (!closing) app.exit(1);
  });
}
app
  .whenReady()
  .then(launch)
  .catch(() => app.exit(1));
