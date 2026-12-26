---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-KEY-01-force-quit-shortcut-first-effect.md"]
---

# VMRUN-KEY-01：Computer 系统快捷键已派发，但 Force Quit 窗口首效未确认

原始问题快照 `VMRUN-KEY-01-force-quit-shortcut-first-effect`。日期 2026-10-30 采用原件引用的最早有日期批次。

## 来源所载现象

原 journal：project-logs/2026-10-29T23-06-02-847Z-195afec4-0c43-420c-ace8-2194945807bd.jsonl，71,958,549 bytes，SHA-256 256c7407bed20dfc15d539651c9dbd436e63cb2a85919108d3bb4d2f08a955cd。

executionId 15：2026-10-29T23:11:05.604Z 开始，.829Z 结束；client 回执为 Desktop key dispatched、application effect unconfirmed。


## 定位或复核

离线复核报告与可复现提取见global-hotkey-evidence。原首效仍 unknown／待归因。研究提交 8eaf5701 与独立诊断候选 9b0dbfa1 分开：后者仅默认关 opt-in 记录未来真实 keyboard CGEvent 已有 keycode／flags，不改事件机制，不追补本轮缺失值。六组配置验证记录／snapshot／effect 数一致；17 项检查、16 subtests 及架构通过。四张同 hash 与后续菜单后延迟发现单列为观察及因果不确定性；实机仍须 manager 新租约批准。最终归属、状态与优先级由 root 维护。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-KEY-01-force-quit-shortcut-first-effect.md`。

[同月目录](INDEX.md)
