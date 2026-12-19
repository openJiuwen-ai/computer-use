---
topics: ["agent-integration"]
sources: ["cua-programmatic-toolkit:docs/design/react-agent.md", "document-revision:6512e8f17393f204de7b0ceb54e548aa855827d1"]
---

# ReAct 任务状态与上下文压缩

设计或调查。日期 2026-10-30 采用Git 提交日期。

目标是让长任务和多轮对话能够持续推进：模型保留操作范围、任务进度和继续执行所需的证据，同时不必反复阅读所有旧树、截图和探索过程。这是 ReAct 宿主能力，不改变 Computer → App → Element、电脑操作 MCP、共享桌面规则或显式观察语义。

当前 computer-use-v4-py 分支的默认实现位于 src/computer_use/react_demo/；上游 JavaScript 实现保留用于对照。

## 机制与选择

主任务提示和 Bash 工具说明均要求：能用 shell 完成的步骤优先 bash，需要图形界面观察或交互时才使用 Computer Use；用户指定的应用或 GUI 操作要求优先。这是模型的工具选择约定，不做宿主自动改写或替换工具调用。

bash({command,cwd?,timeoutMs?,title?}) 是另一个 ReAct 宿主工具，执行位置固定为 Agent 主机，不随 MCP 远程连接变化。Agent 将原始命令单独传给非交互 Bash 的 -c 参数，通过进程选项设置目录，避免宿主二次拼接、转义路径。每次调用独立，未提供持久 shell、stdin 交互或后台会话接口。

## 验证及边界

Python 对应回归位于 tests/test_react_features.py、test_react_agent.py、test_react_stream.py 和 test_learning_lifecycle.py，使用真实 Python MCP 和 Bash、模拟模型响应验证宿主行为。以下保留主线的 JavaScript 与原生验收记录，不能替代本分支对应平台的实际桌面验收。

tools/react_demo/tests/context.test.mjs 验证完整批次分组、有界分段摘要、用户修正保留、图片预算、用量校准、重复压缩、失败回滚和超预算暂停。todos.test.mjs 验证状态约束、整表替换、原子保存与密钥脱敏。

原件 `cua-programmatic-toolkit:docs/design/react-agent.md`。 版本 `6512e8f17393f204de7b0ceb54e548aa855827d1`。 内容摘要 `a4688c26d114de10`。

[同月目录](INDEX.md)
