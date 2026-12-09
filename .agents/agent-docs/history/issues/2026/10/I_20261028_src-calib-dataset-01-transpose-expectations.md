---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/CALIB-DATASET-01-transpose-expectations.md"]
---

# CALIB-DATASET-01：矩阵转置的单元格期望矛盾

原始问题快照 `CALIB-DATASET-01-transpose-expectations`。日期 2026-10-28 采用来源标明的日期。

## 来源所载现象

状态：已修复待复验，源合同及离线生成验证已通过。归属：任务定义。发现日期：2026-10-28。关联任务：D07-029。

任务初始矩阵按行为 1,2,3 / 4,5,6 / 7,8,9，要求转置到 E1:G3，却同时要求 E1:E3 为 1,4,7、G1 为 3。正确转置后的 E1:E3 应为 1,2,3，G1 应为 7；现有验收值与转置意图不一致。


来源 `cua_issues:historical/source-records/cua-dataset/CALIB-DATASET-01-transpose-expectations.md`。

[同月目录](INDEX.md)
