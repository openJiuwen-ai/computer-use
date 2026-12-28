// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
const { app } = require("electron");
const fs = require("node:fs");
const child = require("node:child_process");
const [root, output, python, script, wav] = process.argv.slice(2);
const report = { partial: false, speaking: false, exposed: false, shown: false, closed: false };
const spawn = child.spawn;
child.spawn = (exe, args, options) => {
  if (exe !== "test-wav-only") return spawn(exe, args, options);
  return spawn(python, ["-I", "-u", "-X", "utf8", script, "--worker", wav], options);
};
app.on("browser-window-created", (_, win) => {
  // Keep the test window separate from an interactive developer panel.
  win.showInactive = () => {};
  win.webContents.once("did-finish-load", async () => {
    const run = (code) => win.webContents.executeJavaScript(code);
    try {
      while (!(await run("settings.configured"))) await new Promise((resolve) => setTimeout(resolve, 50));
      const draft = await run('dev ? "" : "保留手打草稿"');
      if (draft) await run(`editor.value = ${JSON.stringify(draft)}; editor.dispatchEvent(new Event("input"))`);
      await run('document.querySelector("[data-act=mic]").click()');
      let followUpStart;
      for (;;) {
        const state = await run(`({
          ...voiceState, notice: settings.notice, draft: editor.value,
          partial: !!document.querySelector(".transcript")?.innerText,
          question: document.querySelector(".question")?.innerText,
          reply: document.querySelector(".reply")?.innerText
        })`);
        report.partial ||= state.partial;
        report.speaking ||= state.speaking;
        report.shown ||= !!state.question;
        report.exposed ||= !!(state.draft !== draft || state.transcript || state.reply);
        if (!state.preparing && !state.active) {
          report.closed = true;
          report.reply = state.reply;
          report.followUpSeconds = (performance.now() - followUpStart) / 1000;
          if (state.notice) report.error = state.notice;
          break;
        }
        if (state.remaining) followUpStart ??= performance.now();
        else followUpStart = undefined;
        await new Promise((resolve) => setTimeout(resolve, 50));
      }
    } catch (error) {
      report.error = String(error);
    } finally {
      fs.writeFileSync(output, JSON.stringify(report));
      win.close();
    }
  });
});
require(root + "/dist/main.js");
