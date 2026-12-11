---
topics: ["architecture"]
sources: ["cua-programmatic-toolkit:docs/proposals/decision-program-experiment.zh-CN.md", "document-revision:f1c37992906e70b2319272308b32c6abce499780"]
---

# Decision 程序执行原型

设计或调查。日期 2026-10-06 采用Git 提交日期。

状态：隔离原型已实现，协议、真实 MCP 和原生输入链检查通过。首个 Calc 文件任务曾因错误文件范围失败；后续多轮完整任务对照仍未证明提速。最新 7ff4328 Writer 配对的保存结果均通过检查，原型 113.405 秒，普通模式 85.037 秒，原型慢 33.4%；原型本轮没有使用新增的命名 App，不能将相对前轮的变化归因于该能力。尚未接入默认 ReAct 或声明性能通过。普通模式及已有 Decision 模式保持；只有真实任务证明更可靠、更快后，才决定实验入口如何调整。完整证据见效率记录。

目标仍是：OSWorld 原任务效果不劣化，并以完整任务耗时降低 80% 为牵引目标。不能只测执行模型，不能把单个简单任务或协议通过当作完成。

## 验证及边界

src/experimental/decision/program.ts：桌面端生成器、观察问题和数据校验。

tools/react_demo/decision/program-runner.mjs：宿主的非思考请求、MCP 续执行、停止与时长记录。

原件 `cua-programmatic-toolkit:docs/proposals/decision-program-experiment.zh-CN.md`。 版本 `f1c37992906e70b2319272308b32c6abce499780`。 内容摘要 `9d9d6ce8f7732d3f`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/f1c37992906e70b2319272308b32c6abce499780/docs/proposals/decision-program-experiment.zh-CN.md)

[同月目录](INDEX.md)
