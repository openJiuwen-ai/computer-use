---
topics: ["verification", "architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D02-004.md"]
---

# TASK-CONTRACT-D02-004：Finder收藏夹验收依赖不存在的旧plist

原始问题快照 `TASK-CONTRACT-D02-004`。日期 2026-10-29 采用原件引用的最早有日期批次。

## 来源所载现象

状态：确认验证适配问题；本轮已采用行为等价验证，源任务验证说明仍待维护。正式任务本轮通过状态不改。

原任务要求把PinnedTest加到Finder侧栏，并保持原目录存在；verification同时硬编码读取~/Library/Preferences/com.apple.sidebarlists.plist并要求该plist有收藏项。本机独立只读stat确认旧路径不存在，现代实际存储位置未确认。旧内部存储路径不能当作跨版本稳定产品行为合同；不存在不等于收藏操作失败，也不应为验收直接写plist。


来源 `cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D02-004.md`。

[同月目录](INDEX.md)
