// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
// Run with node --test tests/unit_tests/browser_extension_lifetime.test.cjs
const {test} = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const path = require("node:path");
const {readFileSync} = require("node:fs");
const {randomUUID} = require("node:crypto");
const source = readFileSync(path.resolve(__dirname,
  "../../browser_adapter/extension/assets/worker.js"), "utf8");
const home = "https://www.python.org/";
const later = () => new Promise(resolve=>setImmediate(resolve));
function fixture(remember=true) {
  const event = () => ({addListener(fn){this.fire=fn;}});
  const out = [], released = [], closed = [];
  const port = {onDisconnect:event(), onMessage:event(), postMessage:msg=>out.push(msg.payload)};
  const page = {id:42, url:"about:blank"};
  const chrome = {
    storage:{local:{get:async()=>({sites:{},all:remember})}},
    runtime:{connectNative:()=>port, getURL:s=>s, onStartup:event(), onMessage:event(), onInstalled:event()},
    windows:{onRemoved:event(), create:async({url})=>{page.dialog=url; return {id:7};}, remove:async id=>closed.push(id)},
    debugger:{onEvent:event(), onDetach:event(), attach:async()=>{}, detach:async s=>released.push(s.tabId),
              sendCommand:async()=>({})},
    tabs:{get:async()=>page, query:async()=>[], create:async({active})=>Object.assign(page,{active}), onUpdated:event(), onRemoved:event()},
    alarms:{onAlarm:event(), create(){}},
  };
  const context = {chrome, URL, clearTimeout, setTimeout, performance, crypto:{randomUUID}};
  vm.runInNewContext(source,context);
  const send = async (method, params={}, sessionId=undefined) => {
    port.onMessage.fire({task:"a", payload:{method,id:1, params, sessionId}});
    await later();
    return out.at(-1)?.result;
  };
  const open = async (ttl=30) => {
    port.onMessage.fire({task:"a", payload:{method:"Bridge.open",domain:"python.org",home,ttl}});
    await later();
  };
  const navigate = async () => {
    await open();
    const {targetId} = await send("Target.createTarget");
    const {sessionId} = await send("Target.attachToTarget",{targetId});
    await send("Page.navigate",{url:home},sessionId);
    assert.equal(out.at(-1)?.error,undefined);
    return sessionId;
  };
  const update = patch => chrome.tabs.onUpdated.fire(page.id,patch,Object.assign(page,patch));
  return {out, released, closed, open, chrome, navigate, update, page, send};
}
test("stop during consent returns one denial and dismisses the prompt", async () => {
  const f = fixture(false);
  await f.open();
  f.chrome.runtime.onMessage.fire({action:"stop"}, {url:"manage.html"}, ()=>{});
  await later();
  assert.equal(f.out.length,1);
  assert.equal(f.out[0].approved,false);
  assert.deepEqual(f.closed,[7]);
});
test("consent timeout denies an unanswered prompt", async () => {
  const f = fixture(false);
  await f.open(0.01);
  await new Promise(resolve=>setTimeout(resolve,35));
  assert.equal(f.out.length,1);
  assert.equal(f.out[0].approved,false);
  assert.deepEqual(f.closed,[7]);
});
test("initial blank, pending home, and same-site redirects stay live until external navigation", async () => {
  const f = fixture();
  await f.navigate();
  f.update({pendingUrl:home});
  f.update({url:home,pendingUrl:"https://docs.python.org/"});
  f.update({url:"https://docs.python.org/",pendingUrl:""});
  assert.deepEqual(f.released,[]);
  f.update({pendingUrl:"https://other.example/"});
  assert.deepEqual(f.released,[42]);
  assert.equal(f.out.at(-1).method,"Bridge.stopped");
});
test("drop a reply after leaving scope even if no tabs event has arrived", async () => {
  const f = fixture();
  const sessionId = await f.navigate();
  f.update({url:home});
  f.chrome.debugger.sendCommand=async()=>{
    f.page.url="https://other.example/";
    return {content:"out of scope"};
  };
  await f.send("Page.getFrameTree",{},sessionId);
  assert.equal(f.out.at(-1).method,"Bridge.stopped");
  assert.deepEqual(f.released,[42]);
});
test("close a task once on tab removal", async () => {
  const f = fixture();
  await f.navigate();
  f.chrome.tabs.onRemoved.fire(42);
  f.chrome.tabs.onRemoved.fire(42);
  assert.deepEqual(f.released,[42]);
  assert.equal(f.out.at(-1).method,"Bridge.stopped");
});
test("a missing JS object during navigation is not a detached tab", async () => {
  const f = fixture();
  const id = await f.navigate();
  f.update({url:home});
  f.chrome.debugger.sendCommand = async()=>{throw Error("previous context contents");};
  await f.send("Runtime.releaseObject", {objectId:"old"},id);
  assert.equal(f.out.at(-1).error.code, -32000);
  assert.ok(!JSON.stringify(f.out).includes("previous context"));
  assert.equal((await f.send("Target.getTargetInfo",{},id)).targetInfo.url,home);
  f.chrome.tabs.onRemoved.fire(42);
});

test("foreground is opt-in for an individual visit only", async () => {
  for (const display of [true,false]) {
    const f = fixture(false);
    await f.open();
    f.chrome.runtime.onMessage.fire({action:"choose",mode:"once",present:display},
                                    {url:f.page.dialog},()=>{});
    await later();
    await f.send("Target.createTarget");
    assert.equal(f.page.active, display);
    f.chrome.tabs.onRemoved.fire(42);
  }
});
