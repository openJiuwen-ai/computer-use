---
topics: ["build-runtime", "verification"]
sources: ["cua-programmatic-toolkit:docs/guides/development.md", "document-revision:684bf13a50a2d91ea57edd29ddba665eac3db864"]
---

# 开发、构建与测试

研发或验收记录。日期 2026-10-21 采用Git 提交日期。

当前为 v6 Python API 开发版，分支 main；原生协议 5。从仓库根目录执行，需要 Python 3.12+ 和 uv。macOS 后端另需 macOS 14+、Swift 6；首次部署见 QuickStart。

computer-use-check 检查 Python 语法、文档链接与锚点、Skill/API 签名、平台 Skill 同步、协议层依赖和指针资源。公开 API 示例还可用 uv run --with "mypy>=1.18,<2" mypy docs/api/agent.examples.py 检查。

## 验证及边界

日常修复直接调用当前源码的 SDK，或通过标准 stdio 客户端启动仓库虚拟环境中的 python -m computer_use_mcp。Windows 显式沿用本轮约定的 --desktop exclusive 或 --desktop shared，不因验证而切换桌面模式。使用同一套 Computer → App / Window → Element 接口；无需更新 Codex 插件、修改其 MCP 配置或重启 Codex。

仓库环境首次使用或依赖变化时执行 uv sync --locked。Python 修改后为新一轮验证启动新测试进程；Windows C# 修改后先执行 uv run computer-use-build，再启动测试进程，不覆盖运行中进程使用的驱动。重启范围仅限测试进程。

原件涉及 直接验证当前代码、源码目录、VS Code 补全与源码跳转、检查范围、浏览器资源、安装包。

原件 `cua-programmatic-toolkit:docs/guides/development.md`。 版本 `684bf13a50a2d91ea57edd29ddba665eac3db864`。 内容摘要 `25aabbc2e7196327`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/684bf13a50a2d91ea57edd29ddba665eac3db864/docs/guides/development.md)

[同月目录](INDEX.md)
