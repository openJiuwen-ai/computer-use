---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-DELIVERY-01-D16-001-summary-schema.md"]
---

# VMRUN-DELIVERY-01：D16-001 派发遗漏缺失摘要列名和百分比格式

原始问题快照 `VMRUN-DELIVERY-01-D16-001-summary-schema`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已验证解决（任务交付合同）；新版独立任务复验通过，原版本失败记录保留。

D16-001 原 success_criteria 要求 missing_summary.csv 列 variable/n_missing/pct_missing，比例为百分数保留一位小数。调度派发仅传达各变量缺失数量与比例及文件名，没有传达列名与格式。Terra 在 RStudio 完成处理，实际输出 variable/missing_count/missing_proportion，age=2/0.3333333333333333。因此不能把自报完成算通过，也不能据此判SDK执行失效。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-DELIVERY-01-D16-001-summary-schema.md`。

[同月目录](INDEX.md)
