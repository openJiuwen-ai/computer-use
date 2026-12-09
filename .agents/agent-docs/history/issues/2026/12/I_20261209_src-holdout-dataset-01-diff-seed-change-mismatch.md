---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/HOLDOUT-DATASET-01-diff-seed-change-mismatch.md"]
---

# HOLDOUT-DATASET-01 差异暂存素材中的第二处改动错误

原始问题快照 `HOLDOUT-DATASET-01-diff-seed-change-mismatch`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修复并验证。生成器与43项dataset回归通过；正确素材经独立Cua重新验收，原合同下项目部分暂存操作及独立Git结果通过。

D13-004原冻结task要求最终暂存greet的hello world、保留工作区add的a+b+1。prepare_calibration.py却生成a-b。独立Terra初态检查发现不一致并标记blocked_precondition，未进入差异审查或暂存。根用ownedrepo只读Git核实HEAD/index为原始hello与a+b，工作区确为hello world与a-b。


来源 `cua_issues:historical/source-records/cua-dataset/HOLDOUT-DATASET-01-diff-seed-change-mismatch.md`。

[同月目录](INDEX.md)
