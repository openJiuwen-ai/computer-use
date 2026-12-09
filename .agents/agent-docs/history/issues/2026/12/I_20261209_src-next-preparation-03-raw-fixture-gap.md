---
topics: ["verification"]
sources: ["cua_issues:historical/source-records/cua-dataset/NEXT-PREPARATION-03-raw-fixture-gap.md"]
---

# NEXT-PREPARATION-03 — Seed can omit canonical raw fixtures

原始问题快照 `NEXT-PREPARATION-03-raw-fixture-gap`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：调度准备已修正；未派发时发现，非执行者/业务失败。

D15-057 development62 seed work为空，batch正确包含agent/inputs/sample.png，但原prepare_next只拷seed，没有把源fixtures放入实际work/fixtures。执行前已复制官方任务原fixtures/sample.png，记录raw-input-preparation.json，未生成GeoTIFF/控制点结果。


来源 `cua_issues:historical/source-records/cua-dataset/NEXT-PREPARATION-03-raw-fixture-gap.md`。

[同月目录](INDEX.md)
