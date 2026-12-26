---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/CALIB-DATASET-03-finder-setup-boundary.md"]
---

# CALIB-DATASET-03：Finder 准备说明中的目标目录创建歧义

原始问题快照 `CALIB-DATASET-03-finder-setup-boundary`。日期 2026-10-28 采用来源标明的日期。

## 来源所载现象

状态：已修复待复验，源合同及离线生成验证已通过。归属：任务定义。发现日期：2026-10-28。关联任务：D02-001。

初态要求 Documents 下不存在 Atlas-Project，setup 第一步却写为“Create …/Atlas-Project if present, remove it to ensure clean state”。创建指令和清理条件混在一句，可能让准备者提前创建待测目标。


来源 `cua_issues:historical/source-records/cua-dataset/CALIB-DATASET-03-finder-setup-boundary.md`。

[同月目录](INDEX.md)
