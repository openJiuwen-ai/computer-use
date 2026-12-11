---
topics: ["agent-integration"]
sources: ["cua-programmatic-toolkit:docs/design/react-agent.md@ed911c3e4b7b", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# ReAct 任务状态与上下文压缩

设计或调查。日期 2026-10-20 采用Git 提交日期。

目标是让长任务和多轮对话能够持续推进：模型保留操作范围、任务进度和继续执行所需的证据，同时不必反复阅读所有旧树、截图和探索过程。这是 ReAct 宿主能力，不改变 Computer → App / Window → Element、电脑操作 MCP、共享桌面规则或显式观察语义。

当前 main 的示例实现位于 tools/react_demo/，安装包名为 computer_use_react_demo；配置模板、预览和运行记录与实现归于同一工具目录。旧 JavaScript 实现已删除，历史行为仅以冻结数据与归档记录保留。

## 机制与选择

主任务提示和 Bash 工具说明均要求：能用 shell 完成的步骤优先 bash，需要图形界面观察或交互时才使用 Computer Use；用户指定的应用或 GUI 操作要求优先。Decision 主规划模型采用相同选择顺序，界面步骤仍遵循其委派流程。这是模型的工具选择约定，不做宿主自动改写或替换工具调用。

bash({command,cwd?,timeoutMs?,title?}) 是另一个 ReAct 宿主工具，执行位置固定为 Agent 主机，不随 MCP 远程连接变化。Agent 将原始命令单独传给非交互 Bash 的 -c 参数，通过进程选项设置目录，避免宿主二次拼接、转义路径。每次调用独立，未提供持久 shell、stdin 交互或后台会话接口。

## 验证及边界

现行 Python 回归位于 tests/tools/react_demo、tests/extensions/experience及tests/experiments/decision。它们通过真实持久 MCP 子进程、协议 fixture、Bash 和模拟模型流验证完整调用链；测试不发送业务应用输入，不等同于实际模型与桌面的任务成功率。

覆盖范围包括 Todo 与原子保存、上下文分组与预算、摘要失败时不替换历史、压缩后变量保留及显式读取重新建立 full/diff、工具批次完整提交、流式协议与模型重试、Bash 目录／超时／取消和进程组清理、日志脱敏、Decision 委派及经验生命周期。入口见开发指南。浏览器轨迹阅读器的页面测试独立位于 tools/trace_reader/tests/。

原件 `cua-programmatic-toolkit:docs/design/react-agent.md@ed911c3e4b7b`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `d50ee9229e1e4872`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/design/react-agent.md)

[同月目录](INDEX.md)
