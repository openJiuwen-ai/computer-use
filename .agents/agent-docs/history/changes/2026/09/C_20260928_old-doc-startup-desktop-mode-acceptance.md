---
topics: ["build-runtime", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/startup-desktop-mode-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 默认本机启动的桌面模式验收

研发或验收记录。日期 2026-09-28 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-28。默认 ReAct 入口现在遵守主机显式设置的 COMPUTER_USE_DESKTOP。未设置仍为 shared；exclusive 不再被默认 MCP 命令悄悄覆盖。修复的是启动配置传递，原生输入语义与权限边界没有变化。

## 机制与选择

README 提供独占模式配置，但 validateConfig() 在省略 mcp 时始终生成 /usr/bin/env COMPUTER_USE_DESKTOP=shared ...。即使调用方设置了 exclusive，MCP 收到的仍是 shared。原启动提示也固定显示 shared。

现在默认本机命令读取同一处模式解析，严格接受 shared／exclusive，并在启动模型前拒绝空值和拼写错误。启动提示与实际模式一致。显式配置的 mcp.command/args 完全保留优先级，本机环境不会覆盖远程命令；SSH 模式仍在远端命令中指定。临时前台辅助仍为独立的显式授权选项，不会因遇到操作失败而改变模式。

## 验证及边界

新增回归通过真实 MCP／执行子进程读取其模式，而非只检查生成的字符串。旧实现的 exclusive 分支确实读到 shared，修复后默认、shared、exclusive 均收到正确值，模型密钥仍不进入 MCP 环境。非法本机模式在模型启动前拒绝；显式外部命令不受无关本机模式影响。

干净发布候选的 Agent 测试共 101 项通过（含三个模式子测试）。启动器覆盖 exclusive 的正确提示、非法模式拒绝及显式远程配置优先。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/startup-desktop-mode-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `acbabc769a3f88ed`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/startup-desktop-mode-acceptance.zh-CN.md)

[同月目录](INDEX.md)
