---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/DATASET-D13-git-dirty-state-contradiction.md"]
---

# D13-028 与 D13-029 的工作树描述互相矛盾

原始问题快照 `DATASET-D13-git-dirty-state-contradiction`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：任务材料；归因证据：已确认。

同一初态同时要求工作树干净与已跟踪文件未提交修改，逻辑冲突，可直接从两项initial_state/setup确认，非SDK能力问题。


## 定位或复核

类型：任务数据合同，非 SDK 缺陷。

证据：两项 initial_state 均称工作树干净，同时要求已跟踪文件存在未提交修改；各自 setup 也明确要求保留这些未提交修改。


来源 `cua_issues:historical/source-records/cua-dataset/DATASET-D13-git-dirty-state-contradiction.md`。

[同月目录](INDEX.md)
