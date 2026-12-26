---
topics: ["verification"]
sources: ["cua_issues:issues/CUA-0390/issue.md"]
---

# [macOS] Firefox 新隔离配置的首次使用引导挡住默认浏览器设置

原问题号 `CUA-0390`。按来源明确的发现时间编入 2026-12-07。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D01-043。

## 现象与触发条件

在 Firefox ESR 隔离配置读取 General 页的默认浏览器状态，并核对系统处理程序。

一轮新配置先显示使用条款引导，目标 General 页面未建立。较后的隔离配置可读取状态，系统默认处理程序前后相同。

attempt-004 归档结果初态未成立，入口 public_sdk_scripted，驱动 SHA-256 d7b8f77df05698af296e8ecfd47b1af78c0902ddd5006bb7a20e5c3fc651ddb4，全局许可 false。 原轮控制记录


## 原记录的归因与证据

执行环境。实测阻塞发生在首次启动初态，其他轮次的选择失败仍保留在尝试账。


截至原卡更新日 2026-12-08，状态为已结案。处置为非 SDK 原因。

原件 `cua_issues:issues/CUA-0390/issue.md`。

[同月目录](INDEX.md)
