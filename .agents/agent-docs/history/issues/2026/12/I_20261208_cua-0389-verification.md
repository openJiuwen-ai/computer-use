---
topics: ["input-routing", "foreground", "verification"]
relations:
  verifies: ["I_20261207_2121_cua-0389-d13-001-first-run-welcome-interrupts-multicursor"]
sources: ["cua_issues:issues/CUA-0389/verification.md"]
---

# [macOS] VS Code 首启引导在多光标输入中夺走编辑焦点 · 复验

CUA-0389 的复验。编目日期 2026-12-08 采用来源标明的日期。

2026-12-08 复核原批夹具和产物，归因为隔离配置首启时序。首启欢迎面板使活动编辑器改变。在已建立同一多光标初态的轮次，普通输入完成七处替换，独立校验源码完全一致且语法通过。历史 partial 保留，运行任务前先确认欢迎流程结束。

复核沿用原轮产品与证据。后续运行仍按当前源码和驱动版本独立记录。

tasks/D13-001/attempt-003/control/attempt.json

来源 `cua_issues:issues/CUA-0389/verification.md`。

[复验对象 · \[macOS\] VS Code 首启引导在多光标输入中夺走编辑焦点](I_20261207_2121_cua-0389-d13-001-first-run-welcome-interrupts-multicursor.md) · [同月目录](INDEX.md)
