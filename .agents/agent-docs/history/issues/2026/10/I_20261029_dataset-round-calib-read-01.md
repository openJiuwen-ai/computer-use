---
topics: ["target-binding"]
relations:
  related: ["I_20261104_src-calib-read-01-finder-rename-stale"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-12"]
---

# [macOS] 批次复盘 · Finder 新建文件夹命名窗口失效

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 待归因。D02-001 创建文件夹后，读取到的命名窗口在后续元素获取时已失效或读取提示 stale_target；重读确认文件夹仍为未命名后，使用 Return 重新进入命名。三次创建中观察到此现象。证据：runs/2026-10-28-macos-calibration-01/logs/project-mcp/mcp-transport-36564.jsonl。

状态依据 · 命名字段曾作为附属 surface 发布，完整目录随后不含该身份并退休；Documents 根仍在，旧引用拒绝，Return/新引用恢复。

余项 · 未知字段是否销毁或仍归原窗；不放宽退休保护，不按名称改绑。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-12`。

[相关 · CALIB-READ-01 Finder 新建文件夹命名窗口失效](../11/I_20261104_src-calib-read-01-finder-rename-stale.md) · [同月目录](INDEX.md)
