---
topics: ["build-runtime"]
sources: ["cua_issues:issues/CUA-0451/issue.md"]
---

# [macOS] Fiji 从普通界面启动 3D Viewer 复现 Java3D 与 AWT 锁等待

原问题号 `CUA-0451`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D16-044。

## 现象与触发条件

用同一校准体数据，从 Fiji 普通界面执行已确认的 3D Viewer 命令并观察实际体渲染。

Java3D 渲染线程持有 AWTTreeLock 并等待 AppKit，同时辅助功能线程等待同一把锁。停掉 SDK 跟读或改用无附带观察的显式全局回车仍复现。

attempt-004 归档结果效果待确认，入口 codex_live_sdk，驱动 SHA-256 e7df8ff7eb793818d520aa2c0d447e4802e8f17c5c176512f0f943ca341bf940，全局许可 false。 原轮控制记录


## 原记录的归因与证据

应用或平台约束。原生栈证实应用内锁竞争，触发竞争的辅助功能请求来源尚未证实。


截至原卡更新日 2026-12-08，状态为已结案。处置为已接受的限制。

原件 `cua_issues:issues/CUA-0451/issue.md`。

[同月目录](INDEX.md)
