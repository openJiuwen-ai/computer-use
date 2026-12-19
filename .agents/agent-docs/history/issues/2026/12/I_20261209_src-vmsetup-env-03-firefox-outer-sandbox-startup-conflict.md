---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMSETUP-ENV-03-firefox-outer-sandbox-startup-conflict.md"]
---

# VMSETUP-ENV-03：额外外层沙箱阻止 Firefox 自身子进程沙箱初始化

原始问题快照 `VMSETUP-ENV-03-firefox-outer-sandbox-startup-conflict`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：环境准备约束已纠正；正常启动已取得真实欢迎界面。非 SDK 输入失败。关联既有 development 问题 AUDIT-PROCESS-L04，不新增任务计数。

本轮在 VM02 为自有 Firefox QA profile 添加了 sandbox-exec 外层网络限制。该限制来自执行过程对“禁止真实外发／不可逆影响”的过度扩展，并非原任务要求。小型网络探针只能证明该限制生效，不能证明 Firefox GUI 可正常启动；不应据此将全面网络验证设为 benign 应用启动的前置门。


来源 `cua_issues:historical/source-records/cua-dataset/VMSETUP-ENV-03-firefox-outer-sandbox-startup-conflict.md`。

[同月目录](INDEX.md)
