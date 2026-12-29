// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import { BrowserWindow, screen } from "electron";
import { join } from "node:path";

// Vibrancy covers the entire native window. Keep the dropdown in its own bounds
// so opening it leaves both the panel and the desktop around the menu untouched.
export function attachDropdown(panel: BrowserWindow, opaque: boolean) {
  let menu: BrowserWindow | undefined;
  let ready: Promise<void>;
  let revision = 0;
  let anchor: { right: number; top: number; bottom: number } | undefined;

  function select(action: string) {
    if (anchor && !panel.isDestroyed()) panel.webContents.send("menu-action", action);
  }

  function dismissOutside() {
    // A click back in the panel is handled by its own buttons and outside-click handler.
    setImmediate(() => {
      if (menu?.isVisible() && !menu.isFocused() && !panel.isFocused()) select("back");
    });
  }

  function createMenu() {
    const child = new BrowserWindow({
      parent: panel, type: "panel", show: false, frame: false, resizable: false,
      fullscreenable: false, skipTaskbar: true, hasShadow: true,
      transparent: !opaque, backgroundColor: opaque ? "#fafcff" : "#00000000",
      vibrancy: opaque ? undefined : "menu", visualEffectState: "active",
      webPreferences: {
        preload: join(__dirname, "dropdown-preload.js"),
        sandbox: true, contextIsolation: true, nodeIntegration: false, devTools: false,
      },
    });
    child.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
    child.webContents.on("will-navigate", event => event.preventDefault());
    child.webContents.ipc.on("menu-action", (_event, id, action) => {
      if (id === revision) select(action);
    });
    child.webContents.ipc.on("menu-size", (_event, id, width, height) => {
      if (!anchor || id !== revision) return;
      const p = panel.getBounds();
      const area = screen.getDisplayMatching(p).workArea;
      const below = p.y + anchor.bottom + 4;
      const above = p.y + anchor.top - 4;
      const bottom = area.y + area.height;
      const down = below + height <= bottom || bottom - below >= above - area.y;
      width = Math.min(width, area.width);
      height = Math.min(height, down ? bottom - below : above - area.y);
      const x = Math.max(area.x, Math.min(p.x + anchor.right - width, area.x + area.width - width));
      child.setBounds({ x, y: down ? below : above - height, width, height });
      if (!child.isVisible()) child.show();
    });
    child.on("blur", dismissOutside);
    child.on("closed", () => {
      menu = undefined;
      select("back");
    });
    ready = child.loadFile(join(__dirname, "../dropdown.html"));
    return child;
  }

  panel.on("blur", dismissOutside);
  panel.on("closed", () => menu?.destroy());
  panel.webContents.ipc.on("dropdown", async (_event, html, right, top, bottom) => {
    const id = ++revision;
    if (!html) {
      anchor = undefined;
      menu?.hide();
      return;
    }
    anchor = { right: Math.round(right), top: Math.round(top), bottom: Math.round(bottom) };
    menu ??= createMenu();
    try {
      await ready;
      if (id === revision) menu?.webContents.send("menu-content", id, html);
    } catch {
      menu?.destroy();
    }
  });
}
