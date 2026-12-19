---
topics: ["window-observation", "agent-integration"]
sources: ["cua_issues:historical/source-records/cua-dataset/QA-HARNESS-01-precondition-capture-reentry.md"]
---

# QA-HARNESS-01：重复起始观察可能保留旧就绪标记

原始问题快照 `QA-HARNESS-01-precondition-capture-reentry`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修复并离线验证。归因：本轮离线QA执行模板缺陷，非SDK产品问题；尚未发生真实GUI错误输入，不按已确认项目缺陷赋数值优先级。

ff618相邻回归模板的 q_pre 在首次A已ready后再次调用，先通过 Computer.read 更新当前capture为B，再因原PNG导出路径已存在而失败。旧A的pre／ready／owned_target仍在且q_stop=false，使后续core可能按B的capture执行。独立审核者以纯fake host/OS实际复现，未发真实键鼠。


来源 `cua_issues:historical/source-records/cua-dataset/QA-HARNESS-01-precondition-capture-reentry.md`。

[同月目录](INDEX.md)
