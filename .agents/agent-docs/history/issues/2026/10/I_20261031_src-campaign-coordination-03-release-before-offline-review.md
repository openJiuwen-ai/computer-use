---
topics: ["documentation"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-COORDINATION-03-release-before-offline-review.md"]
---

# CAMPAIGN-COORDINATION-03：离线索引延后桌面资源释放

原始问题快照 `CAMPAIGN-COORDINATION-03-release-before-offline-review`。日期 2026-10-31 采用原件引用的最早有日期批次。

## 来源所载现象

状态：收尾顺序已调整，后续 Prusa 与快捷键 B 作业已验证按期释放。归属：资源协调流程，不是 SDK 输入失败。

KEY01-ONE-CHORD-TIMED-99B5-01 的桥于 16:19:20.850Z 关闭，16:20:29.55Z 完成 fullseal/noSDK，早于 16:22:16.184821Z 总截止。随后继续只读盘点原截图资源，到 16:22:20.850880Z 才移除桌面租约，资源释放晚 4.666059 秒。截止后没有 GUI、SDK 或第二次核心输入；完整资源收尾期限仍如实记为超时。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-COORDINATION-03-release-before-offline-review.md`。

[同月目录](INDEX.md)
