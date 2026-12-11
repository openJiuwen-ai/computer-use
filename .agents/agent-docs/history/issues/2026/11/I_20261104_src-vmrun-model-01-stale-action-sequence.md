---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-MODEL-01-stale-action-sequence.md"]
---

# VMRUN-MODEL-01：保存与切页后使用旧Source/Refresh引用被拒绝

原始问题快照 `VMRUN-MODEL-01-stale-action-sequence`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：模型与动态状态；归因证据：已确认。

多例在保存/切页或Close之后继续旧Source/Refresh/Open，下一次新观察取新目标可执行；该操作顺序与488紧随fresh读即拒绝不同。未见SDK错投，旧对象拒绝符合当前上下文保护。


## 定位或复核

状态：模型操作顺序摩擦初步归因，root已区分；原拒绝事实保留。

D16-003 mcp-024/027 在保存或切页后继续使用旧Source/Refresh引用，effect none拒绝；重新观察后继续。与Go To字段partial/paste无效、Open Finder item AX错误分开记录，不合并为同一SDK缺陷。原任务是否通过不影响这两次额外尝试成本。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-MODEL-01-stale-action-sequence.md`。

[同月目录](INDEX.md)
