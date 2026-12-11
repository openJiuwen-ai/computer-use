---
topics: ["architecture"]
sources: ["cua-programmatic-toolkit:docs/archive/designs/2026-10/decision-program-experiment.zh-CN.md", "document-revision:6512e8f17393f204de7b0ceb54e548aa855827d1"]
---

# Decision 程序执行原型

设计或调查。日期 2026-10-30 采用Git 提交日期。

> 历史状态：旧 Decision 实现已于 2026-10-16 删除。以下保留当时的方案、进度和验收证据，不代表当前可用功能。

> 阶段方案归档：保留原方案和当时状态，不表示所有目标均已实现。当前算法见总体设计，调用契约见 Agent API。

## 验证及边界

src/experimental/decision/program.ts：桌面端生成器、观察问题和数据校验。

tools/react_demo/decision/program-runner.mjs：宿主的非思考请求、MCP 续执行、停止与时长记录。

原件 `cua-programmatic-toolkit:docs/archive/designs/2026-10/decision-program-experiment.zh-CN.md`。 版本 `6512e8f17393f204de7b0ceb54e548aa855827d1`。 内容摘要 `abf1b2d0eab79f83`。

[同月目录](INDEX.md)
