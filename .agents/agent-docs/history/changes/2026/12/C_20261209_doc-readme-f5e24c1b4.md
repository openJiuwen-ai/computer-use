---
topics: ["agent-integration"]
sources: ["cua_issues:windows/README.md"]
---

# CUA Toolkit 问题发现与修复规则

研发或验收记录。日期 2026-12-09 采用本次登记日，实际事件日期待考。

本目录是 CUA Toolkit 的问题库，供两个会话协作：测试／验证会话发现并诊断具体问题，优化会话分诊并实施定点修复。项目源码位于 [本机路径]。

当前测试结论与未闭环验收条件见 Windows GA 测试缺口总览；该总览按具体问题索引，不替代各 issue.md 的状态。

## 验证及边界

优化端以故障机制选择修改位置，优先改善既有接口及语义。不能仅靠提示词要求模型修补后端流程；按应用名禁用某条路线只能作为兼容性限制，不能当成通用根因修复。

标记 fixed 前至少完成：

原件 `cua_issues:windows/README.md`。 内容摘要 `40da0d24e2ffed52`。

[同月目录](INDEX.md)
