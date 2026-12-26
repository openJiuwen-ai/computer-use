---
topics: ["agent-integration", "verification"]
sources: ["cua-programmatic-toolkit:docs/mcp-cancellation-acceptance.zh-CN.md", "document-revision:d6f780684776aaca7186b25ebd8b6c56376af887"]
---

# MCP 执行中取消验收

研发或验收记录。日期 2026-09-28 采用来源标明的日期。

2026-09-28，以最终候选的产品源码，在 SIP 开启的 macOS 26.5.2／Apple Silicon 虚拟机、Node.js 22.18.0 下验证。使用 shared，显式启用临时前台辅助。普通 AppKit 双窗口夹具要求真实激活后才能聚焦目标输入框；操作通过公开 computer_use MCP 工具执行，不替换驱动或模拟操作结果。

MCP 客户端取消等待，不等于原生输入已经完成清理。客户端的 AbortSignal 可以立即拒绝本地 Promise；服务端终止 JavaScript 工作进程后，原生驱动从 stdin EOF 得知取消，停止剩余输入，释放输入状态，恢复临时前台，再退出。

## 验证及边界

在可临时切换前台的、已授权的 macOS 测试桌面上运行：

脚本创建独立测试应用，记录完整调用、原生事件、进程和桌面采样，仅清理自己的测试应用。即使断言失败，也先关闭自己的 MCP 连接、等待已记录的进程退出，再停止采样。输出目录为 .artifacts/mcp-cancellation- /。

原件 `cua-programmatic-toolkit:docs/mcp-cancellation-acceptance.zh-CN.md`。 版本 `d6f780684776aaca7186b25ebd8b6c56376af887`。 内容摘要 `739200497c471179`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/d6f780684776aaca7186b25ebd8b6c56376af887/docs/mcp-cancellation-acceptance.zh-CN.md)

[同月目录](INDEX.md)
