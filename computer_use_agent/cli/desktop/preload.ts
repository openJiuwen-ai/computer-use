// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import { contextBridge, ipcRenderer } from "electron";
import type { Dropdown } from "./dropdown";

// Native app-region dragging consumes the double-click used to fold the panel.
// Keep the original grab point even when the window moves under the pointer.
let moved = false;
window.addEventListener("pointerdown", (down) => {
  if (!down.isTrusted || down.button !== 0 || !down.isPrimary || !(down.target instanceof Element)) return;
  moved = false;
  const target = down.target;
  if (target.closest(".glass")) {
    if (target.closest("button, textarea, input, select, label, a, [contenteditable]")) return;
    // Replies and menus extend to the outside edge. Only grab their rim,
    // leaving scrollbars and text selection inside the content untouched.
    const content = target.closest(".pop, #answer, .transcript");
    if (content && Math.min(down.clientX, innerWidth - down.clientX, innerHeight - down.clientY) > 3) return;
    if (content && content.scrollHeight > content.clientHeight && innerWidth - down.clientX <= 3) return;
  } else if (!target.closest(".head .title, .strip .status")) return;
  const startX = window.screenX;
  const startY = window.screenY;
  target.setPointerCapture(down.pointerId);
  const drag = new AbortController();
  const options = { signal: drag.signal };
  window.addEventListener("pointermove", (event) => {
    if (!event.isTrusted || event.pointerId !== down.pointerId) return;
    const dx = event.screenX - down.screenX;
    const dy = event.screenY - down.screenY;
    if (!moved && Math.hypot(dx, dy) < 3) return;
    moved = true;
    ipcRenderer.send("move-panel", Math.round(startX + dx), Math.round(startY + dy));
  }, options);
  const finish = (event: PointerEvent) => {
    if (event.pointerId === down.pointerId) drag.abort();
  };
  window.addEventListener("pointerup", finish, options);
  window.addEventListener("pointercancel", finish, options);
  window.addEventListener("lostpointercapture", finish, options);
  window.addEventListener("blur", () => drag.abort(), options);
});

// A captured drag can still produce a trusted click on release. Do not let
// that close a menu or toggle folding. Keyboard activations have detail 0.
for (const type of ["click", "dblclick"] as const) {
  window.addEventListener(type, (event) => {
    if (moved && event.isTrusted && event.detail) event.stopPropagation();
  }, true);
}

ipcRenderer.on("native-glass", () => { document.documentElement.dataset.material = "native"; });

const dev = process.argv.includes("--cua-dev");
contextBridge.exposeInMainWorld("panel", {
  dev,
  dropdown: process.platform === "darwin" || process.platform === "win32"
    ? (menu?: Dropdown) => ipcRenderer.send("dropdown", menu)
    : undefined,
  onMenuAction: (callback: (action: string) => void) => {
    ipcRenderer.on("menu-action", (_event, action) => callback(action));
  },
  windows: process.platform === "win32",
  voice: process.platform === "darwin" || process.platform === "win32",
  chooseVoiceDirectory: () => ipcRenderer.invoke("choose-voice-directory"),
  material: process.argv.find((value) => value.startsWith("--material="))?.split("=")[1],
  send: (message: Record<string, unknown>) => ipcRenderer.send("command", message),
  resize: (width: number, height: number) => ipcRenderer.send("resize-panel", width, height),
  close: () => ipcRenderer.send("close-panel"),
  copy: (text: string) => ipcRenderer.send("copy-text", text),
  onEvent: (callback: (message: unknown) => void) => {
    ipcRenderer.on("event", (_event, message) => callback(message));
    ipcRenderer.send("listening");
  },
});
