---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/RUNNER-BRIEF-01-optional-summary-field-assumption.md"]
---

# RUNNER-BRIEF-01：派生摘要假定可选 preserve 字段

原始问题快照 `RUNNER-BRIEF-01-optional-summary-field-assumption`。日期 2026-11-01 采用原件引用的最早有日期批次。

## 来源所载现象

状态：已修正。归属：模型／编排材料问题，非SDK执行缺陷。

Folder取证作业的派生brief生成器访问不存在的preserve键而出现KeyError；完整Root正式job、桥和初始payload此前已齐，actualREADY在claim之前，摘要补正早于firstrequest。此次操作约束由完整job提供，未改时钟、未多发输入；实际Folder失败由原生旧caret恢复未确认导致，二者分开记录。


来源 `cua_issues:historical/source-records/cua-dataset/RUNNER-BRIEF-01-optional-summary-field-assumption.md`。

[同月目录](INDEX.md)
