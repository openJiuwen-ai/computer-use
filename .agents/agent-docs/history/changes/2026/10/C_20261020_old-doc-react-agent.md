---
topics: ["agent-integration"]
sources: ["cua-programmatic-toolkit:docs/guides/react-agent.md@ed911c3e4b7b", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# 最小 ReAct Agent（v5）

研发或验收记录。日期 2026-10-20 采用Git 提交日期。

本示例对应 main 分支的 v5 开发版，使用 Python SDK 与 MCP。

一个支持连续对话的命令行 Agent，循环执行“用户输入 → 模型决定下一步 → 调用工具 → 读取观察 → 回复用户 → 等待下一条输入”。连接 MCP 后按目标平台自动选择 macOS／Linux／Windows Skill，通过 computer_use 执行操作，使用 computer_use_reset 结束会话。三份 Skill 共用 API 基底；Windows Python 宿主已有基础验收，可从 Mac 连接登录桌面的 MCP，配置见 Windows 指南。回复后保留消息历史和执行环境，可以接着追问。

## 验证及边界

开发测试使用 Python MCP 独立进程和模拟模型；连接远程 MCP 不需要本机后端构建。

自动测试使用本地模拟模型 HTTP/SSE 接口和真实 MCP 服务，验证多轮历史与执行环境保留、流式思考/回复、中文分片、工具参数拼接、断流和取消、流式脱敏、终端颜色与分块、工具结果和截图、超过原步数上限后继续执行及退出清理。还验证仅复制 Agent 与 Skill 后仍能连接外部 MCP、参数按字面传递、模型密钥不进入 MCP 环境、命令失败无本机回退，以及等待输入时断线退出。这些测试不调用付费模型，也不操作真实桌面；实际 SSH 和桌面权限需在目标环境验证。

原件涉及 本机启动、经验开关、录制演示、连接虚拟机或其他 MCP 服务、对话与退出、Bash 工具。

原件 `cua-programmatic-toolkit:docs/guides/react-agent.md@ed911c3e4b7b`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `d247d52e8a3b733f`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/guides/react-agent.md)

[同月目录](INDEX.md)
