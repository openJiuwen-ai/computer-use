---
topics: ["foreground", "performance"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-ENV-04-cross-task-system-prompts.md"]
---

# VMRUN-ENV-04：多应用延迟系统提示跨任务污染，应用激活失败

原始问题快照 `VMRUN-ENV-04-cross-task-system-prompts`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：环境隔离事件，已恢复干净worker01；后续同组复用、切组清理owned App，原失败与setup证据不改。

017 Krita启动/打开文件后留下Desktop权限提示；040 Fiji chooser被其遮挡，源OME未打开，短键未开GoTo而出现Fiji Screenshot，目标点击activation possible。原040结束后同Terra仅fresh一次Don’t Allow，图确认消失；不重跑业务。049 Firefox首启又遇到Scribus延迟Documents提示，已拒绝后仍有UserNotificationCenter动态窗口，Continue activation失败，代理输入0次。017/065/040/049均保留setup_only，不算已覆盖核心业务或模型算错。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-ENV-04-cross-task-system-prompts.md`。

[同月目录](INDEX.md)
