---
topics: ["target-binding", "foreground"]
relations:
  related: ["I_20261209_src-holdout-write-03-background-app-key-context"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-80", "cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#formal_round_fixes-5"]
---

# [macOS] 批次复盘 · HOLDOUT-WRITE-03: 固定后台App根窗口的首次快捷键在公共接收者选择前被挡住

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 已验证解决（D13-008单次后台App快捷键实机验收，2026-10-28）。原始拒绝、补救和修复前证据保留；见文末独立实机核查。与 HOLDOUT-STATE-01（保存后未出现预期冲突）及 HOLDOUT-READ-02（观察展示超限）分别追踪。

状态依据 · 固定后台B根与明确非模态附属窗不再被全局目录不完整一概挡住；候选在A前台/B后台时，无click/focus补救，一次B Cmd+S保存clean3，global0且无输入重放。

余项 · shared尚无本轮实机验收；保存未出现预期冲突属于STATE-01，不能把整任务判通过。

## 正式轮修复复核

改动 · 公共query/instances固定根keyboard typed proof；成员非模态与目录完整性分开，不改native权限

验证等级 · 实机原操作已验证

实测范围 · A前台clean4/B后台dirty3，无先click/focus，一次B.super+s保存clean3；native none1/process1/global0

未验范围 · 保存后未出现任务预期冲突属于STATE-01，不据本修复通过整任务；shared未实机

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-80`、`cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#formal_round_fixes-5`。

[相关 · HOLDOUT-WRITE-03: 固定后台App根窗口的首次快捷键在公共接收者选择前被挡住](../12/I_20261209_src-holdout-write-03-background-app-key-context.md) · [同月目录](INDEX.md)
