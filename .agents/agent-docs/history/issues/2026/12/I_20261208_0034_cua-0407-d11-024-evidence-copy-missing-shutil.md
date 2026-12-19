---
topics: ["verification"]
sources: ["cua_issues:issues/CUA-0407/issue.md"]
---

# [macOS] Krita 已保存产物时采集器因缺少 shutil 导入报错

原问题号 `CUA-0407`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D11-024。

## 现象与触发条件

在隔离 Krita 工程保存后，让任务采集器复制本批产物并独立验证 Paint 图层。

采集器报 NameError，原尝试一度被登记为 runner_error。真实 KRA 已保存，界面及原文件解析确认最终结果。

attempt-001 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 61a1e7c12a03f76b4c4509288f8d3954f3aa8a13c9d3eafe5b60cec02aff2b6b，全局许可 false。 原轮控制记录


## 原记录的归因与证据

夹具或评分。证据复制代码缺少 shutil 名称绑定，故障位于验收采集。


截至原卡更新日 2026-12-08，状态为已结案。处置为非 SDK 原因。

原件 `cua_issues:issues/CUA-0407/issue.md`。

[同月目录](INDEX.md)
