---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/R200-P001-settings-lookup-scope.zh-CN.md"]
---

# R200-P001 · 系统设置已交付行无法按名称定位

原始问题快照 `R200-P001-settings-lookup-scope.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

发现于 D01-001 起点准备，macOS 26.5.2 arm64 Worker01、SDK 0780473、驱动 dd35f254…d4da。记录为准备阶段问题，模型原任务单独计数。

首次普通读取交付了窗口 0 与编号 33 的 Menu Bar 行。系统报告附属目录无法完整取得，AXError -25202。同会话按名称定位 Menu Bar，返回「this App has no delivered lookup scope」，无输入。读取已交付窗口后，通过观察到的数字 33 找到原行并派发。新会话确认进入 Menu Bar。初步归类为 App 作用域与已交付窗口事实衔接缺口。暂未确认目录未知属于可安全忽略的附属关系，还是仍需保护的独立范围。


来源 `cua_issues:historical/source-records/replay-200-20261108/R200-P001-settings-lookup-scope.zh-CN.md`。

[同月目录](INDEX.md)
