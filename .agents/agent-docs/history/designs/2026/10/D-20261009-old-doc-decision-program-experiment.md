---
topics: ["architecture"]
sources: ["cua-programmatic-toolkit:docs/archive/designs/2026-10/decision-program-experiment.zh-CN.md@c5882cbd0be3", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# Decision 程序执行原型

设计或调查。日期 2026-10-09 采用Git 提交日期。

> 阶段方案归档：保留原方案和当时状态，不表示所有目标均已实现。当前算法见总体设计，调用契约见 Agent API。

状态：隔离原型已实现，协议、真实 MCP 和原生输入链检查通过。首个 Calc 文件任务曾因错误文件范围失败；后续多轮完整任务对照仍未证明提速。最新 7ff4328 Writer 配对的保存结果均通过检查，原型 113.405 秒，普通模式 85.037 秒，原型慢 33.4%；原型本轮没有使用新增的命名 App，不能将相对前轮的变化归因于该能力。尚未接入默认 ReAct 或声明性能通过。普通模式及已有 Decision 模式保持；只有真实任务证明更可靠、更快后，才决定实验入口如何调整。完整证据见效率记录。

## 验证及边界

src/experimental/decision/program.ts：桌面端生成器、观察问题和数据校验。

tools/react_demo/decision/program-runner.mjs：宿主的非思考请求、MCP 续执行、停止与时长记录。

原件 `cua-programmatic-toolkit:docs/archive/designs/2026-10/decision-program-experiment.zh-CN.md@c5882cbd0be3`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `d1f56a3efb4be452`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/designs/2026-10/decision-program-experiment.zh-CN.md)

[同月目录](INDEX.md)
