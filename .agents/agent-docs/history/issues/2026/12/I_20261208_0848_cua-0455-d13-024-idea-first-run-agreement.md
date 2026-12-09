---
topics: ["verification"]
sources: ["cua_issues:issues/CUA-0455/issue.md"]
---

# [macOS] IDEA 首次协议页阻塞隔离调试夹具初态

原问题号 `CUA-0455`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D13-024。

## 现象与触发条件

使用已验签的 IDEA 2023.3.8 和 JDK 17，打开隔离 Java 调试夹具并建立断点场景。

夹具编译成功，新的 IDE 配置先显示用户协议，尚未进入项目或执行调试。

attempt-001 归档结果初态未成立，入口 codex_live_sdk，驱动 SHA-256 e7df8ff7eb793818d520aa2c0d447e4802e8f17c5c176512f0f943ca341bf940，全局许可 false。 原轮控制记录


## 原记录的归因与证据

执行环境。测试配置缺少已建立的首启状态。归档保留当时协议页与编译证据。


截至原卡更新日 2026-12-08，状态为已结案。处置为非 SDK 原因。

原件 `cua_issues:issues/CUA-0455/issue.md`。

[同月目录](INDEX.md)
