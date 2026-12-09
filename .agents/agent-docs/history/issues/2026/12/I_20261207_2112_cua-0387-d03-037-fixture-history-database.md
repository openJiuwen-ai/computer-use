---
topics: ["verification"]
sources: ["cua_issues:issues/CUA-0387/issue.md"]
---

# [macOS] Chrome 历史夹具在数据库加锁或访问未落盘时未建立初态

原问题号 `CUA-0387`。按来源明确的发现时间编入 2026-12-07。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D03-037。

## 现象与触发条件

为隔离 Chrome 历史查询建立唯一可独立读回的合成访问记录。

早期轮次查不到已准备的合成访问，直接检查数据库有一次 database is locked，随后一轮仍未见落盘，最终在新一轮走通任务。

attempt-004 归档结果运行器错误，入口 public_sdk_scripted，驱动 SHA-256 d7b8f77df05698af296e8ecfd47b1af78c0902ddd5006bb7a20e5c3fc651ddb4，全局许可 false。 原轮控制记录


## 原记录的归因与证据

夹具或评分。证据指向隔离 profile 准备与持久数据可见性，没有原 SDK 操作在合法初态失败的证据。


截至原卡更新日 2026-12-08，状态为已结案。处置为非 SDK 原因。

原件 `cua_issues:issues/CUA-0387/issue.md`。

[同月目录](INDEX.md)
