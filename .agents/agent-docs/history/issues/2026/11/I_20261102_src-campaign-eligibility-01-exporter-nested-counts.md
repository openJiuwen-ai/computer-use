---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-ELIGIBILITY-01-exporter-nested-counts.md"]
---

# CAMPAIGN-ELIGIBILITY-01：监控导出未读取嵌套资格统计

原始问题快照 `CAMPAIGN-ELIGIBILITY-01-exporter-nested-counts`。日期 2026-11-02 采用来源标明的日期。

## 来源所载现象

状态：已修复并验证。属于批执行监控脚本，不是SDK输入故障，不按写入优先级1–4排名。

execution-queue.json 的资格统计位于 eligibility_update.counts，导出器却只读取 eligibility_update 外层 eligible／requires_review。旧账本当前也提供470／12，故本轮聚合数值被同值兜住；不导致166条VM缓存与200条已开始任务的分母差异。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-ELIGIBILITY-01-exporter-nested-counts.md`。

[同月目录](INDEX.md)
