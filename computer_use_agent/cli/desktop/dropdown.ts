// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import { BrowserWindow, screen } from "electron";
import { join } from "node:path";

export interface Dropdown {
  html: string;
  x: number;
  top: number;
  bottom: number;
  alignLeft: boolean;
}

// Keep the panel's bounds stable even when a menu must open above its trigger.
export function attachDropdown(panel: BrowserWindow, opaque: boolean, onBlur: () => void) {
  const mac = process.platform === "darwin";
  const owner = panel.webContents;
  let menu: BrowserWindow | undefined;
  let menuSize: Electron.Size | undefined;
  let ready: Promise<void>;
  let revision = 0;
  let anchor: Dropdown | undefined;

  function select(action: string) {
    if (anchor && !owner.isDestroyed()) owner.send("menu-action", action);
  }

  function dismissOutside() {
    // A click back in the panel is handled by its own buttons and outside-click handler.
    setImmediate(() => {
      if (panel.isDestroyed() || panel.isFocused() || menu?.isFocused()) return;
      if (anchor && menu?.isVisible()) select("back");
      onBlur();
    });
  }

  function positionMenu() {
    if (!anchor || !menu || !menuSize) return;
    const p = panel.getBounds();
    const area = screen.getDisplayMatching(p).workArea;
    const below = p.y + anchor.bottom + 4;
    const above = p.y + anchor.top - 4;
    const bottom = area.y + area.height;
    const down = below + menuSize.height <= bottom || bottom - below >= above - area.y;
    const width = Math.min(menuSize.width, area.width);
    const height = Math.min(menuSize.height, down ? bottom - below : above - area.y);
    const start = p.x + anchor.x - (anchor.alignLeft ? 0 : width);
    const x = Math.max(area.x, Math.min(start, area.x + area.width - width));
    menu.setBounds({ x, y: down ? below : above - height, width, height });
  }

  function createMenu() {
    const child = new BrowserWindow({
      parent: panel, show: false, frame: false, resizable: false,
      fullscreenable: false, skipTaskbar: true, hasShadow: mac,
      // CSS paints the solid menu too. Keep the rounded corners clear in both themes.
      transparent: true, backgroundColor: "#00000000",
      ...(mac ? { type: "panel", vibrancy: opaque ? undefined : "menu", visualEffectState: "active" } as const : {}),
      webPreferences: {
        preload: join(__dirname, "dropdown-preload.js"),
        sandbox: true, contextIsolation: true, nodeIntegration: false, devTools: false,
        additionalArguments: opaque ? ["--material=solid"] : [],
      },
    });
    if (!mac) child.removeMenu();
    child.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
    child.webContents.on("will-navigate", event => event.preventDefault());
    child.webContents.ipc.on("menu-action", (_event, id, action) => {
      if (id === revision) select(action);
    });
    child.webContents.ipc.on("menu-size", (_event, id, width, height) => {
      if (!anchor || id !== revision) return;
      menuSize = { width, height };
      positionMenu();
      if (!child.isVisible()) child.show();
      else if (panel.isFocused()) child.focus();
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
  // Windows keeps owned windows at their original screen position during a drag.
  if (!mac) panel.on("move", positionMenu);
  // The panel's renderer can disappear before its child emits "closed".
  owner.once("destroyed", () => {
    anchor = undefined;
    revision++;
  });
  panel.once("closed", () => menu?.destroy());
  owner.ipc.on("dropdown", async (_event, next?: Dropdown) => {
    const id = ++revision;
    anchor = next;
    menuSize = undefined;
    if (!next) {
      // Hiding a focused child on Windows can activate an unrelated application.
      if (!mac && menu?.isFocused()) panel.focus();
      menu?.hide();
      return;
    }
    menu ??= createMenu();
    try {
      await ready;
      if (id === revision) menu?.webContents.send("menu-content", id, next.html);
    } catch {
      menu?.destroy();
    }
  });
}
