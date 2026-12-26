---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/maintenance/v4-python-migration.md", "document-revision:53eea41b8f42428d8b2bf3548056f883aca3d9d2"]
---

# v4-py Python migration

研发或验收记录。日期 2026-10-15 采用Git 提交日期。

> 历史迁移记录。2026-10-12 已删除旧 TypeScript 实现及动态对照入口，Python 已移到 src/computer_use/；当前安装、测试及目录布局见开发指南。

版本标识：v4-py；本地及远端分支：computer-use-v4-py。包版本保持 0.0.1，后端线协议保持 version: 3。

## 验证及边界

此 checkout 没有配置真实模型服务，本轮 Agent 用模拟 SSE 服务连接实际 MCP；没有声称执行过真实 GLM 验收或新增实机发信。

本机为 macOS；Linux 原生桌面和 SSH 远端没有本轮实机重测。其协议、启动参数和后端源文件保留。迁移后的 main 同步已纳入 Windows C# 原生后端（bbb8718）；当前 Python SDK/MCP/Agent 的 Windows 适配尚未完成，原 TypeScript 链路的验收不能代替 Python Windows 验收。

原件涉及 实现范围、语言边界、验证证据、范围与本地证据。

原件 `cua-programmatic-toolkit:docs/archive/maintenance/v4-python-migration.md`。 版本 `53eea41b8f42428d8b2bf3548056f883aca3d9d2`。 内容摘要 `272ada74d7b2c506`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/53eea41b8f42428d8b2bf3548056f883aca3d9d2/docs/archive/maintenance/v4-python-migration.md)

[同月目录](INDEX.md)
