---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/designs/2026-10/decision-experiment.md", "document-revision:6512e8f17393f204de7b0ceb54e548aa855827d1"]
---

# Decision 执行器（实验）

设计或调查。日期 2026-10-30 采用Git 提交日期。

> 历史归档（2026-10-16）：旧 Decision 执行器、程序原型及接入代码已删除，以下配置、命令和源码路径仅描述当时的实现，不能用于当前版本。删除前源码可从 Git 提交 945de9114faf548b866898056c41d9c2a5159a17 查阅；新的 Python Decisions 接口 已独立实现，不恢复此处的委派／程序执行协议。

主模型负责指派子任务和核验结果，Decision 模型负责具体动作，执行系统负责观察、目标引用和上下文。默认关闭；原来的 ReAct 多轮对话、computer_use、Skill、经验包、桌面模式和控制实现完整保留。

## 验证及边界

Python 回归运行 uv run python -m unittest discover -s tests -p "test_*decision*.py" -v，包含真实 MCP 调用与模拟模型流。旧 Node 验收脚本已随 TypeScript 实现删除，以下性能数字是历史证据，不能当作当前 Python 性能结果；当前真实模型验收使用 ReAct 和黑盒验收约定。

summary.json 的 elapsedMs 包含 Agent 启动、主模型规划、所有工具和最终回复；独立验收读取不计入。Decision 的子任务时长另记为 workerElapsedMs，workerTimings 是其内部拆分，不能与总时长相加。verified 只表示独立读回检查通过，仍需查看全部调用和 verified.png，确认实际按钮操作与约束。

原件 `cua-programmatic-toolkit:docs/archive/designs/2026-10/decision-experiment.md`。 版本 `6512e8f17393f204de7b0ceb54e548aa855827d1`。 内容摘要 `3b2c2a3712f01057`。

[同月目录](INDEX.md)
