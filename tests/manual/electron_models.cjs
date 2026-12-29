// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
const { app, nativeTheme } = require("electron");
const fs = require("node:fs");
const assert = require("node:assert/strict");
const [, , root, result, httpPort, wsPort] = process.argv;
const http = `http://127.0.0.1:${httpPort}/v1`;
const ws = `ws://127.0.0.1:${wsPort}/v1/realtime`;
const restart = process.argv.includes("--dev");
const assistant = process.argv.includes("--test-assistant");
const shared = process.argv.includes("--test-shared");
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

function luminance(color) {
  const rgb = color.match(/^rgb\((\d+), (\d+), (\d+)\)$/);
  assert(rgb, "dropdown colors must be opaque: " + color);
  const [r, g, b] = rgb.slice(1).map(channel => {
    const c = Number(channel) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

app.on("browser-window-created", (_, win) => {
  if (win.getParentWindow()) return;
  win.webContents.once("did-finish-load", async () => {
    const run = script => win.webContents.executeJavaScript(script);
    const until = async (predicate, name) => {
      for (let i = 0; i < 250; i++) {
        if (await predicate()) return;
        await wait(80);
      }
      throw Error("Timed out waiting for " + name);
    };
    const expect = script => until(() => run(script), script);
    const click = action => run(`document.querySelector('[data-act="${action}"]').click()`);
    const fill = (id, value) => run(`{
      const field = document.getElementById("${id}");
      field.value = ${JSON.stringify(value)};
      field.dispatchEvent(new Event(field.tagName === "SELECT" ? "change" : "input", {bubbles: true}));
    }`);
    const capture = async name => {
      await wait(220);
      assert(await run("rootPanel.scrollWidth <= rootPanel.clientWidth"), "panel overflows");
      if (name === "welcome" || name === "workspace") {
        assert(await run(`[...document.querySelectorAll("#modelForm select:enabled")].filter(s => s.checkVisibility()).every(select => {
          const field = select.getBoundingClientRect();
          const arrow = select.nextElementSibling?.getBoundingClientRect();
          if (!arrow || field.right - arrow.right < 7) return false;
          const mid = (arrow.top + arrow.bottom) / 2;
          return Math.abs(mid - (field.top + field.bottom) / 2) <= 1 &&
            document.elementFromPoint(arrow.left + arrow.width / 2, mid) === select;
        })`), "dropdown arrows must be inset, centered and clickable");
        const options = await run(`[...document.querySelectorAll("#modelForm option:not([hidden])")]
          .filter(option => option.parentElement.checkVisibility()).map(option => {
            const style = getComputedStyle(option);
            return [option.text, style.color, style.backgroundColor];
          })`);
        assert(options.length > 0);
        for (const [text, ink, background] of options) {
          const [dark, light] = [luminance(ink), luminance(background)].sort((a, b) => a - b);
          assert((light + 0.05) / (dark + 0.05) >= 4.5, text + " lacks contrast in " + nativeTheme.themeSource);
        }
      }
      fs.writeFileSync(result + "-" + name + ".png", (await win.capturePage()).toPNG());
    };
    const choose = async action => {
      const separate = await run("!!bridge.dropdown");
      const menuClick = async id => {
        const selector = `#menu [data-act="${id}"]`;
        await until(async () => {
          const menu = separate ? win.getChildWindows().find(child => child.isVisible()) : win;
          if (!menu) return false;
          return menu.webContents.executeJavaScript(`(() => {
            const button = document.querySelector('${selector}');
            if (!button || button.disabled) return false;
            button.click();
            return true;
          })()`);
        }, id);
      };
      await click(restart ? "model" : "commands");
      if (!restart) await menuClick("model");
      await menuClick(action);
    };
    const probe = async () => {
      await click("testModel");
      await expect('!settings.switching && element("modelStatus").innerText.includes("连接成功")');
    };
    const save = async name => {
      await click("saveModel");
      await expect(`!settings.switching && !modelSetup.page && settings.current.label === "${name}"`);
      assert(await run('!element("apiKey").value && settings.configured'));
    };
    try {
      await expect("settings.manageModels");
      assert.equal(await run("settings.asyncAgent"), assistant);
      if (!restart) {
        await expect('!element("modelSettings").hidden && !element("modelForm").hidden');
        assert.equal(await run('element("protocol").disabled'), assistant);
        assert(await run("settings.models.length === 0 && !settings.configured"));
        nativeTheme.themeSource = "light";
        await capture("welcome");
        await click("saveModel");
        assert(await run('!!element("modelStatus").innerText && !settings.switching'));
        await fill("baseUrl", http);
        await fill("modelName", "chat-one");
        await fill("modelLabel", "办公助手");
        await fill("apiKey", "sample-key");
        await probe();
        await capture("tested");
        await save("办公助手");
      }
      if (assistant || shared) {
        assert(await run('settings.configured && settings.current.hasKey && !modelSetup.page'));
        assert.equal(await run("settings.current.label"), shared ? "桌面助手" : "办公助手");
        assert(await run('!JSON.stringify(settings.models).includes("sample-key")'));
        await choose("manageModels");
        await expect('modelSetup.page === "list"');
        await click("edit-0");
        assert.equal(await run('element("baseUrl").value'), http);
        assert.equal(await run('element("modelName").value'), "chat-one");
        assert.equal(await run('element("protocol").value'), "chat_completions");
        assert.equal(await run('element("protocol").disabled'), assistant);
        assert.equal(await run('element("apiKey").value'), "");
        const hint = () => run('element("apiKey").placeholder');
        assert.match(await hint(), /留空沿用/);
        await fill("baseUrl", http + "/changed");
        assert.match(await hint(), /新密钥.*清除/);
        await click("testModel");
        assert(await run('!settings.switching && element("modelStatus").innerText.includes("地址已更改")'));
        await run('element("clearKey").click()');
        assert.match(await hint(), /保存后清除/);
        await fill("baseUrl", http);
        assert.match(await hint(), /留空沿用/);
        if (restart) {
          await probe();
          const label = shared ? "共享助手" : "桌面助手";
          await fill("modelLabel", label);
          await save(label);
        } else {
          await click("cancelModel");
          await click("cancelModel");
          await expect('!modelSetup.page');
        }
      } else if (!restart) {
        await run('editor.value="只回复 DONE";editor.dispatchEvent(new Event("input"))');
        await click("submit");
        await expect("activeTask && !activeTask.running");
        await choose("addModel");
        await expect('modelSetup.page === "form"');
        await fill("protocol", "realtime");
        await fill("provider", "dashscope");
        await fill("workspaceId", "example");
        assert(await run('element("baseUrl").value.includes("example.cn-beijing")'));
        nativeTheme.themeSource = "dark";
        await capture("workspace");
        await fill("baseUrl", ws);
        await fill("modelName", "dash-voice");
        await fill("apiKey", "dash-test-key");
        await probe();
        await fill("provider", "openai");
        assert(await run('element("apiKey").value === ""'));
        await fill("baseUrl", ws);
        await fill("modelName", "live-one");
        await fill("modelLabel", "实时语音");
        await probe();
        await save("实时语音");
        assert(await run("isRealtime()"));
        await choose("manageModels");
        await expect('modelSetup.page === "list"');
        await click("default-1");
        await expect("settings.defaultModel === settings.current.id");
        await capture("models");
      } else {
        assert(await run('!modelSetup.page && isRealtime() && settings.current.label === "实时语音"'));
        await choose("manageModels");
        await expect('modelSetup.page === "list"');
        await click("edit-0");
        assert(await run('element("apiKey").value === "" && element("modelName").value === "chat-one"'));
        await fill("protocol", "responses");
        await fill("modelLabel", "日常问答");
        await save("日常问答");
        assert(await run('settings.current.protocol === "responses" && !isRealtime()'));
        await choose("model-1");
        await expect("isRealtime()");
        await choose("model-0");
        await expect("!isRealtime()");
        await choose("manageModels");
        await expect('modelSetup.page === "list"');
        await click("delete-1");
        await click("confirmDelete-1");
        await expect("settings.models.length === 1 && settings.current.id === settings.defaultModel");
        await click("cancelModel");
        await expect("!modelSetup.page");
      }
      fs.writeFileSync(result, JSON.stringify({ok: true}));
    } catch (error) {
      const status = await run('element("modelStatus").innerText');
      fs.writeFileSync(result, JSON.stringify({error: error.stack, status}));
    } finally {
      win.close();
    }
  });
});
require(root + "/dist/main.js");
