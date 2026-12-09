---
topics: ["project-evolution"]
relations:
  related: ["I_20261209_src-media-model-01-subtitle-import-playhead"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-86", "cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-12"]
---

# [macOS] 批次复盘 · MEDIA-MODEL-01: Import at end of timeline offsets subtitles

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 当次纠正；恢复后产物通过

状态依据 · 播放头12s时导入字幕实际偏到12–15/16–19/20–23；Undo后回0再导入得到0–3/4–7/8–11。属于操作流程错误，非已证SDK时间算法缺陷。

余项 · 保留首次偏移及恢复成本；任务通过不等于模型流程永久改善。

## 归因审核

类别 · 真实模型误用

现象 · 字幕在12秒播放头导入造成整体偏移

证据结论 · 原12–15等时间已观察；Undo/回0再导入恢复0–3等

当时状态 · 恢复后产物通过

仍待验证 · 不清除首次偏移历史，不归SDK字幕时间算法

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-86`、`cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-12`。

[相关 · MEDIA-MODEL-01: Import at end of timeline offsets subt…](../12/I_20261209_src-media-model-01-subtitle-import-playhead.md) · [同月目录](INDEX.md)
