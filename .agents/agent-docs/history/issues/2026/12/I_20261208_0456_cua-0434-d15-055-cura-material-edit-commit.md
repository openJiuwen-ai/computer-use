---
topics: ["window-observation"]
sources: ["cua_issues:issues/CUA-0434/issue.md"]
---

# [macOS] Cura 材料重量字段 AXValue 读回已更新但离开后恢复旧值

原问题号 `CUA-0434`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D15-055。

## 现象与触发条件

在 Cura 隔离材料设置把重量改为 1000 g，再切换页面并读回配置。

SDK 原编辑返回 verified，字段短时显示 1000，切页后实际持久值仍为 0。真正聚焦后定向键入并离开字段，配置持久为 1000 g。

attempt-001 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 a8c3cd24a9fb254704bea406bf0d28fd52f3eb3c207ffdb892fe69e59cae8256，全局许可 false。 原轮控制记录


## 原记录的归因与证据

项目执行。现有的值路径核对了 AXValue，未履行对应编辑机制的实际提交事件。

P3。已确认项目机制使原本可完成的操作需要替代路线、额外步骤或候选修复。


截至原卡更新日 2026-12-08，状态为已结案。处置为已修复。

原件 `cua_issues:issues/CUA-0434/issue.md`。

[同月目录](INDEX.md)
