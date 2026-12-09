---
topics: ["agent-integration"]
sources: ["computer-use:docs/design/sandbox-execution.md", "document-revision:b91612a9ce1bbf91652afaecbb8e3cd5c46d5cbb"]
---

# Agent 会话的沙箱执行方案

设计或调查。日期 2026-12-02 采用Git 提交日期。

设计稿，2026-11-28。目标是让模型提交的 Python 在 openJiuwen 的 JiuwenBox 内运行，并保留现有 computer_use(code) 的编程方式。每个逻辑 Agent 会话独占一个沙箱和一个常驻 Python 解释器。连续调用复用解释器中的活对象。不同会话可以同时拥有同名变量，各自执行、取消和重置。

以下每一行都是一次独立的工具调用。A、B 使用同一个 Agent 实例，分别代表两个 Agent session。

## 机制与选择

分配。 宿主取得该会话的专属 MCP 连接。第一次执行时，MCP 监督器生成随机沙箱 ID 和代次，把资源所有者、ID 及创建意图写入宿主资源记录，再调用 POST /api/v1/sandboxes。创建超时可按原 ID 查询并核对归属。并发调用等待同一创建任务。

## 验证及边界

修正会话绑定 · 在 Agent 工具、rail、CLI 和连接所有权处按 Session 分配连接。先加跨会话最小回归，确认共享 toolkit 时旧代码失败，再让本地执行通过，覆盖原有单会话嵌入入口

运行真实沙箱 · 在 MCP 监督器接入 JiuwenBox 的创建、后台 worker、握手和回收。复用 runtime 的 Python 求值，先验收纯 Python 的变量、别名、异常、并发和 reset。记录实际服务提交、运行时、Guest Python 及策略版本

原件 `computer-use:docs/design/sandbox-execution.md`。 版本 `b91612a9ce1bbf91652afaecbb8e3cd5c46d5cbb`。 内容摘要 `04f3f8d0731b4a56`。

[同月目录](INDEX.md)
