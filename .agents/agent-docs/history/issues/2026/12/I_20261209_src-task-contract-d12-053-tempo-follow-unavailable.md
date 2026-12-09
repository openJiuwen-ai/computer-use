---
topics: ["architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D12-053-tempo-follow-unavailable.md"]
---

# TASK-CONTRACT-D12-053：普通时间轴音频自动跟随模式能力假设不成立

原始问题快照 `TASK-CONTRACT-D12-053-tempo-follow-unavailable`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：requires_review，任务/应用能力合同问题；priority:null，不归SDK缺陷。原任务和117/121尝试保留，未改成功条件。

原initial/setup/materials/reset明确预设Music时间轴音频区域的速度跟随伸缩模式。实际9.8.261匹配固定源码要求音频duration按samples保存，普通AudioTime区域不随tempo map伸缩，相关轨道GUI选项明确#if0等待elastic audio；Cue AudioTrigger实时自动伸缩是另一对象，不能替换原时间轴初态。


来源 `cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D12-053-tempo-follow-unavailable.md`。

[同月目录](INDEX.md)
