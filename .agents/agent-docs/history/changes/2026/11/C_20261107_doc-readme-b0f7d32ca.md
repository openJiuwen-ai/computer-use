---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/engineering-latency-implementation-20261107/live-preparation/README.md"]
---

# 真实基线与最终复验准备

研发或验收记录。日期 2026-11-07 采用来源标明的日期。

日期：2026-11-07。这里只读源码和既有日志，未操作桌面、未启动驱动，也未执行以下链条。

使用指定工作树自己的 venv，自启独立 stdio MCP。mcp_live.py 复用仓库 tests/manual/operation_latency.py 的 MCP 客户端方式和旧 [本机路径] 的逐条交互记录方式；增加 import／driver 根校验及源码前后 manifest。无需修改 Codex 配置，不会自动构建或切分支。只收到 JSON code 后才执行 SDK 操作。

原件涉及 1 必须钉住实际运行版本、2 最新成功腾讯会议链、3 标准 AppKit 菜单以最终记录为准、4 输入与关闭确认的现成入口、5 完整 MCP 性能补测。

原件 `cua-docs:evidence/engineering-latency-implementation-20261107/live-preparation/README.md`。 内容摘要 `8e90a92f312403fb`。

[同月目录](INDEX.md)
