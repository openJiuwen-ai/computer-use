---
topics: ["input-routing", "foreground"]
sources: ["cua_issues:historical/source-records/cua-dataset/VSCODE-INPUT-01-commit-focus-wrong-receiver.md"]
---

# VSCODE-INPUT-01：提交框焦点已确认后 App 文字输入进入 README

原始问题快照 `VSCODE-INPUT-01-commit-focus-wrong-receiver`。日期 2026-10-30 采用来源标明的日期。

## 来源所载现象

原hidden Code612的Commit.focus一次返回verified，App.typeText(v31)一次dispatched；原Commit21/README32实际buffer均保持，consumer与文字去向unknown，无P1正证。原焦点prepare input effects0，pointer readinessyes但keyboardno；App文字阶段仅syntheticprocessKeyFocus+AXMain后windowRouteyes、focusedNode/editor/owner仍null，6postToPid9604/window612而非全局HID。

Root独核42原文件/46,263,179B raw并亲看post。新候选仅针对明确editor的当前正localWeb delivery需求，在未发文字时补必要focus准备，unknown/native后台路线保留；状态继续待解决，未重放。


## 定位或复核

状态仍为待归因／待补相邻验证。Root 已批准 VSCODE-NECESSARY-PREPARE-03：原 owned repo 与 Commit receiver 新观察成立后，用 Code 自己的 Hide 菜单形成非前台初态，再执行唯一 App.typeText('v31')。保留现有草稿和真实选区，README 实际缓冲为哨兵；隐藏后无法确认原 receiver 则 core0，实际 PREPARE0 则目标分支未触发，不重复。

实装 source4e/driver5c311/manifest84a4 与 Root6d tracked tree 等价，保留实际版本标识；INPUT1 新增查询会改变时序，本例不视为历史 matched A/B。完整计划见 相邻复验计划，正式作业见 Root job。此项不新增数据集任务计数，执行侧继续暂停在200条。


来源 `cua_issues:historical/source-records/cua-dataset/VSCODE-INPUT-01-commit-focus-wrong-receiver.md`。

[同月目录](INDEX.md)
