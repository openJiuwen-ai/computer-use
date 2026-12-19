---
topics: ["agent-integration", "verification"]
sources: ["cua-docs:evidence/replay-200-20261108/preview-drag-ab/mcp-runner.zh-CN.md"]
---

# 通过宿主 MCP 运行一次拖放夹具

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

run_mcp_trial.py 在宿主运行，通过显式 SSH 配置联系已准备的独占客体。它不会启动、置前、关闭或替换夹具应用。操作者先在客体启动已签名的 DraggingSessionProbe.app，并确认它拥有前台及键窗口。启动时传给夹具的目录和可执行文件路径要与参数完全一致。它们会和 guest ps、进程启动时间及 fixture SHA-256 交叉核验。

--ssh-address 可省略，使用 SSH 配置里的目标地址。宿主 Python 需安装 MCP SDK。客体 SDK 用实际部署目录，其 SOURCE_SHA 与 .audit-python 应可用，签名驱动应已获相应系统权限。一个宿主输出目录和一个客体 trial ID 只能使用一次。不要为一个已提交或状态未明的 trial 再次运行。

原件涉及 退出状态与清理。

原件 `cua-docs:evidence/replay-200-20261108/preview-drag-ab/mcp-runner.zh-CN.md`。 内容摘要 `c7a91dd0d4dad8f2`。

[同月目录](INDEX.md)
