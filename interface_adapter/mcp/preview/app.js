// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
// MCP Apps view bridge, shared by inline, floating and fullscreen presentation.
let nextId = 0, availableModes = [], displayMode = "inline", view, observer, ended = false;
const pending = new Map();
function request(method, params) {
  const id = ++nextId;
  return new Promise((resolve, reject) => {
    const timeout = setTimeout(() => { pending.delete(id); reject(new Error("Host timeout")); }, 8000);
    pending.set(id, {resolve, reject, timeout});
    parent.postMessage({jsonrpc:"2.0", id, method, params}, "*");
  });
}
function stop() {
  ended = true;
  observer?.disconnect();
  view?.dispose();
  for (const {reject, timeout} of pending.values()) { clearTimeout(timeout); reject(new Error("View closed")); }
  pending.clear();
}
addEventListener("message", event => {
  const msg = event.data;
  if (event.source !== parent || msg?.jsonrpc !== "2.0") return;
  if (msg.method === "ui/resource-teardown") {
    stop();
    parent.postMessage({jsonrpc:"2.0", id:msg.id, result:{}}, "*");
  } else if (msg.method === "ui/notifications/host-context-changed") {
    availableModes = msg.params.availableDisplayModes ?? availableModes;
    displayMode = msg.params.displayMode ?? displayMode;
  } else if (pending.has(msg.id) && !msg.method) {
    const call = pending.get(msg.id);
    pending.delete(msg.id);
    clearTimeout(call.timeout);
    if (msg.error) call.reject(new Error(msg.error.message));
    else call.resolve(msg.result);
  }
});
addEventListener("pagehide", stop, {once:true});
async function connect() {
  const ready = await request("ui/initialize", {
    protocolVersion:"2026-01-26", appInfo:{name:"Computer Use Preview",version:"1.0.0"},
    appCapabilities:{availableDisplayModes:["inline","pip","fullscreen"]}
  });
  if (ended) return;
  const context = ready.hostContext ?? {};
  availableModes = context.availableDisplayModes ?? [];
  displayMode = context.displayMode ?? "inline";
  parent.postMessage({jsonrpc:"2.0",method:"ui/notifications/initialized",params:{}}, "*");
  const client = {readResource: params => request("resources/read", params)};
  const bridge = mcpPreview(client);
  let source = bridge;
  try {
    const result = await client.readResource({uri: "computer-use-preview://session/source"});
    const {url} = JSON.parse(result.contents[0].text);
    if (url) source = mediaPreview(url, bridge);
  } catch { /* The frame resource remains usable on a bridge with restricted resources. */ }
  if (ended) return;
  view = ComputerUsePreview.mount(document.body, source, {
    async requestDisplayMode() {
      const mode = displayMode === "inline" ? ["pip","fullscreen"].find(m => availableModes.includes(m)) : "inline";
      if (!availableModes.includes(mode)) return false;
      const result = await request("ui/request-display-mode", {mode});
      displayMode = result.mode;
      return true;
    }
  });
  let previous = -1;
  observer = new ResizeObserver(() => {
    const height = Math.ceil(document.body.getBoundingClientRect().height);
    if (height !== previous) {
      previous = height;
      parent.postMessage({jsonrpc:"2.0",method:"ui/notifications/size-changed",params:{height}}, "*");
    }
  });
  observer.observe(document.body);
}
connect().catch(() => {});
