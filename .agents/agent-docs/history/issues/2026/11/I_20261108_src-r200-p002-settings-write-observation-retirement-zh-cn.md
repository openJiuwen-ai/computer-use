---
topics: ["input-routing", "window-observation", "performance"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/R200-P002-settings-write-observation-retirement.zh-CN.md"]
---

# R200-P002 · 系统设置行点击后的观察超时退休会话

原始问题快照 `R200-P002-settings-write-observation-retirement.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

发现于 D01-001 起点准备，macOS 26.5.2 arm64 Worker01、SDK 0780473、驱动 dd35f254…d4da。

窗口 0 的明确 Menu Bar 行点击已返回 dispatched。随后附带观察在 4997 ms 后超时，750 ms 清理期内未得到终态，观察失效。同一次代码后续 read 被告知原生会话已经退休。新的独立只读会话确认已进入 Menu Bar，原操作未重放。仅凭公共回执无法判断原生查询挂起的位置，或它能否安全与输入会话隔离。


来源 `cua_issues:historical/source-records/replay-200-20261108/R200-P002-settings-write-observation-retirement.zh-CN.md`。

[同月目录](INDEX.md)
