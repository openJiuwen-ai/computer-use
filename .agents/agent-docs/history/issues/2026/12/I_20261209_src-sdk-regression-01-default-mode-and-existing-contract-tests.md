---
topics: ["verification", "architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/SDK-REGRESSION-01-default-mode-and-existing-contract-tests.md"]
---

# SDK-REGRESSION-01：默认模式与既有合同的广回归失败

原始问题快照 `SDK-REGRESSION-01-default-mode-and-existing-contract-tests`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修复并通过 Root 完整 SDK 组合回归。原失败包含生产回归、模式夹具和已确认合同的期望迁移，不能等同为45个生产缺陷。

Root f681 在隔离 editable SDK／Linux portable 环境执行完整 tests/sdk：3008 passed、45 failed、8 skipped、12960 subtests passed，用时162.65秒；JUnit含28个失败 testcase，报告含子失败。


来源 `cua_issues:historical/source-records/cua-dataset/SDK-REGRESSION-01-default-mode-and-existing-contract-tests.md`。

[同月目录](INDEX.md)
