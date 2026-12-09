---
topics: ["agent-integration", "build-runtime"]
sources: ["cua_issues:issues/CUA-0400/issue.md"]
---

# [macOS] 宿主磁盘不足中断 Blender 与 REAPER 产物写入和证据留存

原问题号 `CUA-0400`。按来源明确的发现时间编入 2026-12-07。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D12-011、D12-038。

## 现象与触发条件

在隔离目录渲染 Blender PNG 或录制、导出 REAPER 音频，同时留存执行证据。

Blender 对照 PNG 截断且采集失败。REAPER 两次低磁盘提示打断录制，另一次导出只能读到 6.037 秒并发生采集异常。

attempt-004 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 6ba167de3b365f193f711e2a1fc85951bcd06ef7cc2194a43481173f987856e3，全局许可 false。 原轮控制记录


## 原记录的归因与证据

执行环境。已核实同一宿主容量不足。操作进度、应用产物与采集器写盘是不同事实。


截至原卡更新日 2026-12-08，状态为已结案。处置为非 SDK 原因。

原件 `cua_issues:issues/CUA-0400/issue.md`。

[同月目录](INDEX.md)
