---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/ANKI-STATE-01-browser-row-identity.md"]
---

# ANKI-STATE-01 — Browser行原引用身份/context拒绝

原始问题快照 `ANKI-STATE-01-browser-row-identity`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：未定；归因证据：部分确定。

旧026的Row和context Table确实被AX返回invalidUIElement，拒绝不是已证标题/URL过严；当前另一个viewport/hit缺陷已独立修复。


## 定位或复核

旧raw026明确是原AXRow与context AXTable的原生invalidUIElement，不是已证URL/WindowTitle变化；本轮不放宽invalid身份或按名称迁移对象。当前独立本地QA过滤后第一读三行unavailable，下一只读新Row可用；唯一原Row点击通过identity却因另一个viewport/hit机制none拒绝。新发现单列 ANKI-ROW-VIEWPORT-HIT-01，不算原identity已修。

当前新发现Row/Table viewport缺陷的原Element点击与随后CmdA已首效通过，独立修复卡见上。原历史invalid identity原因仍不改判；无原生失效对象迁移。


来源 `cua_issues:historical/source-records/cua-dataset/ANKI-STATE-01-browser-row-identity.md`。

[同月目录](INDEX.md)
