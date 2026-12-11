---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MONITOR-02-issue-export-identity-status.md"]
---

# CAMPAIGN-MONITOR-02：问题导出丢失同标题记录并漏读行内状态

原始问题快照 `CAMPAIGN-MONITOR-02-issue-export-identity-status`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已解决；修复已安装，22项相关回归与当前逐文件导出验证通过，站点publisher已恢复且首次发布与回读确认成功。归属：进度监控／问题台账工具，非SDK输入故障。

全量逐卡汇总时发现：457份非README记录仅导出449条。旧ledger中两次canonical合并有明确意图，新增记录却以标题首词作字典key，另有6份记录被覆盖，不能把全部差额称别名去重。首状态提取只接受行首，漏掉“归属：……。状态：已修复……”等现有格式，使部分真实已纠正条目退成默认待归因。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-MONITOR-02-issue-export-identity-status.md`。

[同月目录](INDEX.md)
