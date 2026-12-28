// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import { contextBridge, ipcRenderer } from "electron";

contextBridge.exposeInMainWorld("panel", {
  dev: process.argv.includes("--cua-dev"),
  windows: process.platform === "win32",
  voice: process.platform === "darwin" || process.platform === "win32",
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
