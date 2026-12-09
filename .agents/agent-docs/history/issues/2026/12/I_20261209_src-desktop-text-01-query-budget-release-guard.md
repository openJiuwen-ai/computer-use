---
topics: ["performance"]
sources: ["cua_issues:historical/source-records/cua-dataset/DESKTOP-TEXT-01-query-budget-release-guard.md"]
---

# DESKTOP-TEXT-01：预算候选丢失查询后的物理键鼠空闲检查

原始问题快照 `DESKTOP-TEXT-01-query-budget-release-guard`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修复并完成机制回归及独审，随完整预算改动合入Root6d8ddeec。归属：项目候选的输入准入顺序；优先级未评定。该候选尚未合入Root或部署，无实机误输入证据。

原Desktop text顺序是目标校验后再检查物理键鼠空闲。405的released-text分支改成查询前检查空闲，查询成功后未再次检查；较长同步查询期间的物理状态变化可能漏过。独审提出后，用真实Desktop producer／Unit／Input／PairedInput／receipt最小反例验证：同原窗口、AXsuccess和期限不变，只在copy叶将物理空闲端口改坏，仍实际产生2／0四个post、receipt dispatched／cleanup complete，而预期应只保留已发2的一对。


来源 `cua_issues:historical/source-records/cua-dataset/DESKTOP-TEXT-01-query-budget-release-guard.md`。

[同月目录](INDEX.md)
