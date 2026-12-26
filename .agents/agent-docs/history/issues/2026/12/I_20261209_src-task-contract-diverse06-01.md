---
topics: ["verification", "architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-DIVERSE06-01.md"]
---

# TASK-CONTRACT-DIVERSE06-01：06候选验收辅助文字中的旧输出路径别名

原始问题快照 `TASK-CONTRACT-DIVERSE06-01`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：D16-053已按成功条件明确输出路径并执行，旧辅助别名保留；D15-039仍待激活前定界。不属于SDK失败。

D16-053：成功条件与verification.expected指定outputs/segmentation.seg.nrrd，但verification.procedure仍写segmentation.nrrd，reset仍写fixtures/output/segmentation.nrrd。不能把两种后缀默默映成同一路径而隐藏原差异。


来源 `cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-DIVERSE06-01.md`。

[同月目录](INDEX.md)
