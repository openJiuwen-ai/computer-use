---
topics: ["project-evolution"]
relations:
  related: ["I_20261209_src-diverse04-write-05-modifier-event-shape"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-54", "cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-20", "cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#formal_round_fixes-12"]
---

# [macOS] 批次复盘 · DIVERSE04-WRITE-05: modifier transitions encoded as ordinary key events

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 独立事件合同子缺陷已确认；实现已修、自动验证中、待冻结/实机。DIVERSE04-WRITE-04数字字段整体问题仍待归因，不因本项修复关闭。

状态依据 · 真实CGEvent构造改flagsChanged，四组/239Python/check通过；TextEditsuperA在prepare失败，无modifier派发。

余项 · 需要合法原场景实际派发后的选区效果；不能称此修复数字输入或受阻实机已通过。

## 归因审核

类别 · 项目确定问题

现象 · modifier按放被构造为普通keyDown/up

证据结论 · Apple合同要求flagsChanged，生产只修事件type；真实事件/组合/cleanup自动回归通过

当时状态 · ECC包含独立修正；TextEdit live准备阶段阻挡，快捷键效果未检验

仍待验证 · 不是数字字段根因；不能从未派发实验称实机shortcut成功

## 正式轮修复复核

改动 · native Input.keyEvents modifier事件改flagsChanged，普通键/flags阶梯/逆序release和source不变

验证等级 · 仅自动化：已修待实机

实测范围 · 代码事件形状与 PairedInput 清理机制回归通过；ECC 已重建、冻结并投入真实任务。修复后快捷键确有真实派发，但独立的原故障功能验收尚缺。

未验范围 · 早期 implementation.json 的待 build/freeze 记载已被后续 ECC 重建和冻结证据更新。已有新基线真实进程键盘派发及功能成功/失败记录；但原定 TextEdit 单次 Cmd+A 修复对照尚未完成，其他时序的 ctrl+a 成功不能证明 modifier 类型变化单独解决了输入问题。仍不关闭 DIVERSE04-WRITE-04。

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-54`、`cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-20`、`cua-dataset:reports/2026-10-29-macos-round/verified-fixes-audit.json#formal_round_fixes-12`。

[相关 · DIVERSE04-WRITE-05: modifier transitions encoded as or…](../12/I_20261209_src-diverse04-write-05-modifier-event-shape.md) · [同月目录](INDEX.md)
