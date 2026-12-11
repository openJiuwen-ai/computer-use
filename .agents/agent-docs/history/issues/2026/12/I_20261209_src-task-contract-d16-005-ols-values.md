---
topics: ["input-routing", "verification", "architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D16-005-ols-values.md"]
---

# TASK-CONTRACT-D16-005：OLS 系数的粗略成功值与输入及精确验证值冲突

原始问题快照 `TASK-CONTRACT-D16-005-ols-values`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已验证解决（任务期望值）；源数值修正及数学回归通过，原运行合同和产物保留。

源任务明确要求带截距普通最小二乘。六个输入点的精确斜率为 139/70，截距为 11/10，与原 verification 的 1.985714、1.100000 一致；success_criteria 却给出粗略的 1.97、1.13。


来源 `cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D16-005-ols-values.md`。

[同月目录](INDEX.md)
