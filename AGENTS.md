# AGENTS.md

Computer Use 让 Agent 观察和操作桌面。Agent 决定下一步，SDK 负责把这次操作交付给正确目标，系统后端负责实际采集与派发。开发和检视代码时，遵循适用于全仓的[项目开发准则](.agents/agent-docs/project/INDEX.md)。

## 仓库结构

- `computer_use_agent/` 组装 openJiuwen DeepAgent，管理模型、对话和工具循环。[CLI 入口](computer_use_agent/cli/main.py)
- `interface_adapter/mcp/` 向外部 Agent 提供 `computer_use` 工具，在持久化 Python 工作进程中调用 SDK。
- `computer_use_engine/` 是公共 Python SDK，导入名为 `computer_use`。这里维护会话、目标绑定、观察和操作选路。
- `os_adapter/{macos,windows,linux}/` 实现三套系统后端。`scripts/` 负责构建和准备驱动。跨层改动先看[项目架构与职责](.agents/agent-docs/project/architecture.md)。

## 构建与运行

在仓库根目录执行。按任务选择入口。

| 任务 | 命令 |
| --- | --- |
| 安装开发依赖，准备本机驱动 | `uv sync`，然后 `uv run --no-dev computer-use-build` |
| 运行参考 Agent | 首次用 `uv run --extra agent computer-use-agent --init-config` 生成配置，填入模型参数后用 `uv run --extra agent computer-use-agent` 启动 |
| 运行 MCP 服务 | `uv run --extra mcp computer-use-mcp` |
| 核心单测 | `uv run pytest tests/unit_tests` |
| Python 静态检查 | `uv run ruff check .` |

## 开发约定

- 保持公开 SDK 同步并可独立导入。模型与 Agent 框架的依赖放在 Agent 层，MCP 与参考 Agent 共用引擎的桌面操作语义。
- 将检查放在依赖它的机制和阶段。一条路线不可用时，在本次调用内评估其他合格路线。输入可能已经派发时，保留已知进度，避免重复执行。
- 改动前可按症状或旧问题号查[演进档案](.agents/agent-docs/history/INDEX.md)。现行手册、历史编目和索引工具都从 [.agents 目录](.agents/INDEX.md)进入。

## 验证与提交

- 缺陷修复附最小回归，确认修前失败、修后通过，再验证相邻正常行为和原任务链。改动原生派发时，在对应平台核对实际接收者和输入次数。[测试与实机验证](.agents/agent-docs/project/development/INDEX.md)
- PR 写明问题、修改位置、验证命令和实际结果。改动编码 Agent 文档后，运行 `uv run --script .agents/tools/history_index.py --check`。新增历史记录的格式与索引命令见[编目约定](.agents/agent-docs/project/development/history.md)。
