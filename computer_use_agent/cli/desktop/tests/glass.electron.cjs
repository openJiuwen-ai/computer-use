// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
// After npm run build: npx --no-install electron tests/glass.electron.cjs
// All input is sent directly to a hidden, isolated panel. No host or desktop input.
const { app, BrowserWindow, ipcMain } = require("electron");
const assert = require("node:assert/strict");
const { join } = require("node:path");
const { existsSync } = require("node:fs");
app.dock?.hide();

async function probe() {
  const panel = new BrowserWindow({
    frame: false, transparent: true, show: false, width: 364, height: 540,
    webPreferences: {
      preload: join(__dirname, "../dist/preload.js"), backgroundThrottling: false,
      additionalArguments: ["--material=translucent"],
    },
  });
  const page = panel.webContents;
  const moves = [];
  ipcMain.on("move-panel", (_, x, y) => moves.push([x, y]));
  await panel.loadFile(join(__dirname, "../index.html"));
  page.debugger.attach();
  const evaluate = (code) => page.executeJavaScript(code);
  const nextFrame = () => evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve(true))))");
  const emit = async (frame) => { page.send("event", frame); await nextFrame(); };
  const point = (selector, dx, dy) => evaluate(`(() => {
    const box = document.querySelector('${selector}').getBoundingClientRect();
    return [Math.round(box.left + (${dx} ?? box.width/2)), Math.round(box.top + (${dy} ?? box.height/2))];
  })()`);
  async function gesture([x, y], dx = 0, dy = 0, clickCount = 1) {
    moves.length = 0;
    const pointer = (type, x, y) => page.debugger.sendCommand("Input.dispatchMouseEvent", {
      type, x, y, button: "left", buttons: type === "mouseReleased" ? 0 : 1, clickCount,
    });
    await pointer("mousePressed", x, y);
    if (dx || dy) await pointer("mouseMoved", x + dx, y + dy);
    await pointer("mouseReleased", x + dx, y + dy);
    await nextFrame();
    return moves.length;
  }

  await page.insertCSS("* { animation: none !important; transition: none !important; }");
  await emit({type: "status", asyncAgent: true, configured: true, mode: "normal", model: "DeepSeek Flash"});
  assert.ok(await evaluate(`(() => {
    const name = document.querySelector("#foot .choose span");
    return name.scrollWidth <= name.clientWidth;
  })()`), "default model is readable");
  assert.equal(await gesture(await point(".brand"), 11, 8), 1, "existing label drag");
  assert.equal(await gesture([182, 1], 11, 8), 1, "top edge");
  assert.equal(await gesture([1, 37], 11, 8), 1, "left edge");
  assert.equal(await gesture([362, 37], -11, 8), 1, "right edge");
  assert.equal(await gesture([164, 83], 11, -8), 1, "bottom edge");
  assert.equal(await gesture(await point(".search"), 11, 8), 1, "empty editor margin");
  assert.equal(await gesture([182, 1], 1, 1), 0, "click jitter");
  assert.equal(await gesture(await point("[data-act=submit]"), -11, 8), 0);
  await evaluate("document.querySelector('textarea').value='abcde abcde abcde'");
  assert.equal(await gesture(await point("textarea", 1), 70), 0);
  assert.ok(await evaluate("((e) => e.selectionEnd > e.selectionStart)(document.querySelector('textarea'))"));
  assert.equal(await gesture(await point("#foot [data-act=commands]")), 0);
  assert.ok(await evaluate("!!document.querySelector('#menu .pop')"));
  assert.equal(await gesture([1, 100], 11, 8), 1, "menu edge");
  assert.ok(await evaluate("!!document.querySelector('#menu .pop')"), "drag keeps menu open");
  assert.equal(await gesture([182, 1], 11, 8), 1);
  assert.ok(await evaluate("!!document.querySelector('#menu .pop')"), "drag is not a click outside the menu");
  assert.equal(await gesture(await point("#menu button"), 9, 5), 0, "menu action");
  await emit({type:"started", id:"a", kind:"text", text:"sample"});
  const label = () => evaluate("document.querySelector('.activity-label').textContent");
  await emit({type:"status", id:"a", busy:true, step:true, phase:"acting", text:"查看日程"});
  assert.equal(await label(), "查看日程");
  await emit({type:"started", id:"b", kind:"text", text:"补充"});
  await emit({type:"status", id:"b", busy:true, step:true, text:"已收到补充"});
  await emit({type:"status", id:"b", busy:true, step:true, text:"画面已更新，正在核对…"});
  await emit({type:"status", id:"b", busy:true, step:true, phase:"checking", text:"正在核对操作结果…"});
  assert.equal(await label(), "查看日程");
  await emit({type:"status", id:"b", busy:true, step:true, phase:"acting", text:"正在操作…"});
  assert.equal(await label(), "正在操作…");
  await emit({type:"status", id:"b", busy:false, outcome:"answered", text:"abcde abcde abcde"});
  assert.equal(await gesture(await point("#answer", 1, 10), 11, 8), 1, "reply edge");
  assert.equal(await gesture(await point("#answer", 19, 10), 65), 0);
  assert.ok(await evaluate("getSelection().toString().length > 0"), "reply selection");
  assert.equal(await gesture(await point(".brand"), 0, 0, 2), 0);
  assert.ok(await evaluate("!!document.querySelector('.glass.folded')"), "double-click folds");
  assert.equal(await gesture([130, 2], 10, 10), 1, "folded edge");
  assert.equal(await gesture(await point(".mini [data-act=fold]")), 0);
  assert.ok(await evaluate("!!document.querySelector('.glass:not(.folded)')"), "expand");
  assert.equal(await evaluate("document.querySelector('.panel').scrollWidth"), 364);
  assert.equal(await evaluate("getComputedStyle(document.querySelector('textarea')).fontSize"), "17px");
  const style = (selector, property) => evaluate(`getComputedStyle(document.querySelector('${selector}')).${property}`);
  assert.equal(await style("#editor .round.send", "borderRadius"), "50%");
  assert.equal(await style(".glass", "borderRadius"), "19px");
  // A focused editor needs a denser backdrop, even when native blur is unavailable.
  const surface = () => style(".glass", "background");
  for (const material of ["native", "translucent"]) {
    await evaluate(`document.documentElement.dataset.material = "${material}"`);
    const idle = await surface();
    await evaluate("document.querySelector('textarea').focus()");
    assert.notEqual(await surface(), idle, `${material} changes the fill on focus`);
    await evaluate("document.querySelector('textarea').blur()");
    assert.equal(await surface(), idle, `${material} restores the original fill on blur`);
  }
  const glass = join(__dirname, "../dist/glass.node");
  if (process.platform === "darwin" && existsSync(glass)) {
    const installed = require(glass)(Number(panel.getMediaSourceId().split(":")[1]));
    assert.equal(installed, parseInt(process.getSystemVersion(), 10) >= 26);
    if (installed) {
      page.send("native-glass");
      await nextFrame();
      assert.equal(await evaluate("document.documentElement.dataset.material"), "native");
    }
  }
  for (const [name, value] of [["prefers-reduced-transparency", "reduce"], ["prefers-contrast", "more"]]) {
    await page.debugger.sendCommand("Emulation.setEmulatedMedia", { features: [{ name, value }] });
    assert.equal(await style(".glass", "backgroundImage"), "none");
    assert.equal(await style(".glass", "backdropFilter"), "none");
    assert.match(await style(".glass", "backgroundColor"), /^rgb\(/);
  }
  panel.destroy();
}

app.whenReady().then(probe).then(() => {console.log("Panel checks passed"); app.exit(0);})
  .catch((error) => { console.error(error); app.exit(1); });
