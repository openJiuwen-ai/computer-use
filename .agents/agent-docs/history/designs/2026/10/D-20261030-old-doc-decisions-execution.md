---
topics: ["agent-integration"]
sources: ["cua-programmatic-toolkit:docs/design/decisions-execution.md", "document-revision:6512e8f17393f204de7b0ceb54e548aa855827d1"]
---

# Decisions 目标执行：第一阶段

设计或调查。日期 2026-10-30 采用Git 提交日期。

目标是让主 Agent 用一次 await app.execute("保存当前文档") 表达短小、明确、可验证的操作意图。SDK 在该 App 的固定工作窗口及已确认弹窗内自行观察、选择、执行；无需主 Agent 每一步生成代码，也不假设界面一定有“保存”按钮。该机制放在公共 Python 层，不增加原生驱动协议或替换既有控制管线。

本阶段在同一个执行器里支持原生 Decisions 和 Chat 本地适配器。它们只做有限选择，英文模板与拒绝规则沿用共同接口。没有规划代码、JSON 动作生成、经验学习或应用专属规则。

## 验证及边界

decisions/desktop.py · 从观察构造有绑定的候选、精确文本、普通 SDK 派发

decisions/execution.py · 公共循环、范围、拒绝、效果、截止时间与取消

原件 `cua-programmatic-toolkit:docs/design/decisions-execution.md`。 版本 `6512e8f17393f204de7b0ceb54e548aa855827d1`。 内容摘要 `e2041ffe674bfe6d`。

[同月目录](INDEX.md)
