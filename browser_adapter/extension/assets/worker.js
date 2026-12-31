// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
// The native host provides framing only. The extension is the user-facing authorization boundary.
const hostName = "com.openjiuwen.cua";
const methods = new Set([
  "Accessibility.getFullAXTree", "Accessibility.getPartialAXTree", "Accessibility.queryAXTree",
  "DOM.describeNode", "DOM.focus", "DOM.getBoxModel", "DOM.getDocument", "DOM.getNodeForLocation",
  "DOM.querySelectorAll", "DOM.resolveNode", "DOM.scrollIntoViewIfNeeded",
  "Emulation.setFocusEmulationEnabled", "Input.dispatchKeyEvent", "Input.dispatchMouseEvent",
  "Input.insertText", "Page.addScriptToEvaluateOnNewDocument", "Page.captureScreenshot",
  "Page.createIsolatedWorld", "Page.enable", "Page.getFrameTree", "Page.navigate", "Runtime.addBinding",
  "Runtime.callFunctionOn", "Runtime.enable", "Runtime.evaluate", "Runtime.releaseObject"
]);
let port, task, pending;
let chain = Promise.resolve();
const states = new Map();
class CommandFailed extends Error {}
function send(t, payload) {
  if (t && t === task && port && !t.closed) port.postMessage({task:t.id, payload});
}
function inScope(t, raw) {
  try {
    const url = new URL(raw);
    return url.protocol === "https:" && !url.port && !url.username && !url.password &&
      (url.hostname === t.domain || url.hostname.endsWith("." + t.domain));
  } catch { return false; }
}
async function closeTask(t) {
  if (!t || t.closed) return;
  // Stop the SDK even while it is waiting on an in-flight browser command.
  send(t, t.approved ? {method:"Bridge.stopped"} : {approved:false});
  t.closed = true;
  clearTimeout(t.timeout);
  if (pending?.task === t) pending.answer("deny");
  if (task === t) task = undefined;
  for (const state of t.tabs.values()) {
    states.delete(state.tabId);
    if (state.attached) await chrome.debugger.detach({tabId:state.tabId}).catch(()=>{});
  }
  t.tabs.clear(); // Leave user tabs and task results open.
}
function live(t) {
  if (task !== t || t.closed) return false;
  if (performance.now() < t.deadline) return true;
  void closeTask(t);
  return false;
}
async function decide(t) {
  const config = await chrome.storage.local.get({sites:{}, all:false});
  if (!live(t) || config.sites[t.domain] === "deny") return false;
  if (config.all || config.sites[t.domain] === "site") return true;
  const nonce = crypto.randomUUID();
  const choice = await new Promise(resolve => {
    const timer = setTimeout(()=>answer("deny"), 55000);
    function answer(mode) {
      if (pending?.nonce !== nonce) return;
      clearTimeout(timer);
      const id = pending.windowId;
      pending = undefined;
      if (id != null) chrome.windows.remove(id).catch(()=>{});
      resolve(mode);
    }
    pending = {task:t, nonce, answer};
    chrome.windows.create({type:"popup", url:chrome.runtime.getURL("consent.html#" + nonce),
                           width:480, height:580, focused:true}).then(w => {
      if (pending?.nonce === nonce) pending.windowId = w.id;
      else chrome.windows.remove(w.id).catch(()=>{});
    }).catch(()=>answer("deny"));
  });
  if (!live(t) || !["once", "site", "all"].includes(choice)) return false;
  if (choice === "site") {
    config.sites[t.domain] = "site";
    await chrome.storage.local.set({sites:config.sites});
  }
  if (choice === "all") await chrome.storage.local.set({all:true});
  return true;
}
chrome.windows.onRemoved.addListener(id=>{if (pending?.windowId === id) pending.answer("deny");});
chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (sender.id !== chrome.runtime.id) return;
  if (pending && sender.url === chrome.runtime.getURL("consent.html#" + pending.nonce)) {
    if (msg.action === "details") reply({domain:pending.task.domain});
    if (msg.action === "choose") {
      // A website permission never remembers permission to take the foreground.
      pending.task.present = msg.present === true;
      pending.answer(msg.mode);
      reply(true);
    }
  } else if (sender.url === chrome.runtime.getURL("manage.html")) {
    if (msg.action === "state") reply({site:task?.domain || "", connected:Boolean(port)});
    if (msg.action === "stop") {closeTask(task); reply(true);}
    if (msg.action === "connect") {connect(); reply(true);}
  }
});
// Only a new, task-created tab may still be at its initial blank document.
function withinSite(s, tab) {
  const initial = !s.reused && !s.committed;
  const valid = url => (initial && (!url || url === "about:blank")) || inScope(s.task,url);
  if (tab.incognito || !valid(tab.url) || (tab.pendingUrl && !valid(tab.pendingUrl))) {
    void closeTask(s.task);
    return false;
  }
  if (inScope(s.task,tab.url)) s.committed = true;
  return live(s.task);
}
chrome.tabs.onUpdated.addListener((tabId, change, tab) => {
  const s = states.get(tabId);
  if (s) withinSite(s,tab);
});
chrome.tabs.onRemoved.addListener(tabId => {
  const s = states.get(tabId);
  if (s) void closeTask(s.task);
});
function relay(source, method, params) {
  const s = states.get(source.tabId);
  if (s?.attached && !source.sessionId && live(s.task)) send(s.task, {method,params,sessionId:s.id});
}
chrome.debugger.onEvent.addListener((source, method, params)=>{
  if (["Runtime.bindingCalled","Page.windowOpen"].includes(method)) relay(source,method,params);
});
chrome.debugger.onDetach.addListener(source=>{
  const s = states.get(source.tabId);
  if (!s) return;
  relay(source, "Target.detachedFromTarget", {sessionId:s.id});
  s.attached = false;
  s.lost = true;
  void closeTask(s.task);
});
async function target(t) {
  const found = await chrome.tabs.query({url:t.home, currentWindow:true});
  const matches = found.filter(tab=>!tab.incognito && tab.url === t.home && !tab.pendingUrl && !tab.discarded);
  const prior = matches.find(tab=>tab.active) || (matches.length === 1 ? matches[0] : null);
  if (!live(t)) throw Error();
  const tab = prior || await chrome.tabs.create({url:"about:blank",active:t.present === true});
  if (prior && !tab.active && t.present) await chrome.tabs.update(tab.id,{active:true});
  if (tab.incognito || !live(t)) throw Error();
  const id = crypto.randomUUID();
  const state = {task:t, id, tabId:tab.id, reused:!!prior, attached:false, lost:false};
  states.set(tab.id,state);
  t.tabs.set(id,state);
  return {targetId:id, reused:!!prior};
}
async function dispatch(t, r) {
  if (!t.approved || !live(t)) throw Error();
  if (r.method === "Target.createTarget" && !r.sessionId && !t.tabs.size) return target(t);
  const s = t.tabs.get(r.sessionId || r.params?.targetId);
  if (!s || s.lost) throw Error();
  const debuggee = {tabId:s.tabId};
  let tab = await chrome.tabs.get(s.tabId);
  // A navigate acknowledgement precedes tab commit. Wait only for our own blank page and
  // never allow another write or evaluation until the approved destination is committed.
  for (let i=0; r.method === "Page.getFrameTree" && s.navigated && tab.url === "about:blank" &&
       (!tab.pendingUrl || inScope(t,tab.pendingUrl)) && i<100 && !t.closed; i++) {
    await new Promise(resolve=>setTimeout(resolve,40));
    tab=await chrome.tabs.get(s.tabId);
  }
  const blank = !s.reused && !s.navigated && tab.url === "about:blank";
  if (!withinSite(s,tab) || (!blank && !inScope(t,tab.url))) throw Error();
  if (r.method === "Target.attachToTarget" && !s.attached) {
    await chrome.debugger.attach(debuggee, "1.3");
    s.attached = true;
    if (!live(t)) {await chrome.debugger.detach(debuggee).catch(()=>{}); throw Error();}
    if (!withinSite(s,await chrome.tabs.get(s.tabId))) throw Error();
    return {sessionId:s.id};
  }
  if (!s.attached || r.sessionId !== s.id) throw Error();
  if (r.method === "Target.getTargetInfo") {
    return {targetInfo:{targetId:s.id, type:"page", browserContextId:t.id, url:tab.url, title:tab.title || ""}};
  }
  if (!methods.has(r.method)) throw Error();
  if (r.method === "Page.navigate") {
    if (r.params.url !== t.home || Object.keys(r.params).length !== 1) throw Error();
    s.navigated = true;
  }
  if (!live(t)) throw Error();
  let result;
  try {
    result = await chrome.debugger.sendCommand(debuggee,r.method,r.params);
  } catch {
    // A document can disappear between input release and disposal of its JS handle.
    // Preserve transport identity only if the attachment and top-level site still match.
    if (!s.attached || !live(t) || !withinSite(s,await chrome.tabs.get(s.tabId))) throw Error();
    throw new CommandFailed();
  }
  if (!withinSite(s,await chrome.tabs.get(s.tabId))) throw Error();
  return result || {};
}
async function accept(conn, {task:id,payload:r}) {
  if (port !== conn) return;
  if (r.method === "Bridge.open") {
    await closeTask(task);
    const t = {id,domain:r.domain,home:r.home,tabs:new Map(),approved:false};
    task = t;
    if (!Number.isFinite(r.ttl) || r.ttl <= 0 || !/^[a-z0-9-]+(?:\.[a-z0-9-]+)+$/.test(t.domain) ||
        !["https://"+t.domain+"/","https://www."+t.domain+"/"].includes(t.home)) {
      await closeTask(t); return;
    }
    const duration = Math.min(1800,r.ttl)*1000;
    t.deadline = performance.now()+duration;
    t.timeout=setTimeout(()=>closeTask(t),duration);
    try {t.approved = await decide(t);} catch {t.approved = false;}
    if (!t.approved) await closeTask(t);
    else if (live(t)) send(t,{approved:true});
    return;
  }
  const t = task;
  if (!t || t.id !== id) return;
  const response = {id:r.id, sessionId:r.sessionId};
  try {response.result = await dispatch(t,r);}
  catch (error) {
    response.error = error instanceof CommandFailed
      ? {code:-32000,message:"Browser command failed"}
      : {code:-32001,message:"Extension tab no longer available"};
  }
  send(t,response);
}
function connect() {
  if (port) return;
  // Windows Edge also searches Chrome's native-host registry. Reject the wrong unpacked package.
  if (typeof navigator !== "undefined") {
    const edge = navigator.userAgentData?.brands?.some(b=>b.brand === "Microsoft Edge")
      || /\bEdg\//.test(navigator.userAgent);
    if (edge !== hostName.endsWith(".msedge")) return;
  }
  const conn=chrome.runtime.connectNative(hostName);
  port=conn;
  conn.onDisconnect.addListener(()=>{
    void chrome.runtime.lastError;
    if (port === conn) {port=undefined; closeTask(task);}
  });
  conn.onMessage.addListener(msg=>{
    if (msg.payload.method === "Bridge.close") {
      if (task?.id === msg.task) closeTask(task);
      return;
    }
    chain=chain.then(()=>accept(conn,msg)).catch(()=>closeTask(task));
  });
}
chrome.alarms.onAlarm.addListener(connect);
chrome.alarms.create("check-native",{periodInMinutes:1});
chrome.runtime.onStartup.addListener(connect);
chrome.runtime.onInstalled.addListener(connect);
connect();
