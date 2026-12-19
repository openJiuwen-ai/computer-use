---
topics: ["architecture", "documentation"]
sources: ["cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-SCRIBUS-01-same-document-new-view.md"]
---

# TASK-CONTRACT-SCRIBUS-01 — Scribus同文档双视图任务与当前版本不匹配

原始问题快照 `TASK-CONTRACT-SCRIBUS-01-same-document-new-view`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已确认任务／版本约束；待提供支持环境或修订后续合同。

关联D11-071/development95。原合同要求同时存在同一SLA的两个独立页面视图并同步样式。实际UI与SLA生产者均为1.6.6；固定发布源码31c53716ed654b055d387ce3f5e2f10af920f4bd中，viewNewView动作创建、连接、文案和菜单插入均为注释。重复打开同一路径会激活原文档并return，不能代替共享文档视图。root已独立核对应源码行。标准版本下继续找菜单无法满足此目标，不归因SDK。保留原fail/unknown/pass，已有16pt居中及保存重开证据不追认双视图。


来源 `cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-SCRIBUS-01-same-document-new-view.md`。

[同月目录](INDEX.md)
