---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/guides/decision-experiment.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# Decision 执行器（实验）

设计或调查。日期 2026-10-20 采用Git 提交日期。

主模型负责指派子任务和核验结果，Decision 模型负责具体动作，执行系统负责观察、目标引用和上下文。默认关闭；原来的 ReAct 多轮对话、computer_use、Skill、经验包、桌面模式和控制实现完整保留。

当前性能边界：确定动作序列的计算器实测已减少往返，但 OSWorld 的文档、表格和画布任务仍出现重复观察、交回与主模型恢复，尚未证明比普通模式更快或整体效果不劣化。开启此选项用于实验，不应视为通用加速开关；具体分时与失败见 验收记录。

## 验证及边界

Python 回归运行 uv run python -m unittest discover -s tests -p "test_*decision*.py" -v，包含真实 MCP 调用与模拟模型流。旧 Node 验收脚本已随 TypeScript 实现删除，以下性能数字是历史证据，不能当作当前 Python 性能结果；当前真实模型验收使用 ReAct 和黑盒验收约定。

summary.json 的 elapsedMs 包含 Agent 启动、主模型规划、所有工具和最终回复；独立验收读取不计入。Decision 的子任务时长另记为 workerElapsedMs，workerTimings 是其内部拆分，不能与总时长相加。verified 只表示独立读回检查通过，仍需查看全部调用和 verified.png，确认实际按钮操作与约束。

原件 `cua-programmatic-toolkit:docs/guides/decision-experiment.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `193613107735ab6d`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/guides/decision-experiment.md)

[同月目录](INDEX.md)
