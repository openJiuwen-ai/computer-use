---
topics: ["build-runtime"]
sources: ["cua_issues:issues/CUA-0429/issue.md"]
---

# [macOS] Kdenlive 24.08.3 插入素材时应用崩溃

原问题号 `CUA-0429`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D12-026。

## 现象与触发条件

加载 640×360、25 fps 的隔离项目，用原时间线分别尝试拖入或键盘插入相同素材。

两条路线分别导致 SIGSEGV，采样栈落在画面呈现与对象释放。时间线初态未建成。

attempt-004 归档结果初态未成立，入口 codex_live_sdk，驱动 SHA-256 8e7fd55f7a66d417b9488130a87c56b5412c3eb964b348ab50e7164de584a7f4，全局许可 false。 原轮控制记录


## 原记录的归因与证据

应用或平台约束。崩溃来自应用原生过程，两个栈是否共享应用根因待识别。


截至原卡更新日 2026-12-08，状态为已结案。处置为非 SDK 原因。

原件 `cua_issues:issues/CUA-0429/issue.md`。

[同月目录](INDEX.md)
