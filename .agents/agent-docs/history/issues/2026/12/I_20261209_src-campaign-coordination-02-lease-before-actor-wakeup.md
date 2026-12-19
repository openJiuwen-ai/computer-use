---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-COORDINATION-02-lease-before-actor-wakeup.md"]
---

# CAMPAIGN-COORDINATION-02：修复侧授租后未及时唤醒已就绪操作者

原始问题快照 `CAMPAIGN-COORDINATION-02-lease-before-actor-wakeup`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：本轮已调整派发顺序，持续观察。归属：协调/模型执行流程；不是SDK或应用输入缺陷，不列项目修复优先级。

Numbers候选作业已离线ready，但管理者在13:51:19.747790Z建立lease后，13:52:58 root权威agent快照仍显示Terra completed（离线就绪、尚未连客体）。root要求使用followup_task触发completed child并先启动真实操作者；管理者记录live_followup_observed_at13:54:02.539435Z，lease后162.79秒，包含消息/记录上界。没有以状态文件的leased冒充实际执行，也没有重置T0或从预算中删除空档。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-COORDINATION-02-lease-before-actor-wakeup.md`。

[同月目录](INDEX.md)
