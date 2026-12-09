---
topics: ["target-binding"]
sources: ["cua_issues:historical/source-records/cua-dataset/RUNNER-INIT-01-declared-evidence-directory-layout.md"]
---

# RUNNER-INIT-01：初始化误拒绝已声明的空证据子目录

原始问题快照 `RUNNER-INIT-01-declared-evidence-directory-layout`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修正，后续初始化及查询已通过。归属：模型／编排材料，非SDK能力问题。

Name／Folder只读作业声明预建evidence/Folder和evidence/Name空目录；generic init却要求整个evidence目录无任何entry，001在Host构造前assertion失败，Desktop／helper／input全0。原运行封存，不作为能力查询负例。


来源 `cua_issues:historical/source-records/cua-dataset/RUNNER-INIT-01-declared-evidence-directory-layout.md`。

[同月目录](INDEX.md)
