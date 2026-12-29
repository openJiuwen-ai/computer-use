// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import { ipcRenderer } from "electron";

let revision = 0;
document.addEventListener("DOMContentLoaded", () => {
  const root = document.documentElement;
  if (process.platform === "darwin") root.classList.add("macos");
  if (process.platform === "win32") root.classList.add("windows");
  if (process.argv.includes("--material=solid")) root.dataset.material = "solid";
});

function select(action: string) {
  ipcRenderer.send("menu-action", revision, action);
}

ipcRenderer.on("menu-content", (_event, id, html) => {
  const target = document.getElementById("menu")!;
  const focused = id === revision + 1 && document.activeElement instanceof HTMLElement
    ? document.activeElement.dataset.act : undefined;
  revision = id;
  target.innerHTML = html;
  const pop = target.querySelector<HTMLElement>(".pop")!;
  if (pop.classList.contains("commands")) {
    pop.setAttribute("role", "menu");
    for (const button of pop.querySelectorAll("button")) button.setAttribute("role", "menuitem");
  }
  // Rounding a fractional line height down can trigger both Windows scrollbars.
  const { width, height } = pop.getBoundingClientRect();
  ipcRenderer.send("menu-size", id, Math.ceil(width), Math.ceil(height));
  if (focused) {
    const buttons = Array.from(pop.querySelectorAll<HTMLButtonElement>("button:enabled"));
    buttons.find(button => button.dataset.act === focused)?.focus();
  }
});

document.addEventListener("click", event => {
  if (!(event.target instanceof Element)) return;
  const action = event.target.closest("button")?.dataset.act;
  if (action) select(action);
});
document.addEventListener("keydown", event => {
  if (event.isComposing) return;
  const mod = event.metaKey || event.ctrlKey;
  if (event.key === "Escape") select("back");
  else if (mod && event.key.toLowerCase() === "n") select("new");
  else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    const buttons = Array.from(document.querySelectorAll<HTMLButtonElement>("button:enabled"));
    if (!buttons.length) return;
    const index = buttons.findIndex(button => button === document.activeElement);
    const next = event.key === "ArrowDown" ? index + 1 : index <= 0 ? buttons.length - 1 : index - 1;
    buttons[next % buttons.length]?.focus();
  } else return;
  event.preventDefault();
});
