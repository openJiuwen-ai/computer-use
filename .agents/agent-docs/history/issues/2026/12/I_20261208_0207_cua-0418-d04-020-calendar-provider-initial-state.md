---
topics: ["verification"]
sources: ["cua_issues:issues/CUA-0418/issue.md"]
---

# [macOS] Calendar 新建初态沿用 iCloud 账户

原问题号 `CUA-0418`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D04-020。

## 现象与触发条件

为本地导入用例新建 Mac 本地日历，导入前检查应用的实际 provider。

空白处新建命令沿用 iCloud，形成空占位条目，任务未执行。

attempt-001 归档结果初态未成立，入口 codex_live_sdk，驱动 SHA-256 61a1e7c12a03f76b4c4509288f8d3954f3aa8a13c9d3eafe5b60cec02aff2b6b，全局许可 false。 原轮控制记录


## 原记录的归因与证据

执行环境。创建命令继承了当前账户，基准本地 provider 初态尚未建立。


截至原卡更新日 2026-12-08，状态为已结案。处置为非 SDK 原因。

原件 `cua_issues:issues/CUA-0418/issue.md`。

[同月目录](INDEX.md)
