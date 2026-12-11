---
topics: ["verification", "architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D16-002-summary-sd.md"]
---

# TASK-CONTRACT-D16-002：样本标准差成功条件和独立验收冲突

原始问题快照 `TASK-CONTRACT-D16-002-summary-sd`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已验证解决（任务合同）；源修正、数值回归和新版实际任务均通过。

D16-002 输入 control=(20.0,22.1,24.0)、treated=(26.2,28.1,30.0)。success_criteria 指定 sd_value=2.0149/1.9519；verification.expected 却要求样本标准差约2.0008/1.9000。两组同为3个样本，源字段不一致。输入与原字段见 tasks/D16.jsonl。


来源 `cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D16-002-summary-sd.md`。

[同月目录](INDEX.md)
