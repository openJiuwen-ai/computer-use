# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Display the SDK's read-only preview in the owning JiuwenSwarm conversation."""

import asyncio
import json
import logging
from pathlib import Path

from .preferences import PACKAGE_ID
from .sdk import sdk_module

_LOG = logging.getLogger(__name__)
_PANEL = "computer-use.preview"


def _viewer(url):
    player = sdk_module("computer_use_mcp.preview")
    source = Path(player.__file__).with_name("player.js").read_text(encoding="utf-8")
    # The sandboxed iframe cannot use Document Picture-in-Picture. Bind a
    # video to the SDK canvas, without capturing the browser tab or desktop.
    return (
        """<!doctype html><meta charset="utf-8"><meta name="referrer" content="no-referrer">
<style>body{margin:8px;font:13px system-ui;color:#888}video{position:absolute;width:1px;height:1px;opacity:0}</style>
<div id="status">等待目标窗口 · Waiting for a window</div><main></main><video muted playsinline></video>
<script type="module">"""
        + source
        + """
const container = document.querySelector("main"), video = document.querySelector("video");
const status = document.querySelector("#status");
function stopVideo() {
  if (document.pictureInPictureElement) document.exitPictureInPicture().catch(() => {});
  video.srcObject?.getTracks().forEach(track => track.stop());
  video.srcObject = null;
}
async function expand() {
  if (document.pictureInPictureElement) { stopVideo(); return true; }
  const canvas = container.firstChild.shadowRoot.querySelector("canvas");
  try {
    if (document.pictureInPictureEnabled && canvas.captureStream) {
      video.srcObject = canvas.captureStream(10);
      video.srcObject.getVideoTracks()[0].requestFrame?.();
      canvas.getContext("2d").drawImage(canvas, 0, 0);
      await video.play();
      await video.requestPictureInPicture();
      return true;
    }
  } catch { stopVideo(); }
  status.hidden = false;
  status.textContent = "当前浏览器不支持画中画，可在此处查看实时预览。";
  return false;
}
video.onleavepictureinpicture = stopVideo;
const feed = mediaPreview("""
        + json.dumps(url)
        + """);
const preview = ComputerUsePreview.mount(container, {
  subscribe(receive) {
    const unsubscribe = feed.subscribe(frame => {
      status.hidden = frame.available;
      if (!frame.available) stopVideo();
      receive(frame);
    });
    return () => { stopVideo(); unsubscribe(); };
  }
}, {requestDisplayMode: expand});
window.addEventListener("pagehide", () => preview.dispose(), {once: true});
</script>"""
    )


class ConversationPreview:
    def __init__(self, session_id):
        self.session_id = session_id
        self.stream = self.target = self.ui = None

    async def start(self, session):
        if self.stream is not None:
            return
        try:
            await self._display(session)
        except Exception:  # noqa: BLE001 - a host without preview still provides desktop tools.
            _LOG.warning("Preview unavailable in this client", exc_info=True)

    async def _display(self, session):
        from jiuwenswarm.extensions_v2.assembly import get_webui_runtime
        from jiuwenswarm.extensions_v2.webui.models import RenderNode, RenderStatus, RenderTarget, UiRenderInput

        self.ui = get_webui_runtime()
        if self.ui is None:
            return
        stream = sdk_module("computer_use_mcp.preview.stream").PreviewStream(session.configure_preview)
        try:
            document = _viewer(await stream.local_url())
            target = RenderTarget(self.session_id, "conversation.panel.right", PACKAGE_ID, _PANEL)
            root = RenderNode("Iframe", {"title": {"zh": "电脑操作", "en": "Computer Use"}, "srcDoc": document})
            request = UiRenderInput(target, root, open_when=("subagent:cua_agent", "tool.call:cua_repl"))
            result = await asyncio.wait_for(self.ui.render(request, self.session_id), 2)
            if result and result.status is RenderStatus.DELIVERED:
                self.target = target
                self.stream = session.preview_stream = stream
        finally:
            if self.stream is None:
                await stream.close()

    async def close(self):
        if self.stream is None:
            return
        from jiuwenswarm.extensions_v2.webui.models import RenderMode, UiRenderInput

        try:
            await self.stream.close()
            request = UiRenderInput(self.target, mode=RenderMode.CLEAR)
            await asyncio.wait_for(self.ui.render(request, self.session_id), 2)
        except Exception:  # noqa: BLE001 - a host without preview still provides desktop tools.
            _LOG.warning("Could not dismiss the desktop preview", exc_info=True)
        finally:
            self.stream = None
