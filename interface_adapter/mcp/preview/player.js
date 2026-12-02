// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
export const frameURI = "computer-use-preview://session/frame";

// Adapt an existing, connected MCP client. Only one read can be in flight per viewer.
export function mcpPreview(client) {
  return {
    subscribe(receive) {
      let disposed = false, timer;
      let sequence = -1;
      async function read() {
        let delay = 125;
        try {
          const result = await client.readResource({uri: frameURI + "?after=" + sequence});
          const state = JSON.parse(result.contents[0].text);
          if (!state.available) delay = 300;
          if (!disposed && state.sequence !== sequence) {
            sequence = state.sequence;
            receive(state);
          }
        } catch {
          if (!disposed) receive({available: false});
          sequence = -1;
          delay = 750;
        }
        if (!disposed) timer = setTimeout(read, delay);
      }
      read();
      return () => { disposed = true; clearTimeout(timer); };
    }
  };
}

export const ComputerUsePreview = {
  mount(container, source, {requestDisplayMode} = {}) {
    const wrapper = document.createElement("div");
    container.append(wrapper);
    const root = wrapper.attachShadow({mode: "open"});
    root.innerHTML = `
      <style>
        :host{display:block;color-scheme:light dark;font:13px system-ui,sans-serif}
        [hidden]{display:none!important}
        section{position:relative;width:100%;margin:0}
        canvas{display:block;width:100%;height:auto;border-radius:12px;outline:1px solid #8885;
          outline-offset:-1px;box-shadow:0 3px 14px #0002}
        nav{position:absolute;right:6px;top:6px;display:flex;align-items:center;gap:4px;
          background:Canvas;color:CanvasText;border:1px solid #8885;border-radius:8px;
          padding:2px 4px;opacity:0;pointer-events:none}
        section:hover nav,section:focus-within nav{opacity:1;pointer-events:auto}
        button{font:inherit;color:inherit;background:transparent;border:0;border-radius:5px;
          min-width:28px;min-height:28px;cursor:pointer}
        button:hover{background:#8883}span{padding-inline:4px}button:focus-visible{outline:2px solid Highlight}
        section{padding-top:36px}nav{top:2px;right:0}
        @media(pointer:coarse){nav{opacity:1;pointer-events:auto}}
      </style>
      <section hidden tabindex="0" aria-label="窗口实时预览">
        <canvas role="img" aria-label="当前目标窗口"></canvas>
        <nav><span></span><button class="expand" aria-label="放大预览" title="放大预览">⤢</button>
        <button class="close" aria-label="关闭预览" title="关闭预览">×</button></nav>
      </section><button class="restore" hidden>显示预览</button>`;
    const find = selector => root.querySelector(selector);
    const panel = find("section"), canvas = find("canvas"), restore = find(".restore");
    let generation, revision = 0, pendingFrame, decoding = false, disposed = false, unsubscribe, floating, expanding = false;
    function clear() {
      ++revision;
      pendingFrame = undefined;
      panel.hidden = true;
      canvas.width = 1;
      canvas.height = 1;
      find("span").textContent = "";
    }
    async function present(frame) {
      if (disposed || !restore.hidden) return;
      if (frame.generation !== generation || !frame.available) clear();
      generation = frame.generation;
      if (!frame.available || !frame.image) return;
      pendingFrame = frame;
      if (decoding) return;
      decoding = true;
      try {
        // Limit decoding to one frame and keep only the newest one waiting.
        // A slower decoder may still display progress within the current target.
        while (pendingFrame) {
          const next = pendingFrame, current = revision;
          pendingFrame = undefined;
          try {
            const bytes = Uint8Array.from(atob(next.image), char => char.charCodeAt(0));
            const bitmap = await createImageBitmap(new Blob([bytes], {type: "image/jpeg"}));
            try {
              if (revision !== current) continue;
              canvas.width = bitmap.width;
              canvas.height = bitmap.height;
              canvas.getContext("2d").drawImage(bitmap, 0, 0);
              find("span").textContent = next.name;
              panel.hidden = false;
            } finally { bitmap.close(); }
          } catch { if (revision === current && !pendingFrame) clear(); }
        }
      } finally { decoding = false; }
    }
    unsubscribe = source.subscribe(present);
    find(".close").onclick = () => { restore.hidden = false; unsubscribe(); clear(); floating?.close(); };
    restore.onclick = () => { restore.hidden = true; unsubscribe = source.subscribe(present); };
    find(".expand").onclick = async () => {
      if (expanding) return;
      expanding = true;
      try {
        if (floating) { floating.close(); return; }
        if (requestDisplayMode && await requestDisplayMode()) return;
        if (disposed || !restore.hidden) return;
        if (!requestDisplayMode && window.documentPictureInPicture) {
          const popup = await window.documentPictureInPicture.requestWindow({
            width: 360, height: Math.round(360 * canvas.height / canvas.width) + 36
          });
          if (disposed || !restore.hidden) { popup.close(); return; }
          floating = popup;
          popup.document.body.style.margin = "0";
          popup.document.body.append(wrapper);
          popup.addEventListener("pagehide", () => {
            floating = undefined;
            if (!disposed) container.append(wrapper);
          }, {once: true});
          return;
        }
        if (document.fullscreenElement === wrapper) await document.exitFullscreen();
        else await wrapper.requestFullscreen();
      } catch { /* The host may restrict floating and fullscreen views. */ }
      finally { expanding = false; }
    };
    return {dispose() { disposed = true; unsubscribe(); clear(); floating?.close(); wrapper.remove(); }};
  }
};

// Read a dedicated stream served by the desktop or by the host's own authenticated proxy.
export function mediaPreview(url, fallback) {
  return {
    subscribe(receive) {
      const abort = new AbortController();
      let unsubscribe, retry;
      async function play() {
        const response = await fetch(url, {signal: abort.signal, credentials: "omit", cache: "no-store",
          referrerPolicy: "no-referrer"});
        if (!response.ok) throw new Error("Preview unavailable");
        const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
        let pending = "";
        try {
          for (;;) {
            const {done, value} = await reader.read();
            if (done) break;
            pending += value;
            let newline;
            while ((newline = pending.indexOf("\n")) >= 0) {
              const line = pending.slice(0, newline);
              pending = pending.slice(newline + 1);
              if (line && !abort.signal.aborted) receive(JSON.parse(line));
            }
          }
        } finally { reader.releaseLock(); }
      }
      async function connect() {
        try { await play(); }
        catch { /* A transport interruption only affects this viewer. */ }
        if (!abort.signal.aborted) {
          receive({available: false});
          if (fallback) unsubscribe = fallback.subscribe(receive);
          else retry = setTimeout(connect, 750);
        }
      }
      connect();
      return () => { abort.abort(); clearTimeout(retry); unsubscribe?.(); };
    }
  };
}
