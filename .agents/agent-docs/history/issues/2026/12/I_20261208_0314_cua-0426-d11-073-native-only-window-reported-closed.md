---
topics: ["target-binding"]
sources: ["cua_issues:issues/CUA-0426/issue.md"]
---

# [macOS] GIMP 的独立控制台仍存活却被 SDK 报为关闭

原问题号 `CUA-0426`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D11-008、D11-073。

## 现象与触发条件

GIMP 打开隔离 Python 控制台，在 WindowServer 和可读图像确认原窗，向其发送定向粘贴。

旧版两次报告窗口已关闭，但同一窗口仍在且可截图，直接查询 AX 根和焦点不能完成。

attempt-002 归档结果通过，入口 codex_live_sdk，驱动 SHA-256 e18d68a3848e38da70cc7660826da9d49e28ea7cfbdf067e232e5292262db55c，全局许可 true。 原轮控制记录


## 原记录的归因与证据

项目执行。输入范围把 AX 窗口成员缺失解释成 WindowServer 表面生命周期结束。该根不可用仍可独立影响依赖 AX 的键盘路线。


截至原卡更新日 2026-12-08，状态为已结案。处置为已修复。

原件 `cua_issues:issues/CUA-0426/issue.md`。

[同月目录](INDEX.md)
