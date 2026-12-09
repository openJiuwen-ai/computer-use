---
topics: ["input-routing", "preview"]
relations:
  related: ["I_20261104_src-holdout04-write-01-preview-rectangle-drag"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-83"]
---

# [macOS] 批次复盘 · HOLDOUT04-WRITE-01 Preview 框选拖动未建立

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 待归因，独立holdout轮次尚未结束；暂不用于修复设计。

状态依据 · 启用标记栏和矩形选择已有效，但首次App.drag在窗口准备阶段失败；native notDispatched、cleanup complete，截图无选框。possible包含准备副作用，不能推断鼠标已发。未裁剪/保存，原文件同backup字节。

余项 · 同初态独立Codex拖动对照尚未做；保留原失败且不自动重放，不提前判断SDK根因/系统限制。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-83`。

[相关 · HOLDOUT04-WRITE-01 Preview 框选拖动未建立](../11/I_20261104_src-holdout04-write-01-preview-rectangle-drag.md) · [同月目录](INDEX.md)
