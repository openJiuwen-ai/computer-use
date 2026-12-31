// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
// Worker start-up only. The wrong browser must not fall back to a different product's host.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const path = require("node:path");
const { readFileSync } = require("node:fs");
const source = readFileSync(path.resolve(__dirname, "../../browser_adapter/extension/assets/worker.js"), "utf8");

function connections(host, navigator) {
  const calls = [];
  const event = {addListener(){}};
  const chrome = {
    runtime:{
      onStartup:event, onInstalled:event, onMessage:event,
      connectNative(name) {calls.push(name); return {onDisconnect:event, onMessage:event};}
    },
    alarms:{onAlarm:event, create(){}}, tabs:{onUpdated:event, onRemoved:event},
    debugger:{onEvent:event, onDetach:event}, windows:{onRemoved:event}
  };
  const worker = source.replace('const hostName = "com.openjiuwen.cua";', 'const hostName = "' + host + '";');
  vm.runInNewContext(worker, {chrome, navigator});
  return calls;
}

for (const [name, navigator, suffix] of [
  ["Chrome", {userAgent:"Chrome/145.0 Safari/537.36"}, ""],
  ["Edge branded", {userAgentData:{brands:[{brand:"Microsoft Edge"}]}}, ".msedge"],
  ["Edge UA", {userAgent:"Chrome/145.0 Safari/537.36 Edg/145.0"}, ".msedge"]
]) {
  test(name + " can only start its registered production host", ()=>{
    const own = "com.openjiuwen.cua" + suffix;
    const wrong = "com.openjiuwen.cua" + (suffix ? "" : ".msedge");
    assert.deepEqual(connections(own, navigator), [own]);
    assert.deepEqual(connections(wrong, navigator), []);
  });
}
