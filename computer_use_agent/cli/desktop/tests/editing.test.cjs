// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { EditActivity } = require("../dist/editing.js");

test("focus alone needs no wait and actual edits extend the idle period", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  let idle = 0;
  const edit = new EditActivity(() => idle++);
  assert.equal(edit.active, false);
  edit.update(false);
  t.mock.timers.tick(700);
  edit.update(false);
  t.mock.timers.tick(700);
  assert.equal(edit.active, true);
  assert.equal(idle, 0);
  t.mock.timers.tick(250);
  assert.equal(edit.active, false);
  assert.equal(idle, 1);
});

test("IME keeps ownership until commit or blur and an old timer cannot resume another batch", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  let idle = 0;
  const edit = new EditActivity(() => idle++);
  edit.update(false);
  edit.update(true);
  t.mock.timers.tick(2500);
  assert.equal(edit.active, true);
  assert.equal(idle, 0);
  edit.update(false);
  edit.reset();
  t.mock.timers.tick(2000);
  assert.equal(edit.active, false);
  assert.equal(idle, 0);
});

test("yielding a macOS panel relinquishes application focus without activating it again", () => {
  const { yieldPanel } = require("../dist/editing.js");
  const calls = [];
  const win = { blur: () => calls.push("blur"), showInactive: () => calls.push("showInactive") };
  yieldPanel(win, { hide: () => calls.push("yield") });
  assert.deepEqual(calls, ["blur", "yield", "showInactive"]);
});
