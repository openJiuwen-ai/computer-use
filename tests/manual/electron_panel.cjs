// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
const { app, nativeTheme } = require("electron"),
  fs = require("node:fs"),
  assert = require("node:assert/strict");
const dev = process.argv.includes("--dev"),
  result = process.argv[3];
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const report = { dev };
// Report teardown failures to pytest instead of waiting on an Electron error dialog.
process.on("uncaughtException", error => {
  report.error = error.stack;
  fs.writeFileSync(result, JSON.stringify(report));
  app.exit(1);
});
app.on("browser-window-created", (_, win) => {
  if (win.getParentWindow()) return;
  win.webContents.once("did-finish-load", async () => {
    const run = (str) => win.webContents.executeJavaScript(str);
    const until = async (str, evaluate = run) => {
      for (let i = 0; i < 150; i++) {
        if (await evaluate(str)) return;
        await wait(80);
      }
      throw Error("timeout " + str);
    };
    const submit = async (text) =>
      run(
        "editor.focus();editor.value=" +
          JSON.stringify(text) +
          ';editor.dispatchEvent(new Event("input"));document.querySelector("[data-act=submit]").click()',
      );
    const mac = process.platform === "darwin";
    const windows = process.platform === "win32";
    const separateMenus = mac || windows;
    const escapePanel = () => run('document.dispatchEvent(new KeyboardEvent("keydown", {key:"Escape"}))');
    const commands = [];
    win.webContents.ipc.on("command", (_, message) => commands.push(message.action));
    const openDropdown = async (action, above = false) => {
      const panel = win.getBounds();
      const selector = `[data-act=${action}]`;
      const trigger = await run(`document.querySelector("${selector}").getBoundingClientRect().toJSON()`);
      await run(`document.querySelector("${selector}").click()`);
      for (let i = 0; i < 50 && !win.getChildWindows().some(child => child.isVisible()); i++) await wait(40);
      assert.deepEqual(win.getBounds(), panel, `opening ${action} must not enlarge or move the panel`);
      const dropdown = win.getChildWindows().find(child => child.isVisible());
      assert(dropdown, `${action} should open a separate dropdown`);
      const bounds = dropdown.getBounds();
      const left = action === "model";
      const offset = left ? bounds.x - trigger.left : bounds.x + bounds.width - trigger.right;
      assert.ok(Math.abs(offset - panel.x) <= 1, `${action} must align with its button`);
      if (above) assert.ok(bounds.y + bounds.height <= panel.y + trigger.top);
      else assert.ok(bounds.y >= panel.y + trigger.bottom && bounds.y < panel.y + trigger.bottom + 8);
      assert(await run(`document.querySelector('${selector}').getAttribute("aria-expanded") === "true"`));
      return dropdown;
    };
    const waitClosed = async dropdown => {
      await until('!ui.menu');
      for (let i = 0; i < 50 && dropdown.isVisible(); i++) await wait(40);
      assert(!dropdown.isVisible());
      assert(await run('!document.querySelector("[aria-expanded=true]")'));
    };
    const checkTheme = async (evaluate, selector, dark) => {
      const [ink, surface] = await evaluate(`(() => {
        const style = getComputedStyle(document.querySelector("${selector}"));
        return [style.color, style.backgroundColor];
      })()`);
      const isDark = color => color.match(/\d+/g).slice(0, 3).every(value => Number(value) < 128);
      assert.notEqual(surface, "rgba(0, 0, 0, 0)");
      assert.equal(isDark(surface), dark, `${selector} background: ${surface}`);
      assert.equal(isDark(ink), !dark, `${selector} foreground: ${ink}`);
    };
    const checkThemeSwitch = async (dropdown) => {
      const panelBounds = win.getBounds();
      const menuBounds = dropdown?.getBounds();
      const menu = str => dropdown.webContents.executeJavaScript(str);
      for (const theme of ["light", "dark", "system"]) {
        // Change only this test process's preference, leaving the OS setting untouched.
        nativeTheme.themeSource = theme;
        const dark = theme === "system" ? nativeTheme.shouldUseDarkColors : theme === "dark";
        const applied = `matchMedia("(prefers-color-scheme: dark)").matches === ${dark}`;
        await until(applied);
        await checkTheme(run, ".panel", dark);
        assert.deepEqual(win.getBounds(), panelBounds);
        if (dropdown) {
          await until(applied, menu);
          await checkTheme(menu, ".pop", dark);
          assert.deepEqual(dropdown.getBounds(), menuBounds);
        }
        if (theme === "system") continue;
        // Buttons transition independently of the panel background.
        await wait(180);
        const suffix = dropdown ? "" : "-folded";
        fs.writeFileSync(result + `-${theme}${suffix}.png`, (await win.capturePage()).toPNG());
        if (dropdown) fs.writeFileSync(result + `-${theme}-dropdown.png`, (await dropdown.capturePage()).toPNG());
      }
    };
    const checkFrame = async (folded) => {
      const foldedBar = dev ? ".strip" : ".mini";
      const bar = folded ? foldedBar : ".head";
      const bounds = (selector) => run(`document.querySelector("${bar} ${selector}").getBoundingClientRect().toJSON()`);
      const adjacent = await bounds(folded || (separateMenus && dev) ? "[data-act=fold]" : "[data-act=commands]");
      if (separateMenus) {
        if (mac) assert(win.hasShadow());
        assert.equal(nativeTheme.themeSource, "system");
        await checkTheme(run, ".panel", nativeTheme.shouldUseDarkColors);
        assert.notEqual(await run("bridge.material"), "glass", "native glass fills the transparent corners");
        assert.equal(await run("getComputedStyle(rootPanel).boxShadow"), "none");
        assert.equal(await run("getComputedStyle(rootPanel).borderTopColor"), "rgba(0, 0, 0, 0)");
        if (folded) {
          assert.deepEqual(
            { width: win.getSize()[0], close: await run(`!!document.querySelector("${bar} [data-act=close]")`) },
            { width: report.size[0], close: false },
          );
          const mic = await bounds("[data-act=mic]");
          assert.ok(mic.right <= adjacent.left && adjacent.width > 0 && adjacent.right <= win.getSize()[0]);
          if (!dev) {
            await run("editor.focus()");
            assert(await run('editor.closest(".mini").matches(":focus-within")'));
            assert.equal(await run('getComputedStyle(editor.closest(".mini")).boxShadow'), "none");
            await run("editor.blur()");
          }
        } else {
          const title = await bounds(".title");
          assert.ok(Math.abs(title.left + title.right - win.getSize()[0]) <= 1, "title must be centered on the window");
          const session = await bounds("[data-act=new]");
          assert.ok(title.right < session.left && session.right <= adjacent.left);
          assert.equal(session.y, adjacent.y);
          const hint = await run('document.querySelector(".head [data-act=new]").title');
          assert.ok(hint.includes(windows ? "Ctrl+N" : "⌘N"));
        }
      }
      const image = await win.capturePage();
      fs.writeFileSync(result + (folded ? "-folded.png" : ".png"), image.toPNG());
      if (separateMenus && folded) return;
      const close = await bounds("[data-act=close]");
      if (windows) {
        assert.ok(adjacent.right <= close.left && close.right <= win.getSize()[0]);
      } else {
        assert.ok(close.right <= adjacent.left);
      }
    };
    const checkDrag = async (selector, buttonModifier = true) => {
      if (process.platform === "linux" && process.env.WAYLAND_DISPLAY) return;
      const [left, top] = win.getPosition();
      const rect = await run(`document.querySelector("${selector}").getBoundingClientRect().toJSON()`);
      const x = Math.round(rect.x + rect.width / 2);
      const y = Math.round(rect.y + rect.height / 2);
      // Target this webContents only. A macOS process-directed drag can omit
      // the global button modifier between its paired down and up events.
      const mouse = (type, dx, dy, pressed) =>
        win.webContents.sendInputEvent({
          type, button: "left", clickCount: 1, modifiers: pressed ? ["leftButtonDown"] : [],
          x: x + dx, y: y + dy, globalX: left + x + dx, globalY: top + y + dy,
        });
      mouse("mouseDown", 0, 0, true);
      mouse("mouseMove", -48, 24, buttonModifier);
      mouse("mouseUp", -48, 24);
      mouse("mouseMove", -70, 30);
      await wait(180);
      assert.deepEqual(win.getPosition(), [left - 48, top + 24], `drag from ${selector}`);
      win.setPosition(left, top);
    };
    try {
      await until('settings.configured && settings.permissions.type==="permissions"');
      await wait(300);
      report.size = win.getSize();
      report.focus = win.isFocused();
      report.transparent = separateMenus || (await run("bridge.material !== 'solid'"));
      const releaseWidth = windows ? 380 : 300;
      assert.equal(report.size[0], dev ? 424 : releaseWidth);
      assert.equal(app.getName(), "openJiuwen CUA");
      assert.equal(win.getTitle(), "openJiuwen CUA");
      assert.equal(await run('document.querySelector(".head .title").firstChild.textContent'), "openJiuwen CUA");
      if (mac) assert(!report.focus);
      assert.equal(await run('!!document.querySelector("[data-act=mic]")'), mac || windows);
      await checkFrame(false);
      if (separateMenus) {
        assert.equal(await run("permissionSummary().label"), mac ? "权限 2/2" : "桌面就绪");
        await run(`document.dispatchEvent(new KeyboardEvent("keydown", {key:",", ${windows ? "ctrlKey" : "metaKey"}:true}))`);
        assert.equal(await run("ui.menu"), "");
        const panel = win.getBounds();
        const action = dev ? "perms" : "commands";
        let dropdown = await openDropdown(action);
        const below = dropdown.getBounds();
        const menu = str => dropdown.webContents.executeJavaScript(str);
        await wait(100);
        fs.writeFileSync(result + "-dropdown.png", (await dropdown.capturePage()).toPNG());
        assert(await menu("document.documentElement.clientWidth === innerWidth"), "unexpected vertical scrollbar");
        assert(await menu("document.documentElement.clientHeight === innerHeight"), "unexpected horizontal scrollbar");
        await checkThemeSwitch(dropdown);
        const key = keyCode => dropdown.webContents.sendInputEvent({ type: "keyDown", keyCode });
        key("Down");
        await until(`document.activeElement.dataset.act === "${dev ? "back" : "fold"}"`, menu);
        key("Escape");
        await waitClosed(dropdown);
        if (windows) assert(win.isFocused(), "Esc should return keyboard focus to the panel");
        assert.deepEqual(win.getBounds(), panel);
        const area = require("electron").screen.getDisplayMatching(panel).workArea;
        win.setPosition(panel.x, area.y + area.height - panel.height - 8);
        dropdown = await openDropdown(action, true);
        win.setPosition(panel.x, panel.y);
        if (windows) {
          for (let i = 0; i < 25 && dropdown.getBounds().y !== below.y; i++) await wait(40);
          assert.deepEqual(dropdown.getBounds(), below, "moving the panel must reposition the open dropdown");
        }
        if (!dev) await menu('document.querySelector("[data-act=perms]").click()');
        await until('!!document.querySelector("#menu .kv")', menu);
        const labels = await menu(
          'Array.from(document.querySelectorAll("#menu .kv span:first-child"), el => el.textContent)',
        );
        assert.deepEqual(labels, mac ? ["辅助功能", "屏幕录制"] : ["桌面", "桌面状态"]);
        await menu('document.querySelector("[data-act=back]").click()');
        await waitClosed(dropdown);
        assert.deepEqual(win.getBounds(), panel);
        // A late speaker-model notice belongs to the DEV panel or the release menu.
        if (!dev) dropdown = await openDropdown("commands");
        await run('receive({type:"voice_model", downloading:false, notice:"未安装多人语音模型"})');
        const noticeView = dev ? run : menu;
        await until('!!document.querySelector("[data-act=dismissModelNotice]")', noticeView);
        await noticeView('document.querySelector("[data-act=dismissModelNotice]").click()');
        if (!dev) await waitClosed(dropdown);
        assert.equal(await run("voiceState.modelNotice"), "");
        await until(`window.innerHeight === ${panel.height}`);
        assert.deepEqual(win.getBounds(), panel);
      }
      await checkDrag(".head .title");
      if (mac) await checkDrag(".head .title", false);
      if (dev) {
        const label = 'document.querySelector(".env .model .name")';
        assert.ok(await run(`${label}.clientWidth === ${label}.offsetWidth`), "model label has a scrollbar");
        if (separateMenus) {
          const dropdown = await openDropdown("model");
          assert(await dropdown.webContents.executeJavaScript('!!document.querySelector(".option.on")'));
          // Switching via another panel button returns focus to the parent before the click.
          win.focus();
          await run('document.querySelector(".env [data-act=perms]").click()');
          const menu = str => dropdown.webContents.executeJavaScript(str);
          await until('!!document.querySelector("#menu .kv")', menu);
          await wait(120);
          assert(dropdown.isFocused(), "keyboard navigation should follow the new dropdown");
          const current = await menu("document.activeElement.dataset.act");
          const next = current === "back" ? "refresh" : "back";
          dropdown.webContents.sendInputEvent({ type: "keyDown", keyCode: "Down" });
          await until(`document.activeElement.dataset.act === "${next}"`, menu);
          await escapePanel();
          await waitClosed(dropdown);
          assert(!commands.includes("interrupt"), "Esc should only close the dropdown");
        } else {
          await run('document.querySelector(".env .model").click()');
          await until('ui.menu === "model" && !!document.querySelector("#menu .pop")');
          await run('act("back")');
        }
      }
      const expanded = win.getBounds();
      const textLeft = () => run("editor.getBoundingClientRect().left");
      const editorLeft = await textLeft();
      if (separateMenus && dev) await run('document.querySelector(".head [data-act=fold]").click()');
      else await run('act("fold")');
      await wait(180);
      await checkFrame(true);
      if (separateMenus) {
        await checkThemeSwitch();
        assert.deepEqual(win.getPosition(), [expanded.x, expanded.y]);
        if (!dev) assert.equal(await textLeft(), editorLeft);
      }
      if (dev) await checkDrag(".strip .status");
      await run('document.querySelector("#content [data-act=fold]").click()');
      await wait(180);
      if (separateMenus) assert.deepEqual(win.getBounds(), expanded);
      if (separateMenus && dev) {
        await run('receive({type:"voice", active:true})');
        assert(await run('document.querySelector(".head [data-act=new]").disabled'));
        await run('receive({type:"voice", active:false})');
      }
      if (!dev && (mac || windows)) {
        // Replay renderer events only. Do not start capture or request system permissions.
        const micBounds = () => run('document.querySelector("[data-act=mic]").getBoundingClientRect().toJSON()');
        const initial = await micBounds();
        assert.deepEqual([initial.width, initial.height], [34, 34]);
        assert.equal(await run('document.querySelector("[data-act=mic] svg").getBoundingClientRect().width'), 16);
        const checkVoice = async (fields) => {
          await run(`receive(${JSON.stringify({ type: "voice", active: true, text: "听写内容", ...fields })})`);
          await wait(140);
          assert(await run('document.querySelector(".head [data-act=new]").disabled'));
          assert.match(await run('document.querySelector(".head [data-act=new]").title'), /请先关麦/);
          assert.deepEqual(win.getSize(), report.size);
          const listening = await micBounds();
          assert.equal(listening.height, initial.height);
          assert.equal(listening.right, initial.right);
          assert.ok(listening.width > initial.width);
          assert(await run('editor.offsetHeight > 0 && !!document.querySelector("#controls [data-act=mic] .wave")'));
          assert.equal(await run('document.querySelector("#task").innerText'), "");
        };
        await checkVoice({});
        fs.writeFileSync(result + "-listening.png", (await win.capturePage()).toPNG());
        await checkVoice({ speaking: true });
        assert.equal(await run("editor.value"), "");
        await run('editor.value="草稿";editor.dispatchEvent(new Event("input"))');
        const draftBounds = await micBounds();
        await run('receive({type:"voice", active:true, remaining:5})');
        assert.deepEqual(await micBounds(), draftBounds);
        await run('receive({type:"voice", active:false})');
        assert.equal(await run("editor.value"), "草稿");
        const muted = await micBounds();
        assert.equal(muted.right, draftBounds.right);
        assert.equal(muted.width, initial.width);
        assert(await run('!!document.querySelector("[data-act=mic] svg")'));
      }
      await submit("计算 6 × 7");
      await until('activeTask?.id==="1" && !activeTask.running');
      if (dev) {
        assert.equal(await run("activeTask.reply"), "四十二");
        if (separateMenus) {
          const dropdown = await openDropdown("result");
          assert(await dropdown.webContents.executeJavaScript('!!document.querySelector("[data-act=copy]")'));
          await escapePanel();
          await waitClosed(dropdown);
        }
      } else {
        assert.equal(await run('document.querySelector("#task").innerText'), "");
        assert(await run('!document.querySelector("#editor").hidden'));
        await wait(180);
        assert.deepEqual(win.getSize(), report.size);
      }
      report.rounds = await run("activeTask.rounds.length");
      assert.equal(report.rounds, dev ? 2 : 0);
      if (dev) {
        await run('act("debug");act("earlier")');
        await until('document.body.innerText.includes("print(42)")');
        assert(await run('roundText(activeTask.selected).includes("42")'));
        await wait(180);
        fs.writeFileSync(result + "-call.png", (await win.capturePage()).toPNG());
        await run(
          'receive({type:"dictation", id:"1", points:[' +
            '{kind:"partial", atMs:-600, text:"打开日历"},' +
            '{kind:"pause", atMs:-1, quietMs:200},' +
            '{kind:"update", atMs:0, reason:"短停顿", text:"打开日历", version:1},' +
            '{kind:"final", atMs:900, text:"打开日历。", version:1}]});act("tab-4")',
        );
        await until('document.querySelectorAll(".speechPoint").length===4');
        assert(await run('timingText(activeTask).includes("提前提交 · 短停顿")'));
        assert(await run('document.querySelector(".timings [data-step]").viewBox.baseVal.x===-600'));
        await wait(180);
        fs.writeFileSync(result + "-speech.png", (await win.capturePage()).toPNG());
        await run('act("debug")');
      }
      const buttonBounds = (action) =>
        run(`document.querySelector("[data-act=${action}]").getBoundingClientRect().toJSON()`);
      await submit("打开文件");
      await until('activeTask?.id==="2" && !activeTask.running');
      assert.equal(await run("activeTask.reply"), "要打开哪个文件？");
      if (!dev) {
        assert(await run('document.querySelector("#task").innerText.includes("要打开哪个文件？")'));
        await run('act("clear")');
        await wait(180);
      }
      if (!dev) await run('editor.value="你好";editor.dispatchEvent(new Event("input"))');
      const sendBounds = dev ? null : await buttonBounds("submit");
      await submit("你好");
      await until('activeTask?.id==="3" && activeTask.running');
      await wait(280);
      if (separateMenus) {
        assert(await run('document.querySelector(".head [data-act=new]").disabled'));
        const dropdown = await openDropdown(dev ? "perms" : "commands");
        await escapePanel();
        await waitClosed(dropdown);
        assert(!commands.includes("interrupt"), "Esc in a dropdown must not stop the active task");
        assert(await run("activeTask.running"));
      }
      if (!dev) {
        const [width, height] = win.getSize();
        assert.equal(width, report.size[0]);
        assert.ok(height > report.size[1]);
        assert.equal(await run('document.querySelector("#task .question").innerText'), "你好");
        assert(await run('document.querySelector("#task .progress .step").innerText.trim()'));
        assert(await run('editor.offsetHeight > 0 && !!editor.parentElement.querySelector("[data-act=stop]")'));
        const stopBounds = await buttonBounds("stop");
        assert.equal(stopBounds.right, sendBounds.right);
        assert.equal(stopBounds.height, sendBounds.height);
        assert.ok(stopBounds.width > sendBounds.width);
        fs.writeFileSync(result + "-running.png", (await win.capturePage()).toPNG());
        await run(
          'editor.value="下一条草稿";editor.dispatchEvent(new Event("input"));' +
            'editor.dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",bubbles:true}))',
        );
        assert(await run('!document.querySelector("[data-act=submit]")'));
      }
      await run('document.querySelector(".head .title").dispatchEvent(new MouseEvent("dblclick",{bubbles:true}))');
      await until('ui.folded && activeTask.running && !!document.querySelector("[data-act=stop]")');
      report.fold = win.getSize();
      if (separateMenus) assert.equal(report.fold[0], report.size[0]);
      await run('document.querySelector("[data-act=stop]").click()');
      await until('activeTask?.outcome==="stopped"');
      if (!dev) {
        await run('act("fold")');
        assert.equal(await run("editor.value"), "下一条草稿");
        assert(await run('!!document.querySelector("[data-act=submit]")'));
        await run('act("fold")');
      }
      report.stop = true;
      await run('act("fold")');
      if (separateMenus) {
        assert(await run('!document.querySelector(".head [data-act=new]").disabled'));
        await run('document.querySelector(".head [data-act=new]").click()');
      } else await run('act("new")');
      await until("!settings.switching && !activeTask");
      report.newSession = true;
      if (separateMenus) {
        // Exercise the desktop assistant layout without starting a desktop task or entering a real key.
        await run("Object.assign(settings, { asyncAgent: true, manageModels: true, chatOnly: true }); render()");
        await wait(180);
        const dropdown = await openDropdown(dev ? "diagnostics" : "perms");
        await run('receive({type:"passive", active:true})');
        await waitClosed(dropdown);
        await run('receive({type:"passive", active:false}); act("addModel")');
        assert(await run('!element("modelSettings").hidden && !element("modelForm").hidden && element("scope").hidden'));
        assert(await run('element("protocol").disabled && element("protocol").value === "chat_completions"'));
        assert(await run('element("modelHint").textContent.includes("全局键鼠")'));
        await escapePanel();
        assert(await run('element("modelSettings").hidden && !element("scope").hidden'));
        assert(!commands.includes("interrupt"));
        await run("Object.assign(settings, { asyncAgent: false, manageModels: false, chatOnly: false }); render()");
        await escapePanel();
        await wait(100);
        assert(commands.includes("interrupt"), "Esc with no menu must still interrupt");
      }
      // The host can exit with the child window still open.
      if (separateMenus) await openDropdown(dev ? "perms" : "commands");
    } catch (e) {
      report.error = String(e);
      report.text = await run("document.body.innerText.slice(0,300)");
    } finally {
      fs.writeFileSync(result, JSON.stringify(report));
      win.close();
    }
  });
});
require(process.argv[2] + "/dist/main.js");
