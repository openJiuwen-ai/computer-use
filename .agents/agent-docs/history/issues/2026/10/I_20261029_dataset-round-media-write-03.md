---
topics: ["input-routing"]
relations:
  related: ["I_20261104_src-media-write-03-open-panel-horizontal-scroll"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-93"]
---

# [macOS] 批次复盘 · MEDIA-WRITE-03: Open panel offscreen item click stalls during scrolling

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · observed; attribution pending.

状态依据 · 右侧离屏subtitles.srt元素click因滚动未朝目标移动而停；水平条已0→1、目标可见但未选中/Open禁用。另一次图像坐标选择后才导入。

余项 · 隔离横向滚动准备/进展判断；不能因possible推断click已派发或因字幕任务通过关闭。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-93`。

[相关 · MEDIA-WRITE-03: Open panel offscreen item click stalls…](../11/I_20261104_src-media-write-03-open-panel-horizontal-scroll.md) · [同月目录](INDEX.md)
