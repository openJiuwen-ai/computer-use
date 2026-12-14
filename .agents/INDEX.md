# Coding Agent 工作台

开发与检视遵循[项目开发准则](agent-docs/project/INDEX.md)。从手头已有的线索选择入口。

| 我现在要做什么 | 从哪里开始 | 读到什么就可以动手 |
| --- | --- | --- |
| 第一次进入仓库 | [项目概览](agent-docs/project/overview.md) → [架构与职责](agent-docs/project/architecture.md) | 能从参考 Agent 或 MCP 沿一次调用找到 SDK 和系统后端 |
| 开发或修改功能 | [源码与测试](agent-docs/project/modules/INDEX.md) → [执行契约](agent-docs/project/specs/INDEX.md) | 确认哪个模块拥有判断权，哪些相邻行为需保留 |
| 调查一次异常 | [按现象定位](agent-docs/project/troubleshooting/INDEX.md) → [历史案例](agent-docs/history/CASES.md) | 找到首次偏差和能区分原因的最小对照 |
| 接续旧问题或检视修复 | [按原编号检索](agent-docs/history/indexes/sources/INDEX.md) → [核对版本与批次](agent-docs/history/COVERAGE.md) | 读到原始现象、后续证据及其适用范围 |
| 构建、验证和交付 | [开发与验证](agent-docs/project/development/INDEX.md) → [更新手册与归档](agent-docs/project/development/history.md) | 知道怎样复现、验证、留下可检索的证据 |

## 直接检索

从仓库根目录执行。显式写出 `.agents/` 可搜索隐藏目录。先限定到需要的记录类型，减少索引和来源表中的重复命中。

~~~sh
# 用原号找到对应平台的原件和后续记录
rg -n -F '| CUA-0415 |' .agents/agent-docs/history/indexes/sources/cua
# 从已知原件的文件名找引用它的后续事件
rg -l -F 'I_20261208_0125_date-fields-collapse' .agents/agent-docs/history -g 'I_*.md' -g 'B_*.md'
# 只在当前手册中查开发约定
rg -n '误拒绝' .agents/agent-docs/project
~~~

[知识库总目录](agent-docs/INDEX.md) · [仓库指引](../AGENTS.md)
