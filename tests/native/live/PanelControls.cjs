// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
// After npm run build in cli/desktop, run this script with Electron.
const assert = require("node:assert/strict");
const { once } = require("node:events");
const path = require("node:path");
const { app, BrowserWindow } = require("electron");

const desktop = path.resolve(__dirname, "../../../computer_use_agent/cli/desktop");

async function check(dev) {
  const win = new BrowserWindow({
    show: false, width: 424, height: 400,
    webPreferences: {
      preload: path.join(desktop, "dist/preload.js"),
      additionalArguments: dev ? ["--cua-dev"] : [],
      backgroundThrottling: false,
    },
  });
  const page = win.webContents;
  const actions = [];
  page.ipc.on("command", (_, msg) => {
    if (msg.action === "stop" || msg.action === "mic") actions.push(msg.action);
  });
  await win.loadFile(path.join(desktop, "index.html"));
  await page.executeJavaScript(`
    receive({type: "status", mode: "normal"});
    receive({type: "started", id: "1", kind: "voice", text: "test"});
    receive({type: "voice", active: true, speaking: false});
  `);
  for (const name of ["stop", "mic"]) {
    const point = await page.executeJavaScript(`(() => {
      const button = document.querySelector('[data-act="${name}"]');
      const rect = button.getBoundingClientRect();
      button.addEventListener("mousedown", () => {
        receive({type: "voice", active: true, speaking: !voiceState.speaking});
      }, {once: true});
      return {x: Math.round(rect.x + rect.width / 2), y: Math.round(rect.y + rect.height / 2)};
    })()`);
    const command = once(page.ipc, "command", { signal: AbortSignal.timeout(3000) });
    for (const type of ["mouseDown", "mouseUp"]) {
      page.sendInputEvent({ type, ...point, button: "left", clickCount: 1 });
    }
    const [, message] = await command;
    assert.equal(message.action, name);
    assert.equal(await page.executeJavaScript("voiceState.speaking"), name === "stop");
  }
  assert.deepEqual(actions, ["stop", "mic"]);
}

app.whenReady().then(() => check(true)).then(() => check(false)).then(() => app.exit(0), error => {
  console.error(error);
  app.exit(1);
});
