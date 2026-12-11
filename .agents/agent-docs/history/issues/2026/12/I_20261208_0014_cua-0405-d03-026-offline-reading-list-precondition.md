---
topics: ["verification"]
sources: ["cua_issues:issues/CUA-0405/issue.md"]
---

# [macOS] Firefox ESR 的隔离配置缺少退役 Pocket 对应的离线阅读列表

原问题号 `CUA-0405`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D03-026。

## 现象与触发条件

用指定 Firefox ESR 独立配置打开隔离网页，建立可用的离线阅读列表初态。

可读书签及 Save to Pocket 入口，未能建立该阅读列表初态。任务执行尚未开始。

attempt-001 归档结果初态未成立，入口 codex_live_sdk，驱动 SHA-256 6ac171b1db9bc56c80a53e22b802f18e854ca03211763171f5b12125a8d642cd，全局许可 false。 原轮控制记录


## 原记录的归因与证据

应用或平台约束。证据指向历史服务退役与该版本的入口。原题要求应随实际可用功能验收。


截至原卡更新日 2026-12-08，状态为已结案。处置为非 SDK 原因。

原件 `cua_issues:issues/CUA-0405/issue.md`。

[同月目录](INDEX.md)
