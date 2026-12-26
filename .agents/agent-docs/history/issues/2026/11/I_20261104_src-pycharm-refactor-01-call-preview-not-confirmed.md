---
topics: ["preview", "architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/PYCHARM-REFACTOR-01-call-preview-not-confirmed.md"]
---

# PYCHARM-REFACTOR-01 — 未取得原任务要求的调用替换预览

原始问题快照 `PYCHARM-REFACTOR-01-call-preview-not-confirmed`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：模型与任务合同；归因证据：部分确定。

模型未取得调用替换Preview就OK应用，业务合同该项确不满足；Signature preview不是调用点预览，正确代码/测试不能补证。


## 定位或复核

状态：业务要求未满足，具体模型/版本能力/任务合同归属待root审阅；不是已确认SDK缺陷。

D13-009/development-53，PyCharm2026.2.3，185d。公开原instruction要求“在重构预览中确认调用处已被替换”；原冻结criterion1还要求预览替换点数量与实际一致。原024只见Extract Method对话框的Signature preview；025命名，026直接OK应用。原actor报告明确未取得调用替换预览，并非后来失去截图。实际产物已用AST确认calc_total(items)及process调用，原067截图显示真实IDE3 tests passed。


来源 `cua_issues:historical/source-records/cua-dataset/PYCHARM-REFACTOR-01-call-preview-not-confirmed.md`。

[同月目录](INDEX.md)
