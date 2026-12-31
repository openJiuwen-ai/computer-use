// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import { app, BrowserWindow, clipboard, dialog, ipcMain, Menu, nativeImage, nativeTheme, screen, shell, Tray } from "electron";
import { existsSync } from "node:fs";
import { Socket } from "node:net";
import { join } from "node:path";
import { createInterface } from "node:readline";
import { Bridge, Frame } from "./bridge";
import { EditActivity, yieldPanel } from "./editing";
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
  const width = dev ? 424 : overlay ? 364 : windows ? 380 : 300;
  const work = screen.getDisplayNearestPoint(screen.getCursorScreenPoint()).workArea;
  const opaque = nativeTheme.shouldUseHighContrastColors || nativeTheme.prefersReducedTransparency;
  // Keep the pixels outside the rounded panel transparent even for solid themes.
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
  let english = false;
  let pending: Frame | undefined;
  let passthrough = false;
  let focusRequested = false;
  let lastBlur = -Infinity;
  const edits = new EditActivity(() => {
    if (pending) releaseFocus("idle");
  });
  // The native window, not a render frame, acknowledges input ownership.
  // The tray and capture exclusion stay alive throughout the entire task.
  function releaseFocus(reason = "submit") {
    if (win.isDestroyed()) return;
    edits.reset();
    const request = pending;
    pending = undefined; // blur() can deliver the event synchronously.
    if (win.isFocused()) {
      lastBlur = performance.now();
      if (mac && overlay) yieldPanel(win, app);
      else if (overlay || wayland) win.blur();
      else {
        win.hide();
        win.showInactive();
      }
    }
    if (request) grant(request, reason);
  }
  function passthroughMode(on: boolean) {
    if (passthrough === on) return;
    passthrough = on;
    win.setIgnoreMouseEvents(on);
    if (windows) win.setFocusable(!on);
  }
  function acknowledge(message: Frame, editing: boolean, reason: string) {
    process.stdout.write(JSON.stringify({
      type: "desktop_input", generation: message.generation, claim: message.claim, editing, reason,
    }) + "\n");
  }
  function grant(request: Frame, reason: string) {
    if (win.isDestroyed()) return;
    passthroughMode(true);
    view({ type: "editing", active: false });
    // AppKit can still swallow a click under the panel during the key-window transition.
    // Count from the actual blur, never from the start of an unattended batch.
    const remaining = mac ? 310 - (performance.now() - lastBlur) : 0;
    if (remaining > 0) setTimeout(() => acknowledge(request, false, reason), remaining);
    else acknowledge(request, false, reason);
  }
  function focusEditor() {
    if (passthrough) {
      focusRequested = true;
      return;
    }
    focusRequested = false;
    win.show();
    win.focus();
    view({ type: "edit" });
  }
  function owner(message: Frame) {
    if (!tray || win.isDestroyed()) return;
    if (message.owner === "user") {
      passthroughMode(false);
      if (focusRequested) focusEditor();
    } else if (message.owner === "device") {
      if (!win.isFocused()) return grant(message, "unfocused");
      pending = message;
      if (edits.active) {
        acknowledge(message, true, "typing");
        view({ type: "editing", active: true });
      } else releaseFocus("focus_only");
    }
  }
  function passive(active: boolean) {
    if (!overlay || win.isDestroyed() || active === !!tray) return;
    if (windows) win.setContentProtection(active);
    if (!active) {
      edits.reset();
      pending = undefined;
      passthroughMode(false);
      view({ type: "editing", active: false });
      tray?.destroy();
      tray = undefined;
      if (focusRequested) focusEditor();
      return;
    }
    passthroughMode(true);
    const icon = nativeImage.createFromBitmap(Buffer.alloc(12 * 12 * 4, 255), { width: 12, height: 12 });
    if (mac) icon.setTemplateImage(true);
    tray = new Tray(icon);
    refreshTray();
  }
  function refreshTray() {
    if (!tray) return;
    if (mac) tray.setTitle(english ? "Stop" : "停止");
    tray.setToolTip(english ? "openJiuwen CUA · Stop, add instructions or quit" : "openJiuwen CUA · 停止任务、补充指令或退出");
    tray.setContextMenu(Menu.buildFromTemplate([
      { label: english ? "Stop task" : "停止任务", click: () => bridge.command({ action: "interrupt" }) },
      { label: english ? "Add instructions…" : "补充指令…", click: focusEditor },
      { type: "separator" },
      { label: english ? "Stop and quit" : "停止并退出", click: () => win.close() },
    ]));
  }
  win.on("blur", () => {
    lastBlur = performance.now();
    edits.reset();
    if (pending) grant(pending, "blur");
    pending = undefined;
  });
  contents.setWindowOpenHandler(() => ({ action: "deny" }));
  contents.on("will-navigate", (event) => event.preventDefault());
  contents.session.setPermissionRequestHandler((_web, _permission, callback) => callback(false));
  if (mac || windows) attachDropdown(win, opaque);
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
  const bridge: Bridge = new Bridge(
    {
      view,
      passive,
      host: (frame) => process.stdout.write(JSON.stringify(frame) + "\n"),
      native: (frame) => native?.send(frame),
      releaseFocus,
      foreground: async () => (native ? native.foreground() : {}),
    },
    dev,
    realtime,
    windows,
  );
  const native = helper && mac && voiceIndex > 0
    ? macVoicePort(process.argv[voiceIndex + 1], receive, (callback) => nativePort(helper, callback), bridge.dictationEnv)
    : helper && windows ? windowsVoicePort(helper, receive, bridge.dictationEnv) : undefined;
  contents.ipc.handle("choose-voice-directory", async () => {
    const title = english ? "Choose a SenseVoice Small model folder" : "选择 SenseVoice Small 模型目录";
    const prompt = english
      ? "Choose a folder containing model.int8.onnx (or model.onnx) and tokens.txt"
      : "选择包含 model.int8.onnx（或 model.onnx）和 tokens.txt 的文件夹";
    const { canceled, filePaths } = await dialog.showOpenDialog(win, {
      title: mac ? title : prompt,
      message: prompt,
      properties: ["openDirectory", "showHiddenFiles"],
    });
    if (canceled || !filePaths.length) return;
    bridge.pickedVoiceDirectory(filePaths[0]);
    return filePaths[0];
  });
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
    // Only the Python host selects the local diagnostic file.
    if (overlay && message?.type === "desktop_input") {
      owner(message);
    } else if (message?.type === "diagnostics" && typeof message.file === "string") {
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
    // The macOS installer ships the optional AppKit backdrop. Keep the
    // translucent CSS surface until the native view is actually attached.
    const glass = join(__dirname, "glass.node");
    if (mac && overlay && !dev && !opaque && existsSync(glass)) {
      try {
        if (require(glass)(Number(win.getMediaSourceId().split(":")[1]))) contents.send("native-glass");
      } catch (error) {
        console.warn("Native glass unavailable", error);
      }
    }
    for (const frame of queued.splice(0)) view(frame);
  });
  ipcMain.on("command", (_event, msg: Frame) => {
    if (msg.action === "language") {
      english = msg.language === "en";
      return refreshTray();
    }
    if (msg.action === "editor_activity") {
      if (tray && !passthrough && win.isFocused()) edits.update(msg.composing === true);
      return;
    }
    if (msg.action === "resume_desktop") return releaseFocus("resume");
    if (msg.action === "mic" && !native) return;
    bridge.command(msg);
  });
  ipcMain.on("close-panel", () => win.close());
  ipcMain.on("copy-text", (_event, text) => {
    if (typeof text === "string") clipboard.writeText(text);
  });
  ipcMain.on("move-panel", (event, x, y) => {
    if (passthrough || wayland || event.sender !== contents) return;
    if (Number.isInteger(x) && Number.isInteger(y)) win.setPosition(x, y);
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
